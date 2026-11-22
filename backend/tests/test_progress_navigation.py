import asyncio
import httpx
import pytest

from app.integrations.boss_direct.cdp import ChromeDiscovery
from app.integrations.boss_direct.progress import BossProgressReader, CHAT_URL
from app.integrations.collector import CollectorError


TARGET={'type':'page','id':'existing','url':CHAT_URL,'webSocketDebuggerUrl':'ws://127.0.0.1:9222/devtools/page/existing'}


def test_reuses_existing_message_tab_without_creating_or_navigating(tmp_path):
    reader=BossProgressReader('http://127.0.0.1:9222',tmp_path)
    class Discovery:
        async def targets(self):return [TARGET,{'type':'page','url':'https://www.zhipin.com/web/geek/jobs'}]
        def validated_target(self,value):return value
        async def browser_endpoint(self):raise AssertionError('must not create')
    reader.discovery=Discovery()
    assert asyncio.run(reader.prepare_chat(asyncio.Event()))==TARGET


@pytest.mark.parametrize('duplicate',[False,True])
def test_creates_one_separate_chat_tab_or_refuses_ambiguous_existing_tabs(tmp_path,monkeypatch,duplicate):
    reader=BossProgressReader('http://127.0.0.1:9222',tmp_path)
    commands=[]
    class Discovery:
        async def targets(self):
            if duplicate:return [TARGET,TARGET]
            return [TARGET] if commands else [{'type':'page','url':'https://www.zhipin.com/web/geek/jobs'}]
        def validated_target(self,value):return value
        async def browser_endpoint(self):return 'ws://127.0.0.1:9222/devtools/browser/test'
    class Browser:
        def __init__(self,uri):assert '/devtools/browser/' in uri
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def call(self,method,params):
            commands.append((method,params));return {'targetId':'existing'}
    reader.discovery=Discovery()
    monkeypatch.setattr('app.integrations.boss_direct.progress.PageCDP',Browser)
    async def run():
        if duplicate:
            with pytest.raises(CollectorError) as error:await reader.prepare_chat(asyncio.Event())
            assert error.value.code=='ambiguous_tab' and not commands
        else:
            assert await reader.prepare_chat(asyncio.Event())==TARGET
            assert commands==[('Target.createTarget',{'url':CHAT_URL})]
    asyncio.run(run())


@pytest.mark.parametrize('endpoint',[
    'ws://evil.invalid:9222/devtools/browser/test',
    'ws://127.0.0.1:9999/devtools/browser/test',
    'ws://127.0.0.1:9222/devtools/page/test',
    'ws://127.0.0.1:9222/devtools/browser/test?token=secret',
])
def test_rejects_unsafe_browser_endpoint(monkeypatch,endpoint):
    real=httpx.AsyncClient
    monkeypatch.setattr(httpx,'AsyncClient',lambda **kw:real(transport=httpx.MockTransport(
        lambda request:httpx.Response(200,json={'Browser':'Chrome/123','webSocketDebuggerUrl':endpoint})),**kw))
    async def run():
        with pytest.raises(CollectorError) as error:await ChromeDiscovery('http://127.0.0.1:9222').browser_endpoint()
        assert error.value.code=='unsafe_endpoint'
    asyncio.run(run())


def test_exhausted_budget_never_opens_message_tab(tmp_path):
    reader=BossProgressReader('http://127.0.0.1:9222',tmp_path)
    reader.budget.set_limit(1);reader.budget.reserve()
    async def forbidden(*args):raise AssertionError('must not open tab')
    reader.prepare_chat=forbidden
    async def run():
        with pytest.raises(CollectorError) as error:
            await reader.sync(5,forbidden,forbidden,asyncio.Event())
        assert error.value.code=='quota_exhausted'
    asyncio.run(run())


def test_loading_wait_does_not_retry_restricted_page(tmp_path):
    reader=BossProgressReader('http://127.0.0.1:9222',tmp_path)
    calls=[]
    async def restricted(*args,**kwargs):
        calls.append(kwargs);raise CollectorError('platform_restricted','请手动登录')
    reader.probe=restricted
    async def run():
        with pytest.raises(CollectorError) as error:await reader.wait_for_chat(None,asyncio.Event())
        assert error.value.code=='platform_restricted' and len(calls)==1
    asyncio.run(run())
