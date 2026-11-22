"""最小公开 CDP 协议客户端：只连选定页面，不启用自动附加或注入脚本。"""
import asyncio
import json
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx
from websockets.asyncio.client import connect

from app.integrations.collector import CollectorError

DETAIL_TARGET_JS = Path(__file__).with_name('detail_target.js').read_text(encoding='utf-8')
PAINT_READY_JS = """(async()=>{
if(document.visibilityState!=='visible')return {visible:false};
await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
return {visible:document.visibilityState==='visible',has_focus:document.hasFocus()};
})()"""


def search_target(target: dict) -> bool:
    u = urlsplit(target.get("url", ""))
    return (target.get("type") == "page" and u.scheme == "https"
            and (u.hostname == "zhipin.com" or (u.hostname or "").endswith(".zhipin.com"))
            and u.path.rstrip("/") in {"/web/geek/jobs", "/web/geek/job"})


def public_url(url: str) -> str:
    u = urlsplit(url)
    return urlunsplit((u.scheme, u.hostname or "", u.path, "", ""))


class ChromeDiscovery:
    def __init__(self, base_url: str):
        u = urlsplit(base_url)
        if u.scheme != "http" or u.hostname != "127.0.0.1" or u.path not in ("", "/") or u.query or u.fragment or u.username or u.password:
            raise ValueError("Chrome CDP 必须使用无凭证的 http://127.0.0.1 本机地址")
        self.base_url = base_url.rstrip("/")
        self.port = u.port or 80

    async def targets(self) -> list:
        try:
            async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
                response = await client.get(self.base_url + "/json/list")
                response.raise_for_status()
                targets = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CollectorError("source_unavailable", "无法读取专用 Chrome 调试端口，请先手动启动 Chrome。") from exc
        if not isinstance(targets, list):
            raise CollectorError("source_unavailable", "Chrome 调试端口返回了无法识别的数据。")
        return targets

    def validated_target(self, target: dict) -> dict:
        w = urlsplit(target.get("webSocketDebuggerUrl", ""))
        if (w.scheme != "ws" or w.hostname != "127.0.0.1" or w.port != self.port
                or not w.path.startswith("/devtools/page/") or w.query or w.fragment or w.username or w.password):
            raise CollectorError("unsafe_endpoint", "拒绝使用调试端口返回的异常 WebSocket 地址。")
        return target

    async def browser_endpoint(self) -> str:
        """仅接受本机Chrome的浏览器级端点，用于显式创建标签页。"""
        try:
            async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
                response=await client.get(self.base_url+'/json/version')
                response.raise_for_status()
                info=response.json()
            endpoint=info.get('webSocketDebuggerUrl','')
            u=urlsplit(endpoint)
            if (not str(info.get('Browser','')).startswith(('Chrome/','Chromium/','HeadlessChrome/'))
                    or u.scheme!='ws' or u.hostname!='127.0.0.1' or u.port!=self.port
                    or not u.path.startswith('/devtools/browser/') or u.username or u.password or u.query or u.fragment):
                raise CollectorError('unsafe_endpoint','拒绝使用异常浏览器调试端点。')
            return endpoint
        except CollectorError:raise
        except (httpx.HTTPError,ValueError,AttributeError,TypeError):
            raise CollectorError('source_unavailable','无法读取专用Chrome浏览器端点，未打开新页面。') from None

    async def select_workspace(self) -> dict:
        # 只激活已打开的本机工作台，不创建页面，不导航或关闭BOSS。
        for target in await self.targets():
            if not isinstance(target, dict):continue
            u = urlsplit(target.get('url', ''))
            if (target.get('type') == 'page' and u.scheme == 'http'
                    and u.hostname == '127.0.0.1' and u.port == 5173 and u.path in ('', '/')
                    and not u.username and not u.password
                    and str(target.get('title', '')).startswith('JobPilot')):
                return self.validated_target(target)
        raise CollectorError('no_workspace_tab', '未找到已打开的JobPilot工作台，请手动切回查看结果。')

    async def select(self) -> dict:
        targets = await self.targets()
        matches = [t for t in targets if isinstance(t, dict) and search_target(t)]
        if not matches:
            raise CollectorError("no_search_tab", "没有找到 BOSS 搜索结果页。请手动登录、选好搜索条件并打开结果页。")
        if len(matches) != 1:
            raise CollectorError("ambiguous_tab", "存在多个 BOSS 搜索结果页，请只保留一个，避免读取错误的标签页。")
        return self.validated_target(matches[0])


