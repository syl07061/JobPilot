import asyncio
from datetime import datetime,timezone
import json
from uuid import uuid4

import httpx
import pytest

from app.api.library import get_library
from app.main import app
from app.schemas.search import DirectSearchTask,DirectSearchRequest,JobView,RawSnapshot
from app.services.ai_review import REVIEW_RULE_VERSION,ReviewService,Assessment
from app.services.job_library import JobLibrary


STAMP='2026-11-25T01:00:00+00:00'


def requirements(value):
    matches={100:['匹配'],80:['匹配']*4+['不匹配'],50:['部分匹配']}[value]
    return [{'requirement':f'技术{index}','category':'技术栈','priority':'必备','match':match,
             'reason':'合成评分依据','evidence':'合成项目经历'} for index,match in enumerate(matches)]


def setup(tmp_path):
    view={'is_current':True,'profile':{'version':1,'parsed_at':STAMP}}
    library=JobLibrary(tmp_path/'db',tmp_path/'tasks',tmp_path/'reviews',lambda:view)
    return library,view


def task_fixture(*,url='https://www.zhipin.com/job_detail/sample.html',value=100,completed='2026-11-25T02:00:00+00:00'):
    now=datetime.now(timezone.utc)
    job=JobView(id='source-job',fields={'title':'后端工程师','company':'示例公司','salary':'20-30K','jd':'完整JD：负责后端开发。','url':url},
        raw=RawSnapshot(source_layer='search_list_dom',source='offline fixture',endpoint='DOM:https://www.zhipin.com/web/geek/jobs',captured_at=now,payload={}))
    task=DirectSearchTask(id=str(uuid4()),request=DirectSearchRequest(),created_at=now,updated_at=now,state='completed',jobs=[job])
    review={'state':'completed','rule_version':REVIEW_RULE_VERSION,'resume_version':1,'resume_parsed_at':STAMP,
            'completed_at':completed,'model':'fixture-model','matches':[{'id':job.id,'score':value,'requirements':requirements(value)}]}
    return task,review


def persist(library,task,review):
    library.tasks_root.mkdir(parents=True,exist_ok=True);library.reviews_root.mkdir(parents=True,exist_ok=True)
    (library.tasks_root/f'{task.id}.json').write_text(task.model_dump_json(),encoding='utf-8')
    (library.reviews_root/f'{task.id}.json').write_text(json.dumps(review,ensure_ascii=False),encoding='utf-8')


def test_strict_threshold_and_local_history_reconciliation(tmp_path):
    library,_=setup(tmp_path)
    high,high_review=task_fixture()
    edge,edge_review=task_fixture(url='https://www.zhipin.com/job_detail/edge.html',value=80)
    persist(library,high,high_review);persist(library,edge,edge_review)
    assert library.list()['total']==0  # GET不自动导入。
    result=library.reconcile()
    assert result['added']==1 and library.list()['total']==1
    item=library.get(library.list()['items'][0]['id'])
    assert item['job']['fields']['jd']=='完整JD：负责后端开发。'
    assert item['requirements']==high_review['matches'][0]['requirements']
    assert item['resume_version']==1 and item['task_id']==high.id
    assert library.reconcile()['added']==0
    assert library.reconcile(100)['removed']==1 and not library.list()['items']
    assert library.reconcile(79)['added']==2
    assert len(list(library.tasks_root.glob('*.json')))==2  # 阈值变化不删源任务。
    assert library.list('示例')['total']==2 and library.list('不存在')['total']==0
    library.engine.dispose()


def test_cross_task_url_dedup_uses_latest_rating_not_best_rating(tmp_path):
    library,_=setup(tmp_path)
    high,first=task_fixture(url='https://www.zhipin.com/job_detail/sample.html?token=private#hash')
    low,last=task_fixture(value=50,completed='2026-11-25T03:00:00+00:00')
    persist(library,high,first)
    assert library.reconcile()['added']==1
    persist(library,low,last)
    assert library.reconcile()['removed']==1 and library.list()['total']==0
    assert library.reconcile(40)['added']==1
    row=library.list()['items'][0]
    assert row['score']==50 and row['task_id']==low.id and row['url'].endswith('/sample.html')
    assert 'private' not in row['url']
    library.engine.dispose()


def test_old_resume_rule_failed_and_inconsistent_scores_never_qualify(tmp_path):
    library,view=setup(tmp_path)
    for changes in ({'state':'failed'},{'rule_version':'old'},{'resume_version':2},{'resume_parsed_at':'old'}):
        task,result=task_fixture();result.update(changes);persist(library,task,result)
    task,result=task_fixture();result['matches'][0]['score']=True;persist(library,task,result)
    task,result=task_fixture();result['matches'][0]['score']=81;persist(library,task,result)
    assert library.reconcile()['skipped']==6 and not library.list()['items']
    task,result=task_fixture();persist(library,task,result);library.reconcile()
    view['is_current']=False
    assert not library.list()['items'] and library.list()['stale_count']==1
    library.engine.dispose()


