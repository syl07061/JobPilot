import asyncio

from app.integrations.boss_direct.progress import BossProgressReader
from app.schemas.progress import ProgressObservation
from app.schemas.progress import ProgressResultUpdate
from app.services.progress import ProgressStore
from app.services.progress_sync import ProgressSync


def observation(**values):
    return ProgressObservation(company='示例公司',job_title='后端工程师',resume_exchanged=True,
        **({'signals':['resume_sent'],'sync_key':'a'*64,'sync_revision':'1'*64}|values))


def test_checkpoint_and_record_are_persistent_and_state_change_updates_same_job(tmp_path):
    store=ProgressStore(tmp_path)
    store.merge(observation())
    assert store.is_synced('a'*64,'1'*64)
    assert not store.is_synced('a'*64,'2'*64)
    updated=store.merge(observation(sync_revision='2'*64,interview_stage='detected',
        signals=['resume_sent','interview_record']),with_change=True)
    assert updated['change']=='updated' and len(store.list())==1
    assert store.is_synced('a'*64,'2'*64)
    store.engine.dispose()
    reopened=ProgressStore(tmp_path)
    assert reopened.is_synced('a'*64,'2'*64) and len(reopened.list())==1
    reopened.engine.dispose()


def test_legacy_record_links_checkpoint_without_creating_duplicate(tmp_path):
    store=ProgressStore(tmp_path)
    legacy=observation(sync_key=None,sync_revision=None)
    store.merge(legacy)
    assert not store.is_synced('a'*64,'1'*64)
    assert store.merge(observation(),with_change=True)['change']=='unchanged'
    assert store.is_synced('a'*64,'1'*64) and len(store.list())==1
    store.engine.dispose()


def test_incremental_sync_skips_known_rows_before_quota_and_new_row_limit(tmp_path,monkeypatch):
    async def no_delay(*args):pass
    monkeypatch.setattr('app.integrations.boss_direct.progress.asyncio.sleep',no_delay)
    reader=BossProgressReader('http://127.0.0.1:9222',tmp_path/'budget')
    store=ProgressStore(tmp_path/'db');store.merge(observation())
    class Discovery:
        async def targets(self):return [{'id':'fixture','type':'page','url':'https://www.zhipin.com/web/geek/chat','webSocketDebuggerUrl':'offline'}]
        def validated_target(self,target):return target
    class CDP:
        def __init__(self,*args):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def call(self,*args):return {}
        async def wait_for_paint(self):pass
    reader.discovery=Discovery();reader.activated=False
    monkeypatch.setattr('app.integrations.boss_direct.progress.PageCDP',CDP)
    current=['有面试'];opened=[];interviews=[]
    rows=[{'index':0,'company':'示例公司','cacheable':True,'sync_key':'a'*64,'sync_revision':'1'*64},
          {'index':1,'company':'另一家公司','cacheable':True,'sync_key':'b'*64,'sync_revision':'1'*64}]
    async def click(cdp,**args):
        if args['kind']=='filter':current[0]=args['filter']
    async def probe(cdp,**args):return {'selected':current[0],'rows':rows if current[0]=='有交换' else interviews}
    async def open_row(cdp,label,row,stop):
        opened.append(row['sync_key'])
        return {'company':row['company'],'job_title':'后端工程师','job_url':None,'signals':['resume_sent']+(['interview_record'] if label=='有面试' else [])}
    reader.click=click;reader.probe=probe;reader.open_and_read=open_row;reader.wait_for_chat=no_delay
    # 跳过真实切回页面的操作；这里只验证同步是否重复打开会话。
    async def run():
        service=ProgressSync(store,reader,tmp_path/'db')
        service.start(1);await service.worker
        assert service.state['state']=='completed'
        assert opened==['b'*64] and service.state['new_records']==1
        assert service.state['unchanged']==1 and len(store.list())==2
        used=reader.budget.status()['used']
        service.start(1);await service.worker
        assert opened==['b'*64] and service.state['checked']==0
        assert service.state['unchanged']==2 and service.state['new_records']==0
        assert reader.budget.status()['used']-used==3  # 只有初始和两个分类，没有会话打开额度。
        interviews.append({'index':0,'company':'另一家公司','cacheable':True,'sync_key':'c'*64,'sync_revision':'2'*64})
        service.start(1);await service.worker
        assert opened==['b'*64,'c'*64] and service.state['updated_records']==1
        assert service.state['new_records']==0 and len(store.list())==2
        interview=next(row for row in store.list() if row['company']=='另一家公司')
        assert interview['interview_stage']=='detected'
        store.update_result(interview['id'],ProgressResultUpdate(result='next_round',manual_interview_stage='confirmed'))
        service.start(1);await service.worker
        assert opened==['b'*64,'c'*64] and service.state['unchanged']==3
        assert next(row for row in store.list() if row['id']==interview['id'])['result']=='next_round'
        store.engine.dispose()
    asyncio.run(run())


def test_nonqualifying_checkpoint_does_not_invent_a_job(tmp_path):
    store=ProgressStore(tmp_path)
    store.remember_skipped('a'*64,'1'*64)
    assert store.is_synced('a'*64,'1'*64) and store.list()==[]
    assert not store.is_synced('a'*64,'2'*64)
    store.engine.dispose()
