import asyncio
from types import SimpleNamespace

import httpx
import pytest

from app.main import app
from app.api.progress import get_progress
from app.integrations.collector import CollectorError
from app.services.progress import ProgressStore
from app.services.progress_sync import ProgressSync
from app.schemas.progress import ProgressObservation


class Reader:
    activated=False
    budget=SimpleNamespace(status=lambda:{'remaining':10,'used':0,'daily_limit':10,'exhausted':False})
    def __init__(self):self.calls=0
    async def sync(self,limit,record,status,stop,**kwargs):
        self.calls+=1
        await record(ProgressObservation(company='示例公司',job_title='后端工程师',resume_exchanged=True,
            interview_stage='detected',signals=['resume_sent','interview_record']))
        await status(checked=1,skipped=0,reason='已核验')


def test_progress_api_only_post_starts_sync_and_preserves_manual_fields(tmp_path):
    async def run():
        reader=Reader();store=ProgressStore(tmp_path)
        service=ProgressSync(store,reader,tmp_path)
        app.dependency_overrides[get_progress]=lambda:service
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://127.0.0.1:8200') as client:
                assert (await client.get('/progress')).json()['items']==[] and reader.calls==0
                for limit in (0,21,True):
                    assert (await client.post('/progress/sync',json={'max_conversations':limit})).status_code==422
                assert (await client.post('/progress/sync',json={},headers={'Origin':'https://other.invalid'})).status_code==403
                assert (await client.post('/progress/sync',json={})).status_code==202
                await service.worker
                body=(await client.get('/progress')).json()
                assert reader.calls==1 and body['sync']['state']=='completed'
                row=body['items'][0]
                updated=await client.put(f"/progress/{row['id']}/result",json={'result':'next_round','note':'待安排','manual_interview_stage':'confirmed'})
                assert updated.status_code==200 and updated.json()['manual_interview_stage']=='confirmed'
                assert (await client.post('/progress/sync',json={})).status_code==202
                await service.worker
                rows=(await client.get('/progress')).json()['items']
                assert len(rows)==1 and rows[0]['note']=='待安排' and rows[0]['result']=='next_round'
                assert rows[0]['manual_interview_stage']=='confirmed'
                assert reader.calls==2
        finally:
            app.dependency_overrides.clear();store.engine.dispose()
    asyncio.run(run())


@pytest.mark.parametrize('code',['stopped','quota_exhausted','platform_restricted','load_failed'])
def test_sync_stops_with_reason_and_preserves_partial_records(tmp_path,code):
    class Failing(Reader):
        async def sync(self,*args,**kwargs):
            await super().sync(*args,**kwargs)
            raise CollectorError(code,'已停止；测试原因')
    async def run():
        store=ProgressStore(tmp_path);reader=Failing();service=ProgressSync(store,reader,tmp_path)
        service.start(5)
        with pytest.raises(CollectorError):service.start(5)
        await service.worker
        assert reader.calls==1 and len(store.list())==1
        assert service.state['state']==('stopped' if code=='stopped' else 'failed')
        assert service.state['code']==code
        reloaded=ProgressSync(store,Reader(),tmp_path)
        assert reloaded.state['code']==code and reloaded.reader.calls==0
        store.engine.dispose()
    asyncio.run(run())


def test_skip_counts_distinguish_missing_fields_and_unobserved_confirmation(tmp_path):
    class Skipping(Reader):
        async def sync(self,limit,record,status,stop,**kwargs):
            await status(checked=0,skipped=0,reason='空分类')
            await status(checked=1,skipped=1,skip_code='missing_job_title',reason='缺岗位')
            await status(checked=2,skipped=1,skip_code='resume_confirmation_not_loaded',reason='缺成功证据')
            await status(checked=3,skipped=1,skip_code='resume_confirmation_not_loaded',reason='缺成功证据')
    async def run():
        store=ProgressStore(tmp_path);service=ProgressSync(store,Skipping(),tmp_path)
        service.start(5);await service.worker
        assert service.state['skipped']==3 and service.state['checked']==3
        assert service.state['skip_reasons']=={'missing_job_title':1,'resume_confirmation_not_loaded':2}
        assert ProgressSync(store,Reader(),tmp_path).state['skip_reasons']==service.state['skip_reasons']
        store.engine.dispose()
    asyncio.run(run())
