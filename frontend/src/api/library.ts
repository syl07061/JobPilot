import type {JobView} from '../types/search'
export interface LibraryItem {
  id:string;url:string;title:string;company:string;score:number;task_id:string;resume_version:number
  resume_parsed_at:string;rule_version:string;model:string|null;reviewed_at:string|null;first_added_at:string;updated_at:string
  fields:JobView['fields']
}
export interface LibraryDetail extends LibraryItem {
  job:JobView;stale:boolean
  requirements:{requirement:string;category:string;priority:string;match:string;reason:string;evidence:string}[]
}
export interface LibraryList {items:LibraryItem[];total:number;offset:number;limit:number;score_threshold:number;stale_count:number;profile_current:boolean}
export interface ImportSummary {added:number;updated:number;removed:number;skipped:number;score_threshold:number;message:string;profile_current:boolean}
async function request<T>(path:string,init:RequestInit={}):Promise<T>{
  const response=await fetch('/api/library'+path,{cache:'no-store',...init})
  const data=await response.json().catch(()=>({detail:'岗位库服务返回异常，请检查后端状态。'}))
  if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'精选岗位库请求失败')
  return data
}
export const listLibrary=(q:string,offset:number,signal?:AbortSignal)=>request<LibraryList>(`?${new URLSearchParams({q,offset:String(offset),limit:'30'})}`,{signal})
export const libraryDetail=(id:string,signal?:AbortSignal)=>request<LibraryDetail>(`/${encodeURIComponent(id)}`,{signal})
export const getLibrarySettings=(signal?:AbortSignal)=>request<{score_threshold:number}>('/settings',{signal})
export const setLibraryThreshold=(score_threshold:number)=>request<ImportSummary>('/settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({score_threshold})})
export const importScoredJobs=()=>request<ImportSummary>('/import-scored',{method:'POST'})
export const deleteLibraryJob=(id:string)=>request<{id:string;deleted:boolean}>(`/${encodeURIComponent(id)}`,{method:'DELETE'})
