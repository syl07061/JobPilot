"""显式启动且可停止的进度同步；状态GET不访问浏览器。"""
import asyncio
from pathlib import Path
import json
from datetime import datetime, timezone

from starlette.concurrency import run_in_threadpool
from app.integrations.collector import CollectorError
from app.integrations.boss_direct.cdp import PageCDP
from app.integrations.boss_direct.safety import collector_lease


class ProgressSync:
    def __init__(self,store,reader,root: Path):
        self.store,self.reader,self.root=store,reader,root
        self.worker=None
        self.stop_event=asyncio.Event()
        path=root/'last_sync.json'
        self.state=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'state':'idle'}
        if self.state['state']=='running':
            self.state.update(state='failed',code='interrupted',message='上次同步被服务重启中断，未自动恢复。')
            self.save()

    def save(self):
        self.root.mkdir(parents=True,exist_ok=True)
        staged=self.root/'last_sync.tmp'
        staged.write_text(json.dumps(self.state,ensure_ascii=False),encoding='utf-8')
        staged.replace(self.root/'last_sync.json')

    def start(self,limit):
        if self.worker and not self.worker.done():raise CollectorError('busy','已有求职进度同步正在进行。')
        if self.reader.budget.status()['exhausted']:raise CollectorError('quota_exhausted','今日读取额度已用完。')
        self.stop_event=asyncio.Event()
        self.state={'state':'running','code':'','checked':0,'saved':0,'skipped':0,'skip_reasons':{},'unchanged':0,'new_records':0,'updated_records':0,'limit':limit,
                    'scope':'loaded_conversations_only','started_at':datetime.now(timezone.utc).isoformat(),
                    'message':'准备自动进入BOSS消息页，再读取“有面试”和“有交换”中已加载的会话；不扫描全部历史。'}
        self.save()
        self.worker=asyncio.create_task(self.run(limit))
        return dict(self.state)

    async def run(self,limit):
        async def record(value):
            saved=await run_in_threadpool(self.store.merge,value,with_change=True)
            self.state['saved']+=1
            if saved['change']=='new':self.state['new_records']+=1
            elif saved['change']=='updated':self.state['updated_records']+=1
            self.save()
        async def status(*,checked,skipped,reason,skip_code=None,unchanged=0):
            self.state.update(checked=checked,message=reason)
            self.state['skipped']+=skipped
            self.state['unchanged']+=unchanged
            if skipped and skip_code in {'missing_company','missing_job_title','resume_confirmation_not_loaded'}:
                counts=self.state['skip_reasons']
                counts[skip_code]=counts.get(skip_code,0)+skipped
            self.save()
        try:
            async def is_synced(key,revision):return await run_in_threadpool(self.store.is_synced,key,revision)
            async def remember_skipped(key,revision):await run_in_threadpool(self.store.remember_skipped,key,revision)
            await self.reader.sync(limit,record,status,self.stop_event,is_synced=is_synced,remember_skipped=remember_skipped)
            self.state.update(state='completed',code='limited_scope',message='本次同步结束。仅检查本次限额内已加载的会话，未读取更早聊天，不代表全部历史。')
        except CollectorError as exc:
            self.state.update(state='stopped' if exc.code=='stopped' else 'failed',code=exc.code,message=str(exc))
            if hasattr(exc,'diagnostics'):self.state['diagnostic']=exc.diagnostics
        except asyncio.CancelledError:
            self.state.update(state='failed',code='interrupted',message='同步被中断，未自动重试，已保存的进度保留。')
            raise
        except Exception:
            self.state.update(state='failed',code='sync_failed',message='同步异常，已停止并保留已保存进度；未自动重试。')
        finally:
            self.state['finished_at']=datetime.now(timezone.utc).isoformat()
            self.save()
            if self.reader.activated:
                try:
                    # 不抢占刚开始的另一项采集，也不关闭任何标签页。
                    with collector_lease(self.reader.root):
                        async with asyncio.timeout(6):
                            target=await self.reader.discovery.select_workspace()
                            async with PageCDP(target['webSocketDebuggerUrl']) as cdp:await cdp.call('Page.bringToFront')
                except Exception:pass
