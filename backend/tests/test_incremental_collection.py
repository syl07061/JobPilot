"""离线验证岗位+JD按顺序持久化，未完成当前批次不得加载下一批。"""
import asyncio
import json

from app.schemas.search import DirectSearchRequest
from test_direct_search import make_service, page


def test_each_job_is_complete_before_next_job_and_next_batch(tmp_path):
    async def run():
        service,connection=make_service(tmp_path,[page('a','b')])
        select=connection.select_job
        scroll=connection.call
        order=[]
        def saved():
            return json.loads(next((tmp_path/'tasks').glob('*.json')).read_text(encoding='utf-8'))
        async def select_next(job,context):
            title=job['title']
            entries=saved()['jobs']
            assert entries[-1]['fields']['title']==title
            assert all(item['fields']['jd'] for item in entries[:-1])
            order.append(title)
            await select(job,context)
        async def load_next(method,params):
            assert order==['a','b']
            assert all(item['fields']['jd'] for item in saved()['jobs'])
            order.append('next_batch')
            await scroll(method,params)
            connection.snapshots=[page('a','b','c')]
        connection.select_job=select_next
        connection.call=load_next
        task=await service.create(DirectSearchRequest(max_pages=2))
        await service.workers[task.id]
        result=await service.get(task.id)
        assert result.outcome=='collected'
        assert order==['a','b','next_batch','c']
        assert result.counts['jd_captured']==3 and result.counts['pages_read']==2
        assert result.counts['duplicate_observations']==2
        assert result.counts['detail_processed']==result.counts['detail_total']==3
        assert len(connection.selections)==3  # 重复列表项不重复打开JD。
    asyncio.run(run())


def test_jd_failure_preserves_previous_complete_job_and_stops_batch(tmp_path):
    async def run():
        service,connection=make_service(tmp_path,[page('a','b','c')])
        select=connection.select_job
        async def fail_second(job,context):
            await select(job,context)
            if job['title']=='b':
                connection.snapshots=[page('a','b','c',detail={
                    'url':'https://www.zhipin.com/job_detail/a.html','title':'a','jd':'old JD'})]
        connection.select_job=fail_second
        task=await service.create(DirectSearchRequest(max_pages=2))
        await service.workers[task.id]
        result=await service.get(task.id)
        assert result.outcome=='load_failed'
        assert [job.fields['title'] for job in result.jobs]==['a','b']
        assert result.jobs[0].fields['jd'] and result.jobs[1].fields['jd'] is None
        assert result.jobs[1].fields['jd_status']=='failed'
        assert result.counts['jd_captured']==1 and result.counts['pages_read']==1
        assert not connection.methods  # 不翻到下一批，不点击第三个岗位。
        assert len(connection.selections)==2
    asyncio.run(run())
