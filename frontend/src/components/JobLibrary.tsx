import {useEffect,useState} from 'react'
import {listLibrary,libraryDetail,importScoredJobs,deleteLibraryJob} from '../api/library'
import type {LibraryList,LibraryDetail} from '../api/library'
import JobDetail,{jobSalary} from './JobDetail'

export default function JobLibrary(){
  const [data,setData]=useState<LibraryList|null>(null),[detail,setDetail]=useState<LibraryDetail|null>(null)
  const [selected,setSelected]=useState<string|null>(null),[draft,setDraft]=useState(''),[query,setQuery]=useState(''),[offset,setOffset]=useState(0)
  const [version,setVersion]=useState(0),[busy,setBusy]=useState(false),[loading,setLoading]=useState(true),[detailLoading,setDetailLoading]=useState(false)
  const [error,setError]=useState(''),[notice,setNotice]=useState('')
  const [pendingDelete,setPendingDelete]=useState<string|null>(null),[deleting,setDeleting]=useState(false)
  useEffect(()=>{
    const controller=new AbortController();setLoading(true);setError('')
    listLibrary(query,offset,controller.signal).then(value=>{setData(value);setSelected(old=>value.items.some(item=>item.id===old)?old:value.items[0]?.id||null)}).catch(e=>{if(!controller.signal.aborted)setError(e.message)}).finally(()=>{if(!controller.signal.aborted)setLoading(false)})
    return()=>controller.abort()
  },[query,offset,version])
  useEffect(()=>{
    setDetail(null);setPendingDelete(null);if(!selected)return
    const controller=new AbortController();setDetailLoading(true)
    libraryDetail(selected,controller.signal).then(setDetail).catch(e=>{if(!controller.signal.aborted)setError(e.message)}).finally(()=>{if(!controller.signal.aborted)setDetailLoading(false)})
    return()=>controller.abort()
  },[selected,version])
  async function organize(){
    setBusy(true);setError('');setNotice('')
    try{const result=await importScoredJobs();setNotice(`${result.message} 新增 ${result.added}、更新 ${result.updated}、移出 ${result.removed}、跳过 ${result.skipped} 项来源。`);setOffset(0);setVersion(v=>v+1)}catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  async function remove(){
    if(!pendingDelete||deleting)return
    setDeleting(true);setError('')
    try{
      await deleteLibraryJob(pendingDelete)
      setNotice('已从精选岗位库删除；之后整理或复筛不会自动加入。原采集任务和评分文件保留。')
      setPendingDelete(null);setSelected(null);setDetail(null)
      if(data?.items.length===1&&offset>0)setOffset(n=>Math.max(0,n-30))
      else setVersion(v=>v+1)
    }catch(e){setError((e as Error).message)}finally{setDeleting(false)}
  }
  return <div className="library-workspace">
    <section className="panel"><div className="section-heading"><h2>入库评分 &gt; {data?.score_threshold??'—'} 分</h2><div className="library-actions"><button disabled={busy||loading||deleting} onClick={()=>setVersion(v=>v+1)}>刷新岗位库</button><button className="primary" disabled={busy||deleting} onClick={()=>void organize()}>{busy?'正在整理…':'整理已有评分入库'}</button></div></div>
    {data&&!data.profile_current&&<p className="notice">请先在「简历上传」解析最新简历。旧简历评分不冒充当前匹配结果。</p>}
    {!!data?.stale_count&&<p className="notice">有 {data.stale_count} 条旧简历或旧规则的库内评分未在当前列表展示，请重新复筛后整理。</p>}
    {notice&&<p role="status" className="notice">{notice}</p>}{error&&<p role="alert" className="error">{error}</p>}
    <form className="library-search" onSubmit={e=>{e.preventDefault();if(deleting)return;setOffset(0);setQuery(draft.trim());setVersion(v=>v+1)}}><label>搜索精选岗位<input placeholder="岗位名称或公司" value={draft} disabled={deleting} onChange={e=>setDraft(e.target.value)}/></label><button disabled={loading||deleting}>搜索</button><span>{data?.total??0} 个当前精选岗位 · 按匹配度排序</span></form>
    <details className="operating-notes"><summary>入库规则</summary><p className="note">新复筛成功后自动入库；整理已有评分只读取本地当前有效来源，不访问BOSS、不调用模型。阈值可在「配置」修改；低分、失败或过期评分不入库。</p></details>
    </section>
    {loading?<p>正在读取岗位库…</p>:!data?.items.length?<section className="panel empty">暂无符合条件的岗位。可以先整理已有评分，或完成采集并启动AI复筛；等于阈值的分数不入库。</section>:<div className="library-grid">
      <div><nav aria-label="精选岗位列表" className="library-list"><ul>{data.items.map(item=><li key={item.id}><button disabled={deleting} aria-pressed={selected===item.id} onClick={()=>setSelected(item.id)}><strong>{item.title}</strong><span>{item.company}</span><span>{jobSalary({fields:item.fields})} · {String(item.fields.location||'地点未提供')}</span><span className="library-score">匹配度 {item.score} / 100</span></button></li>)}</ul></nav>
      <div className="library-pagination"><button disabled={!offset||deleting} onClick={()=>setOffset(n=>Math.max(0,n-30))}>上一页</button><span>{Math.floor(offset/30)+1} / {Math.ceil(data.total/30)}</span><button disabled={offset+30>=data.total||deleting} onClick={()=>setOffset(n=>n+30)}>下一页</button></div></div>
      <div className="library-detail">{detailLoading?<p>正在读取岗位详情…</p>:detail&&<><section className="panel"><div className="section-heading"><h2>匹配度 {detail.score} / 100</h2><button className="library-delete-button" disabled={busy||deleting} onClick={()=>setPendingDelete(detail.id)}>删除此岗位</button></div>
      {pendingDelete===detail.id&&<section className="library-delete-confirm" role="alertdialog" aria-label="删除精选岗位"><h3>确认删除这个岗位？</h3><p>{detail.company} · {detail.title}</p><p className="note">从精选岗位库移除，并阻止同一岗位再次自动入库；原采集任务和评分文件保留。</p><div className="library-actions"><button className="library-delete-button" disabled={deleting} onClick={()=>void remove()}>{deleting?'正在删除…':'确认删除'}</button><button disabled={deleting} onClick={()=>setPendingDelete(null)}>取消</button></div></section>}
      <p className="note">评分依据：简历 V{detail.resume_version} · {detail.model||'历史记录未保存模型名'} · 规则 {detail.rule_version}</p><p className="note">{detail.reviewed_at?`评分时间：${new Date(detail.reviewed_at).toLocaleString('zh-CN')}`:'历史评分未记录完成时间'} · 来源任务 {detail.task_id}</p>{detail.stale&&<p className="notice">此详情评分已不对应当前档案，请重新复筛。</p>}
      <ul className="library-requirements">{detail.requirements.map((item,index)=><li key={index}><strong>{item.requirement}</strong> · {item.priority} · {item.match}<p>{item.reason}</p>{item.evidence&&<p className="note">简历依据：{item.evidence}</p>}</li>)}</ul></section><JobDetail key={detail.id} job={detail.job}/></>}</div>
    </div>}
  </div>
}
