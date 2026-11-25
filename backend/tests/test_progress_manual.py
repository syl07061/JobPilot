"""手动机会仅使用临时SQLite库；不连接Chrome或执行真实消息同步。"""
import asyncio
import sqlite3
from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from app.api.progress import get_progress
from app.main import app
from app.schemas.progress import ManualProgressInput, ProgressObservation, ProgressResultUpdate
from app.services.progress import ProgressStore
from app.services.progress_sync import ProgressSync


def opportunity(**changes):
    return ManualProgressInput.model_validate({'company':' 示例公司 ','job_title':'后端工程师','channel':'内推',
        'interview_at':'2026-11-26T14:30:00+08:00','interview_stage':'confirmed','note':'第一轮，线上面试',**changes})


def test_manual_record_persists_and_can_be_rescheduled_without_platform_evidence(tmp_path):
    store=ProgressStore(tmp_path)
    row=store.save_manual(opportunity())
    assert row['company']=='示例公司' and row['source']=='manual' and row['channel']=='内推'
    assert row['interview_at']=='2026-11-26T06:30:00+00:00'
    assert not row['resume_exchanged'] and row['signals']==[]
    assert row['resume_exchange_time'] is None and row['resume_view_time'] is None
    store.engine.dispose()
    reopened=ProgressStore(tmp_path)
    assert reopened.list()[0]==row
    updated=reopened.save_manual(opportunity(interview_at='2026-11-27T10:00:00+08:00',result='next_round',note='改为第二轮'),row['id'])
    assert updated['id']==row['id'] and updated['first_seen_at']==row['first_seen_at']
    assert updated['interview_at']=='2026-11-27T02:00:00+00:00' and updated['result']=='next_round'
    cleared=reopened.save_manual(opportunity(job_title='',channel='',interview_at=None),row['id'])
    assert cleared['interview_at'] is None and cleared['job_title']=='' and len(reopened.list())==1
    reopened.engine.dispose()


def test_boss_sync_never_merges_or_overwrites_a_manual_opportunity(tmp_path):
    store=ProgressStore(tmp_path)
    manual=store.save_manual(opportunity())
    observation=ProgressObservation(company=manual['company'],job_title=manual['job_title'],resume_exchanged=True,
        signals=['resume_sent'],sync_key='a'*64,sync_revision='1'*64)
    boss=store.merge(observation)
    assert boss['source']=='boss_chat_dom' and boss['id']!=manual['id']
    store.merge(observation)
    rows=store.list()
    assert len(rows)==2 and next(row for row in rows if row['id']==manual['id'])==manual
    with pytest.raises(ValueError):store.save_manual(opportunity(),boss['id'])
    with pytest.raises(KeyError):store.save_manual(opportunity(),'missing')
    store.engine.dispose()


def test_resume_only_boss_record_can_be_manually_promoted_without_forging_evidence(tmp_path):
    store=ProgressStore(tmp_path)
    observation=ProgressObservation(company='示例公司',job_title='后端工程师',resume_exchanged=True,signals=['resume_sent'])
    original=store.merge(observation)
    updated=store.update_result(original['id'],ProgressResultUpdate(result='pending',manual_interview_stage='confirmed',
        interview_at='2026-11-26T14:30:00+08:00',note='微信约面，第一轮'))
    assert updated['interview_stage']=='none' and updated['manual_interview_stage']=='confirmed'
    assert updated['source']=='boss_chat_dom' and updated['signals']==['resume_sent']
    assert updated['interview_at']=='2026-11-26T06:30:00+00:00'
    # 平台仍然只有简历状态，不会抹掉线下约面；也不会为它新增一个机会。
    later=store.merge(observation)
    assert later['manual_interview_stage']=='confirmed' and later['note']=='微信约面，第一轮'
    assert later['interview_at']==updated['interview_at'] and len(store.list())==1
    # 旧客户端没提交时间时保留原值。
    saved=store.update_result(original['id'],ProgressResultUpdate(result='next_round',note='第二轮'))
    assert saved['interview_at']==updated['interview_at']
    store.engine.dispose()
    reopened=ProgressStore(tmp_path)
    assert reopened.list()[0]['manual_interview_stage']=='confirmed'
    assert reopened.list()[0]['result']=='next_round'
    reverted=reopened.update_result(original['id'],ProgressResultUpdate(result='pending',manual_interview_stage='auto',interview_at=None))
    assert reverted['manual_interview_stage'] is None and reverted['interview_at'] is None
    assert reverted['interview_stage']=='none' and reverted['resume_exchanged']
    reopened.engine.dispose()


