import {useId,useState} from 'react'
import {addManualProgress,editManualProgress} from '../api/progress'
import type {ManualProgressInput,ProgressRecord,Result} from '../api/progress'
import {stages,results} from './progressLabels'

// datetime-local显示本地时间；提交时带时区，避免后端把北京时间当成UTC。
export function localTime(value:string|null|undefined){
  if(!value)return ''
  const date=new Date(value)
  return new Date(date.getTime()-date.getTimezoneOffset()*60000).toISOString().slice(0,16)
}

export default function ManualProgressForm({item,onSaved,onCancel}:{item?:ProgressRecord;onSaved:(item:ProgressRecord)=>void;onCancel?:()=>void}){
  const id=useId()
  const [company,setCompany]=useState(item?.company||''),[title,setTitle]=useState(item?.job_title||''),[channel,setChannel]=useState(item?.channel||'')
  const [time,setTime]=useState(localTime(item?.interview_at)),[stage,setStage]=useState<ManualProgressInput['interview_stage']>(item?.interview_stage==='none'?'detected':item?.interview_stage||'invited')
  const [result,setResult]=useState<Result>(item?.result||'pending'),[note,setNote]=useState(item?.note||'')
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('')
  async function save(){
    if(busy)return
    if(!company.trim()){setError('请填写公司名称。');return}
    setBusy(true);setError('');setMessage('')
    try{
      const body:ManualProgressInput={company:company.trim(),job_title:title.trim(),channel:channel.trim(),interview_at:time?new Date(time).toISOString():null,interview_stage:stage,result,note:note.trim()}
      const saved=item?await editManualProgress(item.id,body):await addManualProgress(body)
      onSaved(saved);setMessage('面试信息已保存。')
    }catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  return <form className="progress-manual-form" aria-label={item?'编辑手动面试机会':'手动添加面试机会'} onSubmit={e=>{e.preventDefault();void save()}}>
    <fieldset disabled={busy}><div className="progress-editor-fields">
      <label>公司名称（必填）<input required maxLength={300} value={company} onChange={e=>setCompany(e.target.value)} placeholder="输入公司名称"/></label>
      <label>岗位名称<input maxLength={300} value={title} onChange={e=>setTitle(e.target.value)} placeholder="可稍后补充"/></label>
      <label>机会渠道<input maxLength={100} value={channel} onChange={e=>setChannel(e.target.value)} placeholder="如猎聘、LinkedIn、内推、朋友推荐"/></label>
      <label>面试时间<input type="datetime-local" value={time} onChange={e=>setTime(e.target.value)} aria-describedby={id}/></label>
      <label>面试阶段<select aria-label="面试阶段" value={stage} onChange={e=>setStage(e.target.value as ManualProgressInput['interview_stage'])}>{Object.entries(stages).filter(([value])=>value!=='none').map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
      <label>面试结果<select aria-label="面试结果" value={result} onChange={e=>setResult(e.target.value as Result)}>{Object.entries(results).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
      <label className="progress-note">备注<textarea aria-label="备注" maxLength={2000} rows={3} value={note} onChange={e=>setNote(e.target.value)} placeholder="面试轮次、地点／会议方式、反馈或后续安排"/></label>
    </div></fieldset>
    <p className="note" id={id}>时间按当前设备时区（{Intl.DateTimeFormat().resolvedOptions().timeZone}）填写与展示；未确定可留空。仅保存本地记录，不联系招聘方。</p>
    <div className="progress-manual-actions"><button className="primary" type="submit" disabled={busy}>{busy?'正在保存…':item?'保存手动记录':'添加到求职进度'}</button>{onCancel&&<button type="button" disabled={busy} onClick={onCancel}>取消添加</button>}</div>
    {error&&<p className="error" role="alert">{error}</p>}{message&&<p role="status">{message}</p>}
  </form>
}
