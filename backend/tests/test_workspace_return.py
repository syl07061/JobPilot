"""采集结束才切回工作台，切换失败不影响结果；全部使用离线页面。"""
import asyncio
import json

import httpx
import pytest

from app.integrations.boss_direct.cdp import ChromeDiscovery
from app.integrations.boss_direct.collector import DirectBossCollector
from app.integrations.collector import CollectorError
from app.schemas.search import DirectSearchRequest
from test_direct_search import make_service, page


WORKSPACE = {'type': 'page', 'title': 'JobPilot · 求职工作台',
             'url': 'http://127.0.0.1:5173/',
             'webSocketDebuggerUrl': 'ws://127.0.0.1:9222/devtools/page/workspace'}


@pytest.mark.parametrize('changes,code', [
    ({}, None),
    ({'url': 'http://other.invalid:5173/'}, 'no_workspace_tab'),
    ({'url': 'http://127.0.0.1:8200/'}, 'no_workspace_tab'),
    ({'url': 'http://127.0.0.1:5173/other'}, 'no_workspace_tab'),
    ({'title': 'Other application'}, 'no_workspace_tab'),
    ({'type': 'service_worker'}, 'no_workspace_tab'),
    ({'webSocketDebuggerUrl': 'ws://other.invalid:9222/devtools/page/x'}, 'unsafe_endpoint'),
])
def test_only_discovers_local_workspace(monkeypatch, changes, code):
    real_client = httpx.AsyncClient
    requests = []
    def handler(request):
        requests.append((request.method, request.url.path))
        return httpx.Response(200, json=[{'type':'page','url':'https://www.zhipin.com/web/geek/jobs'},
                                        {**WORKSPACE, **changes}])
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    async def run():
        discovery = ChromeDiscovery('http://127.0.0.1:9222')
        if code:
            with pytest.raises(CollectorError) as error:await discovery.select_workspace()
            assert error.value.code == code
        else:assert await discovery.select_workspace() == WORKSPACE
        assert requests == [('GET', '/json/list')]
    asyncio.run(run())


def test_return_sends_only_bring_to_front(tmp_path):
    commands=[]
    class Discovery:
        async def select_workspace(self):return WORKSPACE
    class Connection:
        async def __aenter__(self):return self
        async def __aexit__(self,*args):commands.append('disconnected')
        async def call(self,method):commands.append(method)
    def connect(uri):
        assert uri == WORKSPACE['webSocketDebuggerUrl']
        return Connection()
    collector=DirectBossCollector('http://127.0.0.1:9222',tmp_path,discovery=Discovery(),connection=connect)
    asyncio.run(collector.return_to_workspace())
    assert commands == ['Page.bringToFront','disconnected']
    assert not list(tmp_path.iterdir())  # 激活工作台不计采集额度。


@pytest.mark.parametrize('snapshot,outcome',[
    (page('a'),'collected'),
    (page(explicit_empty=True),'no_results'),
    (page(restriction='captcha'),'platform_restricted'),
    (page(),'load_failed'),
])
def test_result_saved_and_boss_disconnected_before_return(tmp_path,snapshot,outcome):
    async def run():
        service,connection=make_service(tmp_path,[snapshot])
        calls=[]
        async def focus():
            assert connection.closed
            saved=json.loads(next((tmp_path/'tasks').glob('*.json')).read_text(encoding='utf-8'))
            assert saved['state']=='completed' and saved['outcome']==outcome
            calls.append('focus')
        service.adapter.return_to_workspace=focus
        task=await service.create(DirectSearchRequest())
        await service.workers[task.id]
        assert (await service.get(task.id)).outcome==outcome
        assert calls==['focus']
    asyncio.run(run())


def test_return_failure_preserves_result_and_detail_completion_also_returns(tmp_path):
    async def run():
        service,_=make_service(tmp_path,[page('a')])
        calls=[]
        async def focus():
            calls.append('focus')
            raise CollectorError('no_workspace_tab','workspace closed')
        service.adapter.return_to_workspace=focus
        task=await service.create(DirectSearchRequest())
        await service.workers[task.id]
        result=await service.get(task.id)
        assert result.outcome=='collected' and len(result.jobs)==1
        assert '手动返回工作台' in result.message
        await service.start_details(task.id)
        await service.workers[task.id]
        assert (await service.get(task.id)).outcome=='collected'
        assert calls==['focus','focus']
    asyncio.run(run())


def test_manual_stop_returns_without_reading_boss(tmp_path):
    async def run():
        service,connection=make_service(tmp_path,[page('a')])
        calls=[]
        async def focus():calls.append('focus')
        service.adapter.return_to_workspace=focus
        task=await service.create(DirectSearchRequest())
        await service.stop(task.id)
        await service.workers[task.id]
        assert (await service.get(task.id)).outcome=='stopped'
        assert calls==['focus'] and not connection.closed
    asyncio.run(run())