def test_review_completion_auto_admits_and_db_failure_does_not_destroy_scores(tmp_path):
    async def run():
        library,_=setup(tmp_path)
        task,_=task_fixture()
        async def model(*args):return Assessment(requirements=requirements(100))
        profile={'version':1,'parsed_at':STAMP,'data':{'education':[],'work_experience':[],'projects':[]}}
        service=ReviewService(library.reviews_root,model,on_completed=library.review_completed)
        service.start(task,profile,{'model':'fixture-model'})
        await asyncio.gather(*service.workers)
        result=service.get(task.id)
        assert result['state']=='completed' and result['library']['added']==1
        assert library.list()['total']==1 and result['model']=='fixture-model'
        async def failing(*args):raise OSError('private-secret')
        service.on_completed=failing;service.start(task,profile,{})
        await asyncio.gather(*service.workers)
        result=service.get(task.id)
        assert result['state']=='completed' and result['library']['state']=='failed'
        assert result['matches'][0]['score']==100 and 'private-secret' not in json.dumps(result)
        library.engine.dispose()
    asyncio.run(run())


def test_library_api_configuration_boundaries_and_no_model_call(tmp_path):
    async def run():
        library,view=setup(tmp_path);task,review=task_fixture();persist(library,task,review)
        app.dependency_overrides[get_library]=lambda:library
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://127.0.0.1:8200') as client:
                assert (await client.get('/library/settings')).json()['score_threshold']==80
                assert (await client.get('/library')).json()['total']==0
                for value in (-1,101,True,80.5):
                    assert (await client.put('/library/settings',json={'score_threshold':value})).status_code==422
                assert (await client.post('/library/import-scored',headers={'Origin':'https://evil.invalid'})).status_code==403
                assert (await client.post('/library/import-scored')).json()['added']==1
                row=(await client.get('/library')).json()['items'][0]
                assert (await client.get('/library/'+row['id'])).json()['job']['fields']['jd']
                assert (await client.put('/library/settings',json={'score_threshold':100})).json()['removed']==1
                assert (await client.get('/library/'+row['id'])).status_code==404
                view['is_current']=False
                assert (await client.post('/library/import-scored')).status_code==422
        finally:app.dependency_overrides.clear();library.engine.dispose()
    asyncio.run(run())


def test_manual_deletion_persists_without_deleting_sources_or_other_jobs(tmp_path):
    library,view=setup(tmp_path)
    task,review=task_fixture()
    other,other_review=task_fixture(url='https://www.zhipin.com/job_detail/other.html')
    persist(library,task,review);persist(library,other,other_review)
    assert library.reconcile()['added']==2
    ident=next(row['id'] for row in library.list()['items'] if row['task_id']==task.id)
    source_paths=[library.tasks_root/f'{task.id}.json',library.reviews_root/f'{task.id}.json']
    sources=[path.read_bytes() for path in source_paths]
    assert library.remove(ident)=={'id':ident,'deleted':True}
    assert library.remove(ident)['deleted']  # 重复请求不会误删其他记录。
    with pytest.raises(KeyError):library.get(ident)
    assert library.list()['total']==1
    assert library.list()['items'][0]['task_id']==other.id
    assert sources==[path.read_bytes() for path in source_paths]
    library.engine.dispose()

    reopened=JobLibrary(tmp_path/'db',tmp_path/'tasks',tmp_path/'reviews',lambda:view)
    assert reopened.reconcile()['added']==0  # 重启、重新整理、修改阈值均不恢复手动删除。
    reopened.reconcile(100)
    assert reopened.reconcile(0)['added']==1
    assert reopened.list()['items'][0]['task_id']==other.id
    later,later_review=task_fixture(url='https://zhipin.com/job_detail/sample.html?session=redacted',completed='2026-11-25T04:00:00+00:00')
    assert asyncio.run(reopened.review_completed(later,later_review))['added']==0
    assert reopened.list()['total']==1
    reopened.engine.dispose()


def test_library_delete_api_missing_id_and_cross_origin_protection(tmp_path):
    async def run():
        library,_=setup(tmp_path);task,review=task_fixture();persist(library,task,review);library.reconcile()
        app.dependency_overrides[get_library]=lambda:library
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://127.0.0.1:8200') as client:
                ident=(await client.get('/library')).json()['items'][0]['id']
                assert (await client.delete('/library/unknown')).status_code==404
                assert (await client.delete('/library/'+ident,headers={'Origin':'https://evil.invalid'})).status_code==403
                assert (await client.get('/library/'+ident)).status_code==200
                result=await client.delete('/library/'+ident)
                assert result.status_code==200 and result.json()=={'id':ident,'deleted':True}
                assert (await client.get('/library')).json()['total']==0
                assert (await client.get('/library/'+ident)).status_code==404
                assert (await client.delete('/library/'+ident)).status_code==200
                assert (await client.post('/library/import-scored')).json()['added']==0
        finally:app.dependency_overrides.clear();library.engine.dispose()
    asyncio.run(run())
