import type {FilterOption} from '../types/search'

interface Props {label:string;options:FilterOption[];value:string[];onChange:(value:string[])=>void;disabled:boolean;regions?:boolean}

export default function FilterChoices({label,options,value,onChange,disabled,regions=false}:Props){
  const unlimited=regions ? value.length===0 : value.includes('0')
  function toggle(code:string){
    if(code==='0'){onChange(regions ? [] : ['0']);return}
    const next=value.includes(code) ? value.filter(v=>v!==code) : [...value.filter(v=>v!=='0'),code]
    onChange(next.length || regions ? next : ['0'])
  }
  const choices=regions ? [{label:'不限',value:'0'},...options] : options
  const count=value.filter(code=>code!=='0').length
  return <fieldset className="filter-choices" aria-label={`${label}（可复选）`} disabled={disabled}><legend>{label}{count>0&&<span className="choice-count">{count}</span>}</legend>
    <div className="choice-list">{choices.map(o=><label key={o.value}>
      <input type="checkbox" checked={o.value==='0' ? unlimited : value.includes(o.value)}
        disabled={regions && value.length>=9 && !value.includes(o.value) && o.value!=='0'} onChange={()=>toggle(o.value)}/>{o.label}
    </label>)}</div>
    {regions && <small>最多选择 9 个区域</small>}
  </fieldset>
}
