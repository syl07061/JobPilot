import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { collectorStatus, getPreview, getTask, startSearch, stopSearch, refreshCurrent, readJobDetail, startAutoDetails, getBudget, setDailyLimit, getFilterOptions } from '../api/search'
import ResultsWorkspace, { states } from '../components/ResultsWorkspace'
import FilterChoices from '../components/FilterChoices'
import ModelSettings from '../components/ModelSettings'
import ResumeUploads from '../components/ResumeUploads'
import AiReview from '../components/AiReview'
import WorkspaceIcon from '../components/WorkspaceIcon'
import JobProgress from '../components/JobProgress'
import JobLibrary from '../components/JobLibrary'
import LibrarySettings from '../components/LibrarySettings'
import TiltTile from '../components/TiltTile'
import CommandPalette from '../components/CommandPalette'
import type { CommandItem } from '../components/CommandPalette'
import { useToast } from '../components/Toast'
import type { CollectorStatus, Preview, SearchTask, ReadingBudget, FilterOptions, NativeFilters } from '../types/search'


const workspace = {
  filters: { label: '筛选条件', title: '筛选条件', description: '先在专用 Chrome 登录并搜索关键词，再设置读取范围。' },
  results: { label: '采集结果', title: '采集结果', description: '查看列表与 JD 读取结果，逐岗位确认信息。' },
  resumes: { label: '简历上传', title: '简历档案', description: '上传简历并解析个人档案，作为 AI 复筛的依据。' },
  review: { label: 'AI 复筛', title: 'AI 岗位复筛', description: '用当前简历评估岗位匹配度，并整理精选岗位。' },
  progress: { label: '求职进度', title: '求职进度', description: '跟踪简历交换、面试与约面状态。' },
  library: { label: '精选岗位库', title: '精选岗位库', description: '浏览评分达标的精选岗位，集中管理意向机会。' },
  config: { label: '配置', title: '工作台配置', description: '管理模型连接、入库规则与读取额度。' },
} as const
const tabs = ['filters', 'results', 'resumes', 'review', 'library', 'progress', 'config'] as const

