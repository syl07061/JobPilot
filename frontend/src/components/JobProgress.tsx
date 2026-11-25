import {useEffect,useState} from 'react'
import {getProgress,syncProgress,stopProgress,saveProgressResult} from '../api/progress'
import type {ProgressData,ProgressRecord,Result} from '../api/progress'
import type {BossEventTime} from '../api/progress'
import ManualProgressForm,{localTime} from './ManualProgressForm'
import {stages,results} from './progressLabels'
import TiltTile from './TiltTile'

function EventTime({value}:{value:BossEventTime|null|undefined}){
  if(!value)return <>未获取</>
  return <>{value.text}<small className="note"> · {value.basis==='preceding_group'?'BOSS上方消息分组时间，非精确事件时间':'BOSS消息旁时间标注'}</small><br/><small className="note">BOSS原文，采集于 {new Date(value.captured_at).toLocaleDateString('zh-CN')}</small></>
}

const skipReasons:Record<string,string>={missing_company:'缺少公司信息',missing_job_title:'缺少岗位名称',resume_confirmation_not_loaded:'当前已加载消息中未识别到发送成功或面试证据（不代表未交换简历）'}
const effectiveStage=(item:ProgressRecord)=>item.manual_interview_stage||item.interview_stage
function InterviewEditor({item,onSaved}:{item:ProgressRecord;onSaved:(item:ProgressRecord)=>void}){
  const [result,setResult]=useState<Result>(item.result),[stage,setStage]=useState(item.manual_interview_stage||'auto')
  const [time,setTime]=useState(localTime(item.interview_at)),[note,setNote]=useState(item.note),[busy,setBusy]=useState(false),[message,setMessage]=useState(''),[error,setError]=useState('')
  useEffect(()=>{setResult(item.result);setStage(item.manual_interview_stage||'auto');setNote(item.note);setTime(localTime(item.interview_at))},[item.id,item.result,item.note,item.manual_interview_stage,item.interview_at])
  async function save(){
    if(busy)return
    setBusy(true);setMessage('');setError('')
    try{const saved=await saveProgressResult(item.id,{result,note,manual_interview_stage:stage,interview_at:time?new Date(time).toISOString():null});onSaved(saved);setMessage('已保存；手动进度、面试时间和备注不会被后续同步覆盖。')}
    catch(error){setError((error as Error).message)}finally{setBusy(false)}
  }
  return <details className="progress-editor"><summary>更新求职进度</summary><p className="note">微信、电话或线下约面后，可在此更新，不需要BOSS出现面试卡片。BOSS面试状态：{stages[item.interview_stage]}。选择「跟随平台状态」可撤销手动阶段；若平台尚无面试，请将结果设为「待填写」并清空面试时间。</p><form aria-label="更新求职进度" onSubmit={e=>{e.preventDefault();void save()}}><div className="progress-editor-fields">
    <label>手动确认面试状态<select aria-label="手动确认面试状态" value={stage} disabled={busy} onChange={e=>setStage(e.target.value)}><option value="auto">跟随平台状态</option><option value="invited">收到面试邀请</option><option value="confirmed">已约面</option><option value="cancelled">面试已取消</option></select></label>
    <label>面试结果<select aria-label="面试结果" value={result} disabled={busy} onChange={e=>setResult(e.target.value as Result)}>{Object.entries(results).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
    <label>面试时间<input type="datetime-local" value={time} disabled={busy} onChange={e=>setTime(e.target.value)}/></label>
    <label className="progress-note">备注<textarea aria-label="备注" maxLength={2000} rows={3} value={note} disabled={busy} onChange={e=>setNote(e.target.value)} placeholder="可记录约面渠道、面试轮次、地点、反馈或后续安排"/></label>
    <p className="note progress-note">时间按当前设备时区（{Intl.DateTimeFormat().resolvedOptions().timeZone}）填写；未确定可留空。</p>
    <button type="submit" disabled={busy}>{busy?'正在保存…':'保存面试信息'}</button>
    {message&&<p role="status">{message}</p>}{error&&<p role="alert" className="error">{error}</p>}
  </div></form></details>
}

export default function JobProgress(){
  const [data,setData]=useState<ProgressData|null>(null),[error,setError]=useState(''),[loading,setLoading]=useState(true)
  const [limit,setLimit]=useState(5),[starting,setStarting]=useState(false),[filter,setFilter]=useState('all')
  const [adding,setAdding]=useState(false),[notice,setNotice]=useState(''),[source,setSource]=useState('all')
  async function refresh(){const value=await getProgress();setData(value);setError('')}
  function manualSaved(item:ProgressRecord,created=false){
    setData(old=>old?{...old,items:[item,...old.items.filter(row=>row.id!==item.id)]}:old)
    if(created){setAdding(false);setFilter('all');setSource('all');setNotice('已手动添加面试机会，保存在本地数据库。')}
    if(!data)void refresh().catch(()=>setError('记录已保存，但列表刷新失败，请稍后刷新本地记录。'))
  }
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
  const shown=items.filter(item=>(source==='all'||item.source===source)&&(filter==='all'||filter==='resume'&&item.resume_exchanged||filter==='viewed'&&item.resume_view_status==='viewed'||filter==='unviewed'&&item.resume_exchanged&&item.resume_view_status!=='viewed'||filter==='interview'&&effectiveStage(item)!=='none'||['detected','invited','confirmed','cancelled'].includes(filter)&&effectiveStage(item)===filter))
  const companies=[...new Set(shown.map(item=>item.company))]
  return <div className="progress-workspace">
    <div className="progress-actions-grid" data-adding={adding}>
    <section className="panel manual-opportunity"><div className="section-heading"><h2>其他渠道的机会</h2></div>
      <p className="note">记录内推、微信或其他平台的面试机会。</p>
      <button className="primary" disabled={adding} onClick={()=>{setAdding(true);setNotice('')}}>手动添加机会</button>
      {adding&&<ManualProgressForm onSaved={item=>manualSaved(item,true)} onCancel={()=>setAdding(false)}/>}
      {notice&&<p className="notice" role="status">{notice}</p>}
    </section>
    <section className="panel progress-sync"><div className="section-heading"><h2>BOSS 进度同步</h2><button disabled={loading||running} onClick={()=>void refresh().catch(e=>setError(e.message))}>刷新本地记录</button></div>
      <div className="progress-sync-actions"><label>本次最多读取新／变化会话<input type="number" min={1} max={20} step={1} value={limit} disabled={running} onChange={e=>setLimit(Number(e.target.value))}/></label>
        <button className="primary" disabled={!data||running||!Number.isInteger(limit)||limit<1||limit>20||data.budget.remaining<1} onClick={()=>void start()}>{running?'正在同步…':'同步 BOSS 求职进度'}</button>
        {running&&<button onClick={()=>void stop()}>停止同步</button>}
      </div>
      <p className="note">同步将打开会话，可能标记为已读；不会发送消息或简历。{data&&<> 今日剩余 <strong>{data.budget.remaining}</strong> 次。</>}</p>
      <details className="operating-notes"><summary>同步范围与额度规则</summary>
        <p className="note">自动进入专用 Chrome 消息页，请先登录。仅记录明确的简历交换／面试证据，不统计普通聊天和索要简历；遇登录或验证限制即停止。</p>
        <p className="note">只检查本次已加载的会话与消息，先面试、后交换，不加载更早历史。未变化的会话免读；同步不会覆盖手动阶段、时间、结果或备注，不会删除历史记录。</p>
        <p className="note">初始读取、分类加载和打开会话共用每日额度，失败也计次。平台面试分类先记为待确认；具体邀请／约面状态由你维护。</p>
      </details>
      {data&&data.sync.state!=='idle'&&<div role="status" className="notice"><strong>{running?'同步进行中':data.sync.state==='completed'?'本次同步结束':data.sync.state==='stopped'?'同步已停止':'同步未完成'}</strong><p>{data.sync.message}</p><span>本次读取 {data.sync.checked||0} 个会话 · {typeof data.sync.new_records==='number'?`新增 ${data.sync.new_records} · 更新 ${data.sync.updated_records||0} · 未变化免读 ${data.sync.unchanged||0}`:`保存 ${data.sync.saved||0} 次进度观测`} · 未计入 {data.sync.skipped||0}</span></div>}
      {!!data?.sync.skipped&&<div className="note"><strong>本次跳过原因</strong>{Object.keys(data.sync.skip_reasons||{}).length?<ul>{Object.entries(data.sync.skip_reasons||{}).map(([code,count])=><li key={code}>{skipReasons[code]||'未分类原因'}：{count} 个</li>)}</ul>:<p>该旧记录未保存详细原因，无法逐条追溯。</p>}</div>}
      {error&&<p role="alert" className="error">{error}</p>}
    </section>
    </div>
    <div className="progress-stats"><TiltTile><strong>{items.length}</strong><span>已记录岗位</span></TiltTile><TiltTile><strong>{items.filter(i=>i.resume_exchanged).length}</strong><span>已交换简历</span></TiltTile><TiltTile><strong>{items.filter(i=>i.resume_view_status==='viewed').length}</strong><span>简历已被查看</span></TiltTile><TiltTile><strong>{items.filter(i=>effectiveStage(i)!=='none').length}</strong><span>有面试记录</span></TiltTile><TiltTile className="stat-featured"><strong>{items.filter(i=>effectiveStage(i)==='confirmed').length}</strong><span>已约面</span></TiltTile></div>
    <section className="panel"><div className="section-heading"><div><h2>按公司查看</h2><p>{companies.length} 家公司 · {shown.length} 个岗位</p></div><div className="progress-filters"><label>记录来源<select aria-label="记录来源" value={source} onChange={e=>setSource(e.target.value)}><option value="all">全部来源</option><option value="manual">手动添加</option><option value="boss_chat_dom">BOSS 同步</option></select></label><label>进度分类<select aria-label="进度分类" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">全部记录</option><option value="resume">已交换简历</option><option value="unviewed">已发送，未见查看记录</option><option value="viewed">简历已被查看</option><option value="interview">全部面试记录</option><option value="detected">面试状态待确认</option><option value="invited">收到面试邀请</option><option value="confirmed">已约面</option><option value="cancelled">面试已取消</option></select></label></div></div>
    {loading?<p>正在读取本地记录…</p>:!shown.length?<p className="empty">暂无符合条件的进度。可以手动添加面试机会，或同步 BOSS 的简历交换与面试记录。</p>:companies.map(company=><section className="progress-company" key={company}><h3>{company}</h3>{shown.filter(i=>i.company===company).map(item=><article className="progress-job" key={item.id}>
      <div className="section-heading"><h4>{item.job_title||'岗位未填写'}</h4><div className="progress-tags">{item.source==='manual'&&<span className="progress-manual-tag">手动添加</span>}{item.resume_view_status==='viewed'?<span className="progress-resume-viewed">简历已被查看</span>:item.resume_exchanged&&<span>已发送简历（未见查看记录）</span>}{effectiveStage(item)!=='none'&&<span>{stages[effectiveStage(item)]}{item.manual_interview_stage?'（手动更新）':''}</span>}</div></div>
      <p className="note">{item.source==='manual'?`来源：手动添加 · 渠道：${item.channel||'未填写'}`:`来源：BOSS 系统提示／平台分类${item.manual_interview_stage?' · 面试阶段由你手动确认':''}`}</p>
      {item.source==='manual'?<p>面试时间：{item.interview_at?new Date(item.interview_at).toLocaleString('zh-CN',{hour12:false}):'待安排'}</p>:<><dl><div><dt>简历交换时间</dt><dd><EventTime value={item.resume_exchange_time}/></dd></div><div><dt>对方查看简历时间</dt><dd><EventTime value={item.resume_view_time}/></dd></div></dl>
      {!item.resume_view_time&&<p className="note">{item.resume_view_status==='viewed'?'已确认对方查看过附件简历，但当前未获取对应的BOSS时间标注。':'当前未获取明确的简历查看记录；不代表对方未查看，聊天“已读”不作为查看简历的证据。'}</p>}</>}
      {item.job_url&&<a href={item.job_url} target="_blank" rel="noreferrer">查看 BOSS 岗位</a>}
      {effectiveStage(item)!=='none'&&<><p>面试结果：{results[item.result]}</p>{item.source!=='manual'&&<p>手动面试时间：{item.interview_at?new Date(item.interview_at).toLocaleString('zh-CN',{hour12:false}):'待安排'}</p>}{item.interview_time_text&&<p>平台时间原文：{item.interview_time_text}</p>}</>}
      {item.note&&<p className="progress-saved-note">备注：{item.note}</p>}
      {item.source==='manual'?<details className="progress-editor"><summary>编辑手动记录</summary><ManualProgressForm item={item} onSaved={manualSaved}/></details>:<InterviewEditor item={item} onSaved={manualSaved}/>}
    </article>)}</section>)}
    </section>
  </div>
}
