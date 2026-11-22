import asyncio
import pytest

from app.integrations.boss_direct.progress import BossProgressReader
from app.integrations.collector import CollectorError


@pytest.mark.parametrize('replaced',[True,False])
def test_old_message_nodes_must_be_replaced_before_accepting_new_header(tmp_path,monkeypatch,replaced):
    async def no_delay(*args):pass
    monkeypatch.setattr('app.integrations.boss_direct.progress.asyncio.sleep',no_delay)
    reader=BossProgressReader('http://127.0.0.1:9222',tmp_path)
    probes=[];clicks=[];commands=[]
    sample={'selected':'有交换','panel_matched':True,'has_messages':True,'signals':['resume_sent']}
    async def probe(cdp,**args):
        probes.append(args)
        return sample if len(probes)>1 else {**sample,'panel_matched':False}
    async def click(cdp,**args):clicks.append(args)
    reader.probe=probe;reader.click=click
    class CDP:
        async def call(self,method,params):
            commands.append(method)
            if method=='Runtime.evaluate':return {'result':{'objectId':'old-node'}}
            if method=='Runtime.callFunctionOn':return {'result':{'value':replaced}}
            return {}
    async def run():
        if replaced:
            assert await reader.open_and_read(CDP(),'有交换',{'index':0,'company':'示例公司'},asyncio.Event())==sample
        else:
            with pytest.raises(CollectorError) as error:
                await reader.open_and_read(CDP(),'有交换',{'index':0,'company':'示例公司'},asyncio.Event())
            assert error.value.code=='load_failed'
            assert error.value.diagnostics['old_message_node_replaced'] is False
            assert error.value.diagnostics['row_number']==1
        assert len(clicks)==1 and clicks[0]['kind']=='row'
        assert commands[-1]=='Runtime.releaseObject'
    asyncio.run(run())