export default function HomePage() {
  const [tab,setTab]=useState<keyof typeof workspace>('filters')
  const toast = useToast()
  const [paletteOpen,setPaletteOpen]=useState(false)
  const tabsRef = useRef<HTMLDivElement>(null)
  const [indicator, setIndicator] = useState<{x:number;y:number;w:number;h:number}|null>(null)
  const [pages, setPages] = useState(1)
  const [filterOptions, setFilterOptions] = useState<FilterOptions | null>(null)
  const [filters, setFilters] = useState<NativeFilters>({city:'',job_type:['0'],salary:['0'],experience:['0'],regions:[]})
  const filterLoad = useRef(0)
  const [loadingFilters, setLoadingFilters] = useState(false)
  const [status, setStatus] = useState<CollectorStatus | null>(null)
  const [task, setTask] = useState<SearchTask | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [mode, setMode] = useState<'task' | 'preview'>('task')
  const [selected, setSelected] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [enriching, setEnriching] = useState(false)
  const [budget, setBudget] = useState<ReadingBudget | null>(null)
  const [dailyLimit, setDailyLimitDraft] = useState(20)
  const [savingLimit, setSavingLimit] = useState(false)
  const [budgetLoading, setBudgetLoading] = useState(true)
  const [budgetError, setBudgetError] = useState('')

  useLayoutEffect(() => {
    const list = tabsRef.current
    if (!list) return
    const measure = () => {
      const active = list.querySelector<HTMLElement>(`#tab-${tab}`)
      if (active) setIndicator({ x: active.offsetLeft, y: active.offsetTop, w: active.offsetWidth, h: active.offsetHeight })
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(list)
    window.addEventListener('resize', measure)
    return () => { observer.disconnect(); window.removeEventListener('resize', measure) }
  }, [tab])

  useEffect(() => {
    function handleShortcut(event: KeyboardEvent) {
      if (!(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== 'k') return
      event.preventDefault()
      setPaletteOpen(open => !open)
    }
    window.addEventListener('keydown', handleShortcut)
    return () => window.removeEventListener('keydown', handleShortcut)
  }, [])

  async function refreshBudget() {
    setBudgetLoading(true)
    try {
      const value = await getBudget()
      setBudget(value); setBudgetError('')
      return value
    } catch (err) {
      setBudget(null)
      setBudgetError(err instanceof Error ? err.message : '无法确认剩余额度')
      throw err
    } finally { setBudgetLoading(false) }
  }

  async function requireBudget() {
    const value = await refreshBudget()
    if (value.exhausted) throw new Error(`今日已用 ${value.used} / ${value.daily_limit} 次，剩余0次。请先调整每日上限并保存，或等待次日。`)
  }

  async function saveLimit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!Number.isSafeInteger(dailyLimit) || dailyLimit < 1) { setBudgetError('每日上限必须是正整数'); return }
    setSavingLimit(true)
    try {
      const value = await setDailyLimit(dailyLimit)
      setBudget(value); setDailyLimitDraft(value.daily_limit); setBudgetError('')
      setError('')
      toast(`上限已保存为 ${value.daily_limit} 次；今日已用 ${value.used} 次，计数未清空。`)
    } catch (err) { setBudgetError(err instanceof Error ? err.message : '保存失败') }
    finally { setSavingLimit(false) }
  }

  async function refreshStatus() {
    try { setStatus(await collectorStatus()) }
    catch (err) { setError(err instanceof Error ? err.message : '后端连接失败') }
  }

  async function refreshFilters(refresh=false, city?:string) {
    const sequence=++filterLoad.current
    setLoadingFilters(true)
    try {
      const value=await getFilterOptions(refresh,city)
      if(sequence!==filterLoad.current)return
      setFilterOptions(value)
      setFilters(previous=>({...previous,city:value.cities.some(c=>c.value===previous.city) ? previous.city :
        value.cities.find(c=>c.label===value.current.city)?.value || value.cities[0]?.value || ''}))
    } catch(err) {if(sequence===filterLoad.current)setError(err instanceof Error ? err.message : '无法读取BOSS筛选选项')}
    finally {if(sequence===filterLoad.current)setLoadingFilters(false)}
  }

  useEffect(()=>{
    if(filters.city && filterOptions?.region_city!==filters.city)void refreshFilters(false,filters.city)
  },[filters.city])

  useEffect(() => {
    void refreshStatus()
    void refreshFilters()
    void refreshBudget().then(value => setDailyLimitDraft(value.daily_limit)).catch(() => {})
    const id = localStorage.getItem('jobpilot-direct-task-v1')
    if (id) void getTask(id).then(setTask).catch(() => localStorage.removeItem('jobpilot-direct-task-v1'))
  }, [])

  useEffect(() => {
    if (!task || task.state === 'completed') return
    const id = task.id
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      try {
        const value = await getTask(id, controller.signal)
        if (!controller.signal.aborted) {
          setTask(value)
          void refreshBudget().catch(() => {})
          if (value.state !== 'completed') timer = setTimeout(() => void poll(), 2000)
        }
      } catch (err) {
        if (!controller.signal.aborted) setError(`轮询中断；没有重新发起检索。${err instanceof Error ? err.message : ''}`)
      }
    }
    timer = setTimeout(() => void poll(), 1000)
    return () => { controller.abort(); clearTimeout(timer) }
  }, [task?.id, task?.state])

  const busy = submitting || enriching || savingLimit || (!!task && task.state !== 'completed')
  const quotaBlocked = budgetLoading || !budget || budget.exhausted
  const groupCount=filters.job_type.length*filters.salary.length
  const plannedBatches=pages*groupCount
  const regionsReady=filterOptions?.region_city===filters.city
  const jobs = mode === 'preview' ? preview?.jobs || [] : task?.jobs || []
  const current = jobs.find(job => job.id === selected) || jobs[0]
  const selectedCount=filters.regions.length+[...filters.job_type,...filters.salary,...filters.experience].filter(value=>value!=='0').length

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true); setError(''); setMode('task'); setSelected(null)
    try {
      await requireBudget()
      if(!filterOptions || !filters.city || !regionsReady) throw new Error('请先读取当前城市的BOSS筛选和区域选项。')
      if(plannedBatches>20)throw new Error('每组批次×组合数不能超过20批，请缩小本次范围。')
      const value = await startSearch({ max_pages: pages, filters })
      setTask(value)
      setTab('results')
      localStorage.setItem('jobpilot-direct-task-v1', value.id)
    } catch (err) { setError(err instanceof Error ? err.message : '启动失败，请检查专用 Chrome。') }
    finally { setSubmitting(false) }
  }

  async function loadPreview() {
    try {
      const value = await getPreview()
      setPreview(value); setMode('preview'); setSelected(null); setError('')
      return value
    } catch (err) { setError(err instanceof Error ? err.message : '无法读取样本'); throw err }
  }

  async function stop() {
    if (!task) return
    try { setTask(await stopSearch(task.id)) }
    catch (err) { setError(err instanceof Error ? err.message : '停止请求未确认，请检查任务状态。') }
  }

  async function enrich(jobId?: string) {
    if (!task || enriching) return
    setEnriching(true); setError('')
    try { await requireBudget(); setTask(await (jobId ? readJobDetail(task.id, jobId) : refreshCurrent(task.id))) }
    catch (err) { setError(err instanceof Error ? err.message : '读取失败，未自动重试。') }
    finally { setEnriching(false); void refreshBudget().catch(() => {}) }
  }

  async function autoDetails() {
    if (!task || busy) return
    setEnriching(true); setError(''); setMode('task')
    try { await requireBudget(); setTask(await startAutoDetails(task.id)) }
    catch (err) { setError(err instanceof Error ? err.message : '自动JD任务启动失败，没有自动重试。') }
    finally { setEnriching(false) }
  }

  const shortcut = /Mac|iPhone|iPad/.test(navigator.userAgent) ? '⌘ K' : 'Ctrl K'
  const commands: CommandItem[] = [
    ...tabs.map(id => ({
      id: `workspace-${id}`,
      label: workspace[id].title,
      hint: workspace[id].description,
      group: '工作区' as const,
      icon: id,
      run: () => setTab(id),
    })),
    {
      id: 'refresh-budget', label: '刷新剩余额度', hint: '重新读取今日可用读取次数', group: '操作', icon: 'refresh',
      run: () => {
        void refreshBudget()
          .then(value => toast(`剩余额度已刷新：${value.remaining} 次。`))
          .catch(error => toast(error instanceof Error ? error.message : '额度刷新失败。', 'error'))
      },
    },
    {
      id: 'check-chrome', label: '检查专用 Chrome', hint: '确认 BOSS 搜索页是否就绪', group: '操作', icon: 'check',
      run: () => {
        void collectorStatus()
          .then(value => {
            setStatus(value)
            toast(value.available ? '专用 Chrome 已连接，可读取搜索页。' : value.message || '搜索页未就绪。', value.available ? 'success' : 'info')
          })
          .catch(() => toast('Chrome 连接检查失败。', 'error'))
      },
    },
    {
      id: 'preview', label: '查看历史样本', hint: '打开最近一次保存的历史岗位', group: '操作', icon: 'results',
      run: () => {
        void loadPreview()
          .then(() => { setTab('results'); toast('已打开历史样本。', 'info') })
          .catch(() => toast('无法读取历史样本。', 'error'))
      },
    },
  ]

  return <div className="workspace-shell">
    <aside className="workspace-sidebar">
      <div className="workspace-brand"><span className="brand-icon"><WorkspaceIcon name="brand"/></span><strong>JobPilot<span>.</span></strong></div>
      <button className="command-trigger" type="button" onClick={()=>setPaletteOpen(true)} aria-label={`快速跳转（${shortcut}）`}>
        <WorkspaceIcon name="search"/><span>快速跳转</span><kbd>{shortcut}</kbd>
      </button>
      <div className="sidebar-caption">工作区</div>
      <div className="workspace-tabs" role="tablist" aria-label="工作台栏目" ref={tabsRef}>
      <span className="nav-indicator" aria-hidden="true" data-ready={indicator ? 'true' : 'false'}
        style={indicator ? { transform: `translate(${indicator.x}px, ${indicator.y}px)`, width: indicator.w, height: indicator.h } : undefined}/>
      {tabs.map((id,index)=><button key={id} id={`tab-${id}`} role="tab" tabIndex={tab===id ? 0 : -1} aria-selected={tab===id} aria-controls={`panel-${id}`} onClick={()=>setTab(id)} onKeyDown={event=>{
        if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].includes(event.key))return
        event.preventDefault()
        const next=event.key==='Home' ? 0 : event.key==='End' ? tabs.length-1 : (index+(['ArrowRight','ArrowDown'].includes(event.key) ? 1 : tabs.length-1))%tabs.length
        setTab(tabs[next]);document.getElementById(`tab-${tabs[next]}`)?.focus()
      }}><WorkspaceIcon name={id}/>{workspace[id].label}</button>)}
      </div>
      <div className="sidebar-footer"><span className="status-dot" data-online={status?.available === true}/><div><strong>专用 Chrome</strong><small>{status ? status.available ? '可读取搜索页' : '搜索页未就绪' : '检查连接中'}</small></div></div>
    </aside>
    <main>
    <header className="page-header">
      <div className="page-heading" key={tab}>
        <h1>{workspace[tab].title}</h1>
        <p>{workspace[tab].description}</p>
      </div>
      <div className="page-actions">
        {tab==='results' && task && <span className="status-badge" data-state={task.state}>{states[task.state]}{task.state==='running' && task.phase==='details' ? ' · 获取 JD' : ''}</span>}
        {tab==='filters' && <><span className="header-quota">剩余 <strong>{budget?.remaining??'—'}</strong> 次</span><button className="primary" form="search-filters" disabled={busy || quotaBlocked || loadingFilters || !regionsReady || plannedBatches>20 || !status?.available}>{submitting ? '正在启动…' : '开始读取'}</button></>}
      </div>
    </header>
    {error && (tab==='filters' || tab==='results') && <p role="alert" className="error">{error}</p>}
    <div role="tabpanel" id="panel-library" aria-labelledby="tab-library" hidden={tab!=='library'}>
      {tab==='library'&&<JobLibrary/>}
    </div>
    <div role="tabpanel" id="panel-progress" aria-labelledby="tab-progress" hidden={tab!=='progress'}>
      {tab==='progress' && <JobProgress/>}
    </div>
    <div role="tabpanel" id="panel-review" aria-labelledby="tab-review" hidden={tab!=='review'}>
      {tab==='review' && <AiReview key={task?.id} task={mode==='task' ? task : null}/>}
    </div>
    <div role="tabpanel" id="panel-resumes" aria-labelledby="tab-resumes" hidden={tab!=='resumes'}>
      {tab==='resumes' && <ResumeUploads/>}
    </div>
    <div role="tabpanel" id="panel-config" aria-labelledby="tab-config" hidden={tab!=='config'}>
    <div className="settings-grid">
    {tab==='config' && <ModelSettings/>}
    <section className="panel settings-budget" aria-label="读取额度">
      <h2>每日读取额度</h2>
      {budget ? <div className="budget-overview" role="status"><div><strong>{budget.remaining}</strong><span>剩余次数</span></div><dl><div><dt>今日上限</dt><dd>{budget.daily_limit}</dd></div><div><dt>已使用</dt><dd>{budget.used}</dd></div></dl></div> : <p>{budgetLoading ? '正在读取今日额度…' : '剩余额度尚未确认，暂不能开始读取。'}</p>}
      <form className="search-form" onSubmit={event => void saveLimit(event)}>
        <label>每日读取上限<input type="number" min={1} step={1} required value={dailyLimit} disabled={busy || budgetLoading} onChange={event => setDailyLimitDraft(Number(event.target.value))} /></label>
        <button type="submit" disabled={busy || budgetLoading}>{savingLimit ? '保存中…' : '保存上限'}</button>
      </form>
      <button type="button" className="link-button" disabled={budgetLoading} onClick={() => void refreshBudget().catch(() => {})}>刷新剩余额度</button>
      <details className="operating-notes"><summary>计数与重置规则</summary><p className="note">JobPilot 本地上限，非 BOSS 官方额度。列表、刷新和 JD 共用计数，失败也计次；修改上限不清空记录。</p>{budget&&<p className="note">{budget.date} · 北京时间每日 00:00 换日 · {budget.limit_source==='local_settings'?'本地设置':'环境默认值'}</p>}</details>
      {budget?.exhausted && <p className="notice">今日剩余0次；可调整上限并保存，保存不会自动开始或恢复任务。</p>}
      {budgetError && <p role="alert" className="error">{budgetError}</p>}
    </section>
    {tab==='config' && <LibrarySettings/>}
    </div>
    </div>
    <div role="tabpanel" id="panel-filters" aria-labelledby="tab-filters" hidden={tab!=='filters'}>
    <div className="filter-workspace">
    <section className="panel filter-main">
      <div className="section-heading"><div><h2>岗位初筛条件</h2><p>选择城市、读取批次与平台原生筛选条件。</p></div></div>
      <form id="search-filters" onSubmit={event => void submit(event)} className="filter-form">
        <label>工作城市<select aria-label="工作城市" required value={filters.city} disabled={busy} onChange={e=>setFilters({...filters,city:e.target.value,regions:[]})}>
          <option value="">请选择城市</option>{filterOptions?.cities.map(c=><option key={c.value} value={c.value}>{c.label}</option>)}</select></label>
        <label>每组读取几页 / 批次<input type="number" required min={1} max={20} value={pages} disabled={busy} onChange={e => setPages(Number(e.target.value))} /></label>

        <div className="filter-options-grid">
          <FilterChoices label="工作区域" regions options={regionsReady ? filterOptions?.regions || [] : []} value={filters.regions} disabled={busy || loadingFilters || !regionsReady} onChange={regions=>setFilters({...filters,regions})}/>
          {([['job_type','求职类型'],['salary','薪资待遇'],['experience','工作经验']] as const).map(([key,label])=><FilterChoices key={key} label={label} value={filters[key]} options={filterOptions?.[key] || []} disabled={busy || loadingFilters || !filterOptions} onChange={value=>setFilters({...filters,[key]:value})}/>)}
        </div>
      </form>
      <div className="filter-footer"><span>{selectedCount ? `已选 ${selectedCount} 项条件` : '不限筛选条件'}</span><div><button type="button" className="link-button" disabled={busy||!selectedCount} onClick={()=>setFilters(previous=>({...previous,job_type:['0'],salary:['0'],experience:['0'],regions:[]}))}>清空已选</button><button type="button" className="link-button" disabled={busy || loadingFilters} onClick={()=>void refreshFilters(true,filters.city || undefined)}>{loadingFilters ? '正在读取选项…' : '刷新BOSS筛选选项'}</button></div></div>
      <details className="operating-notes">
        <summary>查看筛选与读取规则</summary>
        <p className="note">同一条件内任一满足，不同条件同时满足。“经验不限”是平台的一种经验要求，与不筛选的“不限”不同。经验和行政区使用原生多选；求职类型、薪资原生只能单选，JobPilot拆成组合依次检索，结果按岗位链接合并去重。</p>
        <p className="note">每组先提交条件，核对BOSS实际选中项后再读列表与JD。保留当前公开关键词，清除其他旧条件（包括商圈、地铁）。每组搜索加载与首批读取合计一次额度；遇限制或加载失败停止全部组合，不自动重试。</p>
        <p className="note">首次建议1页；任务期间请勿操作该结果页，也请停止其他程序对同一 Chrome 的控制。遇登录或安全验证立即停止，不绕过。</p>
      </details>
    </section>
    <aside className="filter-rail" aria-label="读取准备">
      <TiltTile className="plan-tile"><div className="tile-heading"><span>本次读取计划</span><WorkspaceIcon name="results"/></div><div className="plan-number"><strong>{plannedBatches}</strong><span>批列表</span></div><p>本次 {groupCount} 组检索 × 每组 {pages} 批</p><div className="plan-quota"><span>今日剩余</span><strong>{budget?.remaining??'—'} 次</strong></div><p className="note">打开 JD 另计次数；额度不足时保留已读结果。</p>{plannedBatches>20&&<p className="error" role="alert">超过单任务20批，请缩小范围。</p>}</TiltTile>
      <section className="panel source-tile"><div className="tile-heading"><h2>搜索页</h2><span className="status-dot" data-online={status?.available===true}/></div><p role="status" className={status?.available?'source-ready':'note'}>{status?.available?'已连接 BOSS 搜索页':status?.message||'正在检查本机 Chrome…'}</p>{status?.source_page&&<p className="source-title">{status.source_page.title}</p>}<button type="button" onClick={()=>void refreshStatus()}>检查当前搜索页</button></section>
      <p className="reading-reminder">读取 JD 时请保持专用 Chrome 的 BOSS 标签页在前台，勿切换或最小化。</p>
    </aside>
    </div>
    </div>
    <div role="tabpanel" id="panel-results" aria-labelledby="tab-results" hidden={tab!=='results'}>
      <ResultsWorkspace task={task} preview={mode==='preview' ? preview : null} budget={budget} jobs={jobs} current={current}
        busy={busy || quotaBlocked} onSelect={setSelected} onPreview={() => void loadPreview().catch(() => {})}
        onShowTask={() => { setMode('task'); setSelected(null) }} onStop={() => void stop()}
        onRefresh={() => void enrich()} onAutoDetails={() => void autoDetails()} onReadJD={id => void enrich(id)}/>
    </div>
    </main>
    <CommandPalette open={paletteOpen} onClose={()=>setPaletteOpen(false)} commands={commands}/>
  </div>
}
