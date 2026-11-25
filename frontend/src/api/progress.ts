export type Stage='none'|'detected'|'invited'|'confirmed'|'cancelled'
export type Result='pending'|'next_round'|'passed'|'rejected'|'offer'|'withdrawn'
export interface BossEventTime {text:string;basis:'message_label'|'preceding_group';captured_at:string}
export interface ProgressRecord {
  id:string;company:string;job_title:string;job_url:string|null;resume_exchanged:boolean
  interview_stage:Stage;manual_interview_stage:'invited'|'confirmed'|'cancelled'|null
  interview_time_text:string|null;signals:string[];result:Result;note:string
  first_seen_at:string;last_seen_at:string;source:string;channel?:string|null;interview_at?:string|null
  resume_exchange_time:BossEventTime|null;resume_view_time:BossEventTime|null
  resume_view_status:'viewed'|'not_observed'
}
export interface ManualProgressInput {
  company:string;job_title:string;channel:string;interview_at:string|null
  interview_stage:Exclude<Stage,'none'>;result:Result;note:string
}
export interface SyncState {state:'idle'|'running'|'completed'|'failed'|'stopped';message?:string;checked?:number;saved?:number;skipped?:number;code?:string;skip_reasons?:Record<string,number>;unchanged?:number;new_records?:number;updated_records?:number}
export interface ProgressData {items:ProgressRecord[];sync:SyncState;budget:{remaining:number;used:number;daily_limit:number}}
async function request<T>(path:string,init:RequestInit={}):Promise<T>{
  const response=await fetch('/api/progress'+path,{cache:'no-store',...init})
  const body=await response.json()
  if(!response.ok)throw new Error(typeof body.detail==='string'?body.detail:'求职进度操作失败')
  return body
}
export const getProgress=(signal?:AbortSignal)=>request<ProgressData>('',{signal})
export const addManualProgress=(body:ManualProgressInput)=>request<ProgressRecord>('',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
export const editManualProgress=(id:string,body:ManualProgressInput)=>request<ProgressRecord>(`/${encodeURIComponent(id)}/manual`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
export const syncProgress=(limit:number)=>request<SyncState>('/sync',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({max_conversations:limit})})
export const stopProgress=()=>request<SyncState>('/sync/stop',{method:'POST'})
export const saveProgressResult=(id:string,body:{result:Result;note:string;manual_interview_stage:string;interview_at?:string|null})=>request<ProgressRecord>(`/${encodeURIComponent(id)}/result`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
