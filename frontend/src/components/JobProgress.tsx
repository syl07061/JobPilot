import {useEffect,useState} from 'react'
import {getProgress,syncProgress,stopProgress,saveProgressResult} from '../api/progress'
import type {ProgressData,ProgressRecord,Result} from '../api/progress'
import type {BossEventTime} from '../api/progress'

function EventTime({value}:{value:BossEventTime|null|undefined}){
  if(!value)return <>未获取</>
  return <>{value.text}<small className="note"> · {value.basis==='preceding_group'?'BOSS上方消息分组时间，非精确事件时间':'BOSS消息旁时间标注'}</small><br/><small className="note">BOSS原文，采集于 {new Date(value.captured_at).toLocaleDateString('zh-CN')}</small></>
}

const stages={none:'尚无面试记录',detected:'面试状态待确认',invited:'收到面试邀请',confirmed:'已确认面试',cancelled:'面试已取消'}
const results:Record<Result,string>={pending:'待填写',next_round:'进入下一轮',passed:'面试通过',rejected:'未通过',offer:'收到 Offer',withdrawn:'已退出流程'}
const skipReasons:Record<string,string>={missing_company:'缺少公司信息',missing_job_title:'缺少岗位名称',resume_confirmation_not_loaded:'当前已加载消息中未识别到发送成功或面试证据（不代表未交换简历）'}
function InterviewEditor({item,onSaved}:{item:ProgressRecord;onSaved:()=>Promise<void>}){
  const [result,setResult]=useState<Result>(item.result),[stage,setStage]=useState(item.manual_interview_stage||'auto')
  const [note,setNote]=useState(item.note),[busy,setBusy]=useState(false),[message,setMessage]=useState('')
  useEffect(()=>{setResult(item.result);setStage(item.manual_interview_stage||'auto');setNote(item.note)},[item.id,item.result,item.note,item.manual_interview_stage])
  async function save(){
    setBusy(true);setMessage('')
    try{await saveProgressResult(item.id,{result,note,manual_interview_stage:stage});await onSaved();setMessage('已保存，不会被后续同步覆盖。')}
    catch(error){setMessage((error as Error).message)}finally{setBusy(false)}
  }
  return <details className="progress-editor"><summary>维护面试状态与结果</summary><div className="progress-editor-fields">
    <label>手动确认面试状态<select aria-label="手动确认面试状态" value={stage} disabled={busy} onChange={e=>setStage(e.target.value)}><option value="auto">跟随平台状态</option><option value="invited">收到面试邀请</option><option value="confirmed">已确认面试</option><option value="cancelled">面试已取消</option></select></label>
    <label>面试结果<select aria-label="面试结果" value={result} disabled={busy} onChange={e=>setResult(e.target.value as Result)}>{Object.entries(results).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
    <label className="progress-note">备注<textarea maxLength={2000} rows={3} value={note} disabled={busy} onChange={e=>setNote(e.target.value)} placeholder="可记录面试轮次、反馈或后续安排"/></label>
    <button type="button" disabled={busy} onClick={()=>void save()}>{busy?'正在保存…':'保存面试信息'}</button>
    {message&&<p role="status">{message}</p>}
  </div></details>
}

export default function JobProgress(){
  const [data,setData]=useState<ProgressData|null>(null),[error,setError]=useState(''),[loading,setLoading]=useState(true)
  const [limit,setLimit]=useState(5),[starting,setStarting]=useState(false),[filter,setFilter]=useState('all')
  async function refresh(){const value=await getProgress();setData(value);setError('')}
  useEffect(()=>{
    const controller=new AbortController()
    getProgress(controller.signal).then(setData).catch(e=>{if(!controller.signal.aborted)setError(e.message)}).finally(()=>{if(!controller.signal.aborted)setLoading(false)})
    return()=>controller.abort()
  },[])
  useEffect(()=>{
    if(data?.sync.state!=='running')return
    const controller=new AbortController();let timer:ReturnType<typeof setTimeout>
    async function poll(){try{const value=await getProgress(controller.signal);setData(value);setError('');if(value.sync.state==='running')timer=setTimeout(()=>void poll(),1500)}catch(e){if(!controller.signal.aborted)setError((e as Error).message)}}
    timer=setTimeout(()=>void poll(),1000)
    return()=>{controller.abort();clearTimeout(timer)}
  },[data?.sync.state])
  const running=starting||data?.sync.state==='running'
  async function start(){setStarting(true);setError('');try{const sync=await syncProgress(limit);setData(old=>old?{...old,sync}:old)}catch(e){setError((e as Error).message)}finally{setStarting(false)}}
  async function stop(){try{await stopProgress()}catch(e){setError((e as Error).message)}}
  const items=data?.items||[]
  const shown=items.filter(item=>filter==='all'||filter==='resume'&&item.resume_exchanged||filter==='viewed'&&item.resume_view_status==='viewed'||filter==='unviewed'&&item.resume_exchanged&&item.resume_view_status!=='viewed'||filter==='interview'&&item.interview_stage!=='none'||['detected','invited','confirmed','cancelled'].includes(filter)&&(item.manual_interview_stage||item.interview_stage)===filter)
  const companies=[...new Set(shown.map(item=>item.company))]
  return <div className="progress-workspace">
    <section className="panel"><div className="section-heading"><div><h2>同步求职进度</h2><p>仅统计已交换简历或有面试记录的岗位，普通聊天与索要简历不计入。</p></div><button disabled={loading||running} onClick={()=>void refresh().catch(e=>setError(e.message))}>刷新本地记录</button></div>
      <div className="progress-sync-actions"><label>本次最多读取新／变化会话<input type="number" min={1} max={20} step={1} value={limit} disabled={running} onChange={e=>setLimit(Number(e.target.value))}/></label>
        <button className="primary" disabled={!data||running||!Number.isInteger(limit)||limit<1||limit>20||data.budget.remaining<1} onClick={()=>void start()}>{running?'正在同步…':'同步 BOSS 求职进度'}</button>
        {running&&<button onClick={()=>void stop()}>停止同步</button>}
      </div>
      <p className="note">点击同步会自动进入专用 Chrome 的 BOSS 消息页：已有则复用，没有则新开标签，不影响岗位搜索页。请事先登录；遇登录或安全验证会停止，需手动处理。</p>
      <p className="note">同步会切换“有面试／有交换”分类并打开会话，可能标记为已读；不发送消息、简历或面试回复。</p>
      <p className="note">只读取本次已加载的会话，不滚动加载更早的列表或聊天记录。先检查面试分类，再检查交换分类；本次上限内未覆盖的历史记录不会删除。</p>
      <p className="note">已检查且列表状态未变化的会话直接跳过，不重复打开、不占本次会话上限。新会话或分类／时间／成功提示变化时才读取；已有岗位只更新进度，保留手工面试结果。旧记录首次需关联同步标识，不会新增重复岗位。</p>
      {data&&<p className="note">共用每日读取额度：剩余 <strong>{data.budget.remaining}</strong> / {data.budget.daily_limit} 次。初始读取、每次分类加载和打开会话分别计次，失败尝试也计数。</p>}
      {data&&data.sync.state!=='idle'&&<div role="status" className="notice"><strong>{running?'同步进行中':data.sync.state==='completed'?'本次同步结束':data.sync.state==='stopped'?'同步已停止':'同步未完成'}</strong><p>{data.sync.message}</p><span>本次读取 {data.sync.checked||0} 个会话 · {typeof data.sync.new_records==='number'?`新增 ${data.sync.new_records} · 更新 ${data.sync.updated_records||0} · 未变化免读 ${data.sync.unchanged||0}`:`保存 ${data.sync.saved||0} 次进度观测`} · 未计入 {data.sync.skipped||0}</span></div>}
      {!!data?.sync.skipped&&<div className="note"><strong>本次跳过原因</strong>{Object.keys(data.sync.skip_reasons||{}).length?<ul>{Object.entries(data.sync.skip_reasons||{}).map(([code,count])=><li key={code}>{skipReasons[code]||'未分类原因'}：{count} 个</li>)}</ul>:<p>该旧记录未保存详细原因，无法逐条追溯。</p>}</div>}
      <p className="note">当前自动识别已核验的“附件简历已发送”系统提示。“有面试”先记为待确认；邀请与已确认状态目前由你手动维护，不根据普通聊天猜测。</p>
      {error&&<p role="alert" className="error">{error}</p>}
    </section>
    <div className="progress-stats"><div><strong>{items.length}</strong><span>已记录岗位</span></div><div><strong>{items.filter(i=>i.resume_exchanged).length}</strong><span>已交换简历</span></div><div><strong>{items.filter(i=>i.resume_view_status==='viewed').length}</strong><span>简历已被查看</span></div><div><strong>{items.filter(i=>i.interview_stage!=='none').length}</strong><span>有面试记录</span></div><div><strong>{items.filter(i=>(i.manual_interview_stage||i.interview_stage)==='confirmed').length}</strong><span>已确认面试</span></div></div>
    <section className="panel"><div className="section-heading"><div><h2>按公司查看</h2><p>{companies.length} 家公司 · {shown.length} 个岗位</p></div><label>进度分类<select aria-label="进度分类" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">全部记录</option><option value="resume">已交换简历</option><option value="unviewed">已发送，未见查看记录</option><option value="viewed">简历已被查看</option><option value="interview">全部面试记录</option><option value="detected">面试状态待确认</option><option value="invited">收到面试邀请</option><option value="confirmed">已确认面试</option><option value="cancelled">面试已取消</option></select></label></div>
    {loading?<p>正在读取本地记录…</p>:!shown.length?<p className="empty">暂无符合条件的进度。点击同步后，仅将有明确状态和岗位信息的会话计入。</p>:companies.map(company=><section className="progress-company" key={company}><h3>{company}</h3>{shown.filter(i=>i.company===company).map(item=><article className="progress-job" key={item.id}>
      <div className="section-heading"><h4>{item.job_title}</h4><div className="progress-tags">{item.resume_view_status==='viewed'?<span className="progress-resume-viewed">简历已被查看</span>:item.resume_exchanged&&<span>已发送简历（未见查看记录）</span>}{item.interview_stage!=='none'&&<span>{stages[item.manual_interview_stage||item.interview_stage]}</span>}</div></div>
      <p className="note">来源：BOSS 系统提示／平台分类{item.manual_interview_stage?' · 面试阶段由你手动确认':''}</p>
      <dl><div><dt>简历交换时间</dt><dd><EventTime value={item.resume_exchange_time}/></dd></div><div><dt>对方查看简历时间</dt><dd><EventTime value={item.resume_view_time}/></dd></div></dl>
      {!item.resume_view_time&&<p className="note">{item.resume_view_status==='viewed'?'已确认对方查看过附件简历，但当前未获取对应的BOSS时间标注。':'当前未获取明确的简历查看记录；不代表对方未查看，聊天“已读”不作为查看简历的证据。'}</p>}
      {item.job_url&&<a href={item.job_url} target="_blank" rel="noreferrer">查看 BOSS 岗位</a>}
      {item.interview_stage!=='none'&&<><p>面试结果：{results[item.result]}</p>{item.interview_time_text&&<p>平台时间原文：{item.interview_time_text}</p>}<InterviewEditor item={item} onSaved={refresh}/></>}
    </article>)}</section>)}
    </section>
  </div>
}