class PageCDP:
    def __init__(self, uri: str):
        self.uri, self.sequence, self.socket = uri, 0, None

    async def __aenter__(self):
        try:
            self.socket = await connect(self.uri, proxy=None, open_timeout=5, close_timeout=2,
                                        max_size=8 * 1024 * 1024)
        except Exception as exc:
            raise CollectorError("source_unavailable", "无法连接选定的 Chrome 标签页；未创建或导航任何页面。") from exc
        return self

    async def __aexit__(self, *_):
        # 仅断开 WebSocket，绝不关闭用户标签页或浏览器。
        try:
            await self.socket.close()
        except Exception:
            pass  # 保留原始的页面限制/读取异常，不被断开连接错误覆盖。

    async def call(self, method: str, params: dict | None = None) -> dict:
        self.sequence += 1
        command_id = self.sequence
        try:
            await self.socket.send(json.dumps({"id": command_id, "method": method, "params": params or {}}))
            async with asyncio.timeout(12):
                while True:
                    message = json.loads(await self.socket.recv())
                    if message.get("method") == "Inspector.detached":
                        raise CollectorError("page_unavailable", "选定标签页已断开，可能被关闭或崩溃；已停止。")
                    if message.get("id") == command_id:
                        if "error" in message:
                            raise CollectorError("cdp_error", "Chrome 拒绝了本次页面操作；没有自动重试。")
                        return message.get("result", {})
        except CollectorError:
            raise
        except TimeoutError as exc:
            raise CollectorError("load_failed", "Chrome 页面操作超时，已停止，不自动重复检索。") from exc
        except Exception as exc:
            raise CollectorError("page_unavailable", "标签页连接异常，已停止；不会切换到其他页面。") from exc

    async def evaluate(self, expression: str, *, await_promise=False) -> dict:
        params={"expression":expression,"returnByValue":True,"timeout":4000}
        if await_promise:params['awaitPromise']=True
        result = await self.call("Runtime.evaluate", params)
        if result.get("exceptionDetails"):
            raise CollectorError("dom_error", "DOM 读取表达式执行失败；没有记录可能包含敏感内容的浏览器异常正文。")
        value = result.get("result", {}).get("value")
        if not isinstance(value, dict):
            raise CollectorError("dom_error", "当前页面未返回可识别的 DOM 结果。")
        return value

    async def wait_for_paint(self):
        """等待真实前台页面绘制；不模拟可见性、焦点或网站事件。"""
        result=await self.call('Runtime.evaluate',{'expression':PAINT_READY_JS,'returnByValue':True,
                                                  'awaitPromise':True,'timeout':3000})
        value=result.get('result',{}).get('value',{})
        if result.get('exceptionDetails') or not value.get('visible'):
            raise CollectorError('page_not_visible','BOSS标签页未处于可绘制的前台状态，未点击岗位。请保持专用Chrome前台且不要最小化。')
        return value

    async def select_job(self, job: dict, context: dict):
        """正常滚动并单击列表卡片空白处，不操作任何沟通/投递控件。"""
        payload = {'url': job['url'], 'title': job['title'], 'context': context}
        # 后台刚导航的Chrome可能接收协议命令但不投递DOM点击。
        # 正常激活真实标签页，等待绘制后再定位，不用焦点/可见性仿真。
        await self.call('Page.bringToFront')
        await self.wait_for_paint()
        result = await self.evaluate(DETAIL_TARGET_JS + '(' + json.dumps({**payload, 'scroll': True}) + ')')
        if result.get('status') != 'scrolled':
            raise CollectorError('page_changed' if result.get('status') == 'page_changed' else 'detail_not_found',
                                 '岗位卡片已变化或未找到，已停止自动详情读取；没有点击其他元素。')
        paint=await self.wait_for_paint()  # 滚动布局与浏览器实际命中位置同步后再计算坐标。
        result = await self.evaluate(DETAIL_TARGET_JS + '(' + json.dumps({**payload, 'scroll': False}) + ')')
        if result.get('status') != 'ready':
            raise CollectorError('page_changed' if result.get('status') == 'page_changed' else 'detail_not_found',
                                 '未找到该岗位安全的卡片点击位置，已停止；不会点击链接、收藏或沟通按钮。')
        point = {'x': result['x'], 'y': result['y'], 'button': 'left', 'clickCount': 1}
        await self.call('Input.dispatchMouseEvent', {**point, 'type': 'mousePressed', 'buttons': 1})
        await self.call('Input.dispatchMouseEvent', {**point, 'type': 'mouseReleased', 'buttons': 0})
        return {'target_url':job['url'],'activation':'Page.bringToFront','visible_before_click':paint['visible'],
                'has_focus':paint.get('has_focus'),'point':{'x':result['x'],'y':result['y']},'hit':result.get('hit')}