def test_interview_time_or_result_requires_platform_or_manual_interview_stage(tmp_path):
    store=ProgressStore(tmp_path)
    row=store.merge(ProgressObservation(company='示例公司',job_title='开发',resume_exchanged=True,signals=['resume_sent']))
    with pytest.raises(ValueError):
        store.update_result(row['id'],ProgressResultUpdate(result='pending',interview_at='2026-11-26T14:30:00+08:00'))
    with pytest.raises(ValueError):store.update_result(row['id'],ProgressResultUpdate(result='offer'))
    assert store.update_result(row['id'],ProgressResultUpdate(result='pending',note='微信联系，时间未定'))['note']=='微信联系，时间未定'
    assert store.list()[0]['interview_stage']=='none'
    store.engine.dispose()


def test_old_database_adds_manual_fields_and_keeps_boss_records_and_checkpoints(tmp_path):
    store=ProgressStore(tmp_path)
    row=store.merge(ProgressObservation(company='原公司',job_title='原岗位',interview_stage='detected',signals=['interview_record'],
        sync_key='a'*64,sync_revision='1'*64))
    store.update_result(row['id'],ProgressResultUpdate(result='passed',note='保留面试反馈'))
    store.engine.dispose()
    with sqlite3.connect(tmp_path/'progress.db') as connection:
        for column in ('source','channel','interview_at'):
            connection.execute(f'ALTER TABLE job_progress DROP COLUMN {column}')
    reopened=ProgressStore(tmp_path)
    old=reopened.list()[0]
    assert old['source']=='boss_chat_dom' and old['channel'] is None and old['interview_at'] is None
    assert old['id']==row['id'] and old['result']=='passed' and old['note']=='保留面试反馈'
    assert reopened.is_synced('a'*64,'1'*64)
    reopened.save_manual(opportunity())
    assert len(reopened.list())==2
    reopened.engine.dispose()


@pytest.mark.parametrize('changes',[
    {'company':'   '},{'company':'x'*301},{'channel':'x'*101},{'note':'x'*2001},
    {'interview_at':'2026-11-26T14:30:00'},{'interview_stage':'none'},
    {'source':'boss_chat_dom'},{'signals':['resume_sent']},
])
def test_manual_input_rejects_invalid_fields_or_forged_platform_source(changes):
    with pytest.raises(ValidationError):opportunity(**changes)


def test_manual_api_works_without_chrome_or_remaining_quota_and_rejects_cross_origin(tmp_path):
    class OfflineReader:
        budget=SimpleNamespace(status=lambda:{'remaining':0,'used':20,'daily_limit':20,'exhausted':True})
        async def sync(self,*args,**kwargs):raise AssertionError('手动操作不应连接浏览器')
    async def run():
        store=ProgressStore(tmp_path);service=ProgressSync(store,OfflineReader(),tmp_path)
        app.dependency_overrides[get_progress]=lambda:service
        body=opportunity().model_dump(mode='json')
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://127.0.0.1:8200') as client:
                assert (await client.get('/progress')).json()['items']==[]
                assert (await client.post('/progress',json=body,headers={'Origin':'https://evil.invalid'})).status_code==403
                assert (await client.post('/progress',json={**body,'company':' '})).status_code==422
                response=await client.post('/progress',json=body)
                assert response.status_code==201
                ident=response.json()['id']
                updated=await client.put(f'/progress/{ident}/manual',json={**body,'result':'offer'})
                assert updated.status_code==200 and updated.json()['result']=='offer'
                assert (await client.put(f'/progress/{ident}/manual',json=body,headers={'Origin':'https://evil.invalid'})).status_code==403
                assert (await client.put('/progress/missing/manual',json=body)).status_code==404
                boss=store.merge(ProgressObservation(company='BOSS公司',job_title='开发',resume_exchanged=True,signals=['resume_sent']))
                assert (await client.put(f"/progress/{boss['id']}/manual",json=body)).status_code==422
                updated=await client.put(f"/progress/{boss['id']}/result",json={'result':'pending','manual_interview_stage':'confirmed','interview_at':body['interview_at'],'note':'微信约面'})
                assert updated.status_code==200 and updated.json()['manual_interview_stage']=='confirmed'
                assert updated.json()['interview_stage']=='none' and updated.json()['signals']==['resume_sent']
                assert (await client.put(f"/progress/{boss['id']}/result",json={'result':'pending','interview_at':'2026-11-26T14:30:00'})).status_code==422
                data=(await client.get('/progress')).json()
                assert len(data['items'])==2 and data['budget']['used']==20 and data['sync']['state']=='idle'
                assert service.worker is None and not (tmp_path/'last_sync.json').exists()
        finally:app.dependency_overrides.clear();store.engine.dispose()
    asyncio.run(run())
