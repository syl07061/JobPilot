import {useEffect,useState} from 'react'
import {getLibrarySettings,setLibraryThreshold} from '../api/library'

export default function LibrarySettings(){
  const [value,setValue]=useState(80),[saved,setSaved]=useState<number|null>(null)
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('')
  useEffect(()=>{const controller=new AbortController();getLibrarySettings(controller.signal).then(data=>{setValue(data.score_threshold);setSaved(data.score_threshold)}).catch(e=>{if(!controller.signal.aborted)setError(e.message)});return()=>controller.abort()},[])
  async function save(){
    if(!Number.isInteger(value)||value<0||value>100){setError('阈值须为0至100的整数');return}
    setBusy(true);setError('');setNotice('')
    try{const data=await setLibraryThreshold(value);setSaved(data.score_threshold);setNotice(`${data.message} 新增 ${data.added}、更新 ${data.updated}、移出 ${data.removed}、跳过 ${data.skipped} 项来源。`)}catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  return <section className="panel settings-library"><h2>精选岗位入库规则</h2>
    <p className="note">评分<strong>严格高于 {saved??'阈值'}</strong> 才入库，等于阈值不入库。</p>
    <form className="model-form" onSubmit={e=>{e.preventDefault();void save()}}><label>入库评分阈值<input type="number" min={0} max={100} step={1} value={value} disabled={busy||saved===null} onChange={e=>setValue(Number(e.target.value))}/></label><button className="primary" disabled={busy||saved===null}>{busy?'正在整理…':'保存阈值并整理已有评分'}</button></form>
    <details className="operating-notes"><summary>保存后会发生什么</summary><p className="note">按当前有效评分本地整理。不达标岗位移出精选库，源文件保留；手动删除的岗位不恢复。不调用模型或消耗BOSS额度。</p></details>
    {notice&&<p role="status" className="notice">{notice}</p>}{error&&<p role="alert" className="error">{error}</p>}
  </section>
}
