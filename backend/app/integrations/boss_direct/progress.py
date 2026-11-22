"""使用原生CDP按平台分类读会话；只读系统状态，不读取历史网络接口。"""
import asyncio
import json
from pathlib import Path
from urllib.parse import urlsplit

from app.integrations.boss_direct.cdp import ChromeDiscovery, PageCDP
from app.integrations.boss_direct.safety import BatchBudget, collector_lease
from app.integrations.collector import CollectorError
from app.schemas.progress import ProgressObservation

DOM=Path(__file__).with_name('progress_dom.js').read_text(encoding='utf-8')
MESSAGES={
    'page_changed':'消息页或会话列表发生变化，已停止同步。',
    'platform_restricted':'消息页出现登录或安全验证限制，已停止同步。',
    'structure_unrecognized':'无法识别当前消息页结构，未把空壳当作零结果。',
    'controls_unavailable':'无法安全定位分类或会话控件，已停止同步。',
    'page_loading':'BOSS消息页尚未加载完成。',
}

CHAT_URL='https://www.zhipin.com/web/geek/chat'


class BossProgressReader:
    def __init__(self,cdp_url,state_dir,daily_limit=20):
        self.discovery=ChromeDiscovery(cdp_url)
        self.root=state_dir
        self.budget=BatchBudget(state_dir,daily_limit)
        self.activated=False

    async def probe(self,cdp,**args):
        value=await cdp.evaluate(DOM+'('+json.dumps(args,ensure_ascii=False)+')',await_promise=True)
        if value.get('error'):
            code=value['error'];raise CollectorError(code,MESSAGES.get(code,'消息页读取失败，已停止。'))
        return value

    async def prepare_chat(self,stop):
        targets=[t for t in await self.discovery.targets() if isinstance(t,dict) and t.get('type')=='page'
                 and urlsplit(t.get('url','')).scheme=='https'
                 and urlsplit(t.get('url','')).hostname=='www.zhipin.com'
                 and urlsplit(t.get('url','')).path.rstrip('/')=='/web/geek/chat']
        if len(targets)>1:raise CollectorError('ambiguous_tab','存在多个BOSS消息标签页，请只保留一个再同步。')
        if targets:return self.discovery.validated_target(targets[0])
        if stop.is_set():raise CollectorError('stopped','用户已停止，未打开消息页。')
        uri=await self.discovery.browser_endpoint()
        async with PageCDP(uri) as browser:
            if stop.is_set():raise CollectorError('stopped','用户已停止，未打开消息页。')
            created=await browser.call('Target.createTarget',{'url':CHAT_URL})
        target_id=created.get('targetId')
        if not isinstance(target_id,str) or not target_id:raise CollectorError('load_failed','Chrome未返回新消息标签页，未重复创建。')
        self.activated=True  # 新标签可能已切到前台；发现或加载失败也应尝试返回工作台。
        # 只等CDP发现新标签，不再次创建或重发网站导航。
        for _ in range(12):
            if stop.is_set():raise CollectorError('stopped','用户已停止，保留已打开的消息页。')
            for target in await self.discovery.targets():
                if isinstance(target,dict) and target.get('type')=='page' and target.get('id')==target_id:
                    return self.discovery.validated_target(target)
            await asyncio.sleep(.25)
        raise CollectorError('load_failed','未发现新建的消息标签页，已停止，不重复打开。')

    async def wait_for_chat(self,cdp,stop):
        for _ in range(20):
            if stop.is_set():raise CollectorError('stopped','用户已停止等待消息页。')
            try:
                if (await self.probe(cdp,action='readiness')).get('ready'):return
            except CollectorError as exc:
                if exc.code!='page_loading':raise
            await asyncio.sleep(.5)
        raise CollectorError('load_failed','BOSS消息页未能在等待时间内加载完成；请检查登录或网络状态，未自动刷新或重试。')

    async def click(self,cdp,**args):
        point=await self.probe(cdp,action='target',**args)
        if point.get('action')=='ready':return
        await cdp.wait_for_paint()
        # 滚动后重新命中，不点击发送、同意、简历或面试卡片。
        point=await self.probe(cdp,action='target',**args)
        if point.get('action')=='ready':return
        event={'x':point['x'],'y':point['y'],'button':'left','clickCount':1}
        await cdp.call('Input.dispatchMouseEvent',{**event,'type':'mousePressed','buttons':1})
        await cdp.call('Input.dispatchMouseEvent',{**event,'type':'mouseReleased','buttons':0})

    async def open_and_read(self,cdp,label,row,stop):
        args={'index':row['index'],'company':row['company']}
        before=await self.probe(cdp,**args)
        marker=None
        changed=True
        sample=before
        try:
            if not before.get('panel_matched'):
                # 只保留DOM节点句柄，不读取普通聊天文本。切会话后须确认旧消息节点被替换，
                # 避免标题先变化、历史尚未加载时把上一会话的系统状态错误归属。
                result=await cdp.call('Runtime.evaluate',{'expression':"document.querySelector('.chat-conversation .im-list > .message-item')",'returnByValue':False})
                marker=result.get('result',{}).get('objectId')
                await self.click(cdp,kind='row',filter=label,**args)
            await asyncio.sleep(1.5)
            for _ in range(4):
                if stop.is_set():raise CollectorError('stopped','用户已停止同步，保留已保存的进度。')
                sample=await self.probe(cdp,**args)
                if sample.get('selected')!=label:raise CollectorError('page_changed',MESSAGES['page_changed'])
                changed=True
                if marker:
                    change=await cdp.call('Runtime.callFunctionOn',{'objectId':marker,
                        'functionDeclaration':"function(){return this !== document.querySelector('.chat-conversation .im-list > .message-item')}",
                        'returnByValue':True})
                    changed=change.get('result',{}).get('value') is True
                if changed and sample.get('panel_matched') and sample.get('has_messages'):
                    await asyncio.sleep(.5)
                    again=await self.probe(cdp,**args)
                    if again==sample:return sample
                await asyncio.sleep(.5)
            error=CollectorError('load_failed','未确认会话身份及消息区域更新完成，已停止，不把上一会话状态混入。')
            error.diagnostics={'category':label,'row_number':row['index']+1,
                'identity':sample.get('identity_diagnostic',{}),'panel_matched':bool(sample.get('panel_matched')),
                'has_messages':bool(sample.get('has_messages')),'old_message_node_replaced':changed}
            raise error
        finally:
            if marker:
                try:await cdp.call('Runtime.releaseObject',{'objectId':marker})
                except Exception:pass

    async def sync(self,max_conversations,on_record,on_status,stop,*,is_synced=None,remember_skipped=None):
        self.activated=False
        def check_stop():
            if stop.is_set():raise CollectorError('stopped','用户已停止同步，保留已保存的进度。')
        with collector_lease(self.root):
            check_stop();self.budget.reserve()
            target=await self.prepare_chat(stop)
            async with PageCDP(target['webSocketDebuggerUrl']) as cdp:
                await cdp.call('Page.bringToFront');self.activated=True
                await self.wait_for_chat(cdp,stop)
                await cdp.wait_for_paint()
                await self.probe(cdp)
                checked=0
                for label in ('有面试','有交换'):
                    check_stop()
                    self.budget.reserve()  # 分类加载计一次；菜单展开不另计。
                    await self.click(cdp,kind='menu',filter=label)
                    await self.click(cdp,kind='filter',filter=label)
                    await asyncio.sleep(1)
                    snapshot=await self.probe(cdp)
                    if snapshot.get('selected')!=label:raise CollectorError('filter_failed','未确认消息分类生效，已停止。')
                    # 列表尚在异步替换时等待一次稳定观察，不重发请求。
                    await asyncio.sleep(.5)
                    stable=await self.probe(cdp)
                    if stable.get('selected')!=label or stable['rows']!=snapshot['rows']:
                        raise CollectorError('load_failed','消息分类尚未稳定加载，已停止，不自动重试。')
                    if not stable['rows']:
                        await on_status(checked=checked,skipped=0,reason='当前分类未加载会话；不代表历史没有记录')
                    for row in stable['rows']:
                        check_stop()
                        if row.get('cacheable') and is_synced and await is_synced(row['sync_key'],row['sync_revision']):
                            await on_status(checked=checked,skipped=0,unchanged=1,reason='会话已检查且列表状态未变化，未重复打开')
                            continue
                        if checked>=max_conversations:return
                        if not row['company']:
                            checked+=1
                            await on_status(checked=checked,skipped=1,skip_code='missing_company',reason='会话缺少公司信息，未导入');continue
                        self.budget.reserve()
                        observation=await self.open_and_read(cdp,label,row,stop)
                        checked+=1
                        signals=observation['signals']
                        if not observation['job_title']:
                            if row.get('cacheable') and remember_skipped:await remember_skipped(row['sync_key'],row['sync_revision'])
                            await on_status(checked=checked,skipped=1,skip_code='missing_job_title',reason='会话没有可读取的岗位名称，未导入');continue
                        if not signals:
                            if row.get('cacheable') and remember_skipped:await remember_skipped(row['sync_key'],row['sync_revision'])
                            await on_status(checked=checked,skipped=1,skip_code='resume_confirmation_not_loaded',reason='当前已加载的会话消息中未识别到简历发送成功或面试证据；不代表没有交换');continue
                        value=ProgressObservation(company=observation['company'],job_title=observation['job_title'],
                            job_url=observation['job_url'],resume_exchanged='resume_sent' in signals,
                            interview_stage='detected' if 'interview_record' in signals else 'none',signals=signals,
                            resume_exchange_time=observation.get('resume_exchange_time'),
                            resume_view_time=observation.get('resume_view_time'),
                            sync_key=row['sync_key'] if row.get('cacheable') else None,
                            sync_revision=row['sync_revision'] if row.get('cacheable') else None)
                        await on_record(value)
                        await on_status(checked=checked,skipped=0,reason='已核验并保存会话进度')
