import {useEffect,useState} from 'react'
import type {FormEvent} from 'react'

interface ModelConfig {base_url:string;model:string;has_api_key:boolean;configured:boolean;source:string}
async function request(options?:RequestInit):Promise<ModelConfig>{
  const response=await fetch('/api/settings/model',options)
  const body=await response.json()
  if(!response.ok)throw new Error(typeof body.detail==='string' ? body.detail : '模型配置请求失败')
  return body
}

export default function ModelSettings(){
  const [saved,setSaved]=useState<ModelConfig|null>(null)
  const [url,setUrl]=useState(''),[model,setModel]=useState(''),[key,setKey]=useState('')
  const [clear,setClear]=useState(false),[busy,setBusy]=useState(true)
  const [error,setError]=useState(''),[notice,setNotice]=useState('')
  async function load(){
    setBusy(true);setError('')
    try{const data=await request();setSaved(data);setUrl(data.base_url);setModel(data.model)}
    catch(err){setError(err instanceof Error ? err.message : '配置加载失败')}
    finally{setBusy(false)}
  }
  useEffect(()=>{void load()},[])
  async function save(event:FormEvent){
    event.preventDefault();setBusy(true);setError('');setNotice('')
    try{
      const data=await request({method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({base_url:url,model,api_key:key || null,clear_api_key:clear})})
      setSaved(data);setUrl(data.base_url);setModel(data.model);setKey('');setClear(false)
      setNotice('模型配置已保存。尚未发起模型请求或验证连通性。')
    }catch(err){setKey('');setError(err instanceof Error ? err.message : '保存失败')}
    finally{setBusy(false)}
  }
  return <section className="panel settings-model" aria-label="大模型配置"><div className="section-heading"><h2>大模型连接</h2>{saved&&<span className="connection-state" data-ready={saved.configured}>{saved.configured?'已配置 · 未验证':'待配置'}</span>}</div>
    <p className="note">OpenAI 兼容 API · 用于简历解析与岗位复筛。保存不会调用模型。</p>
    <form className="model-form" onSubmit={event=>void save(event)}>
      <label>模型 Base URL<input type="url" value={url} maxLength={1000} placeholder="服务商提供的 API 基础地址，例如包含 /v1 的地址" disabled={busy} onChange={e=>setUrl(e.target.value)}/></label>
      <label>模型名称<input value={model} maxLength={200} placeholder="填写服务商支持的模型 ID" disabled={busy} onChange={e=>setModel(e.target.value)}/></label>
      <label>API Key<input type="password" value={key} autoComplete="new-password" spellCheck={false} placeholder={saved?.has_api_key ? '已设置；留空保留原 Key，输入新值替换' : '填写 API Key'} disabled={busy || clear} onChange={e=>setKey(e.target.value)}/></label>
      <label className="inline-check"><input type="checkbox" checked={clear} disabled={busy} onChange={e=>{setClear(e.target.checked);setKey('')}}/>清除已保存的 API Key</label>
      <div className="tabs"><button className="primary" disabled={busy || !saved}>{busy ? '处理中…' : '保存模型配置'}</button>
        <button type="button" disabled={busy} onClick={()=>void load()}>重新读取配置</button></div>
    </form>
    <details className="operating-notes"><summary>密钥保存说明</summary><p className="note">Key 留空保留原值。密钥以未加密文件保存在本机后端，不回传前端、不存入浏览器，由 Git 忽略。</p></details>
    {error && <p role="alert" className="error">{error}</p>}{notice && <p role="status">{notice}</p>}
  </section>
}
