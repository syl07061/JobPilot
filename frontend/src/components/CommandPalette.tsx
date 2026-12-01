import { useEffect, useMemo, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import WorkspaceIcon from './WorkspaceIcon'
import type { WorkspaceIconName } from './WorkspaceIcon'

export interface CommandItem {
  id: string
  label: string
  hint?: string
  group: '工作区' | '操作'
  icon: WorkspaceIconName
  run: () => void
}

interface Props { open: boolean; onClose: () => void; commands: CommandItem[] }

export default function CommandPalette({ open, onClose, commands }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)

  const filtered = useMemo(() => {
    const keyword = query.trim().toLowerCase()
    if (!keyword) return commands
    return commands.filter(command =>
      `${command.label} ${command.hint || ''} ${command.group}`.toLowerCase().includes(keyword))
  }, [commands, query])

  const groups = useMemo(() => {
    const result: { name: string; items: CommandItem[] }[] = []
    for (const command of filtered) {
      const group = result.find(item => item.name === command.group)
      if (group) group.items.push(command)
      else result.push({ name: command.group, items: [command] })
    }
    return result
  }, [filtered])

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open) {
      setQuery('')
      setActive(0)
      dialog.showModal()
      requestAnimationFrame(() => inputRef.current?.focus())
    } else if (dialog.open) {
      dialog.close()
    }
  }, [open])

  useEffect(() => { setActive(0) }, [query])

  useEffect(() => {
    const current = filtered[active]
    if (current) document.getElementById(`command-${current.id}`)?.scrollIntoView({ block: 'nearest' })
  }, [active, filtered])

  function execute(command: CommandItem) {
    onClose()
    command.run()
  }

  function onInputKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setActive(index => filtered.length ? (index + 1) % filtered.length : 0)
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActive(index => filtered.length ? (index - 1 + filtered.length) % filtered.length : 0)
    } else if (event.key === 'Enter') {
      event.preventDefault()
      const command = filtered[active]
      if (command) execute(command)
    } else if (event.key === 'Escape') {
      event.preventDefault()
      onClose()
    }
  }

  return <dialog ref={dialogRef} className="command-dialog" aria-label="快速跳转"
    onCancel={event => { event.preventDefault(); onClose() }} onClose={onClose}>
    <div className="command-search">
      <WorkspaceIcon name="search"/>
      <input ref={inputRef} value={query} onChange={event => setQuery(event.target.value)} onKeyDown={onInputKeyDown}
        placeholder="搜索工作区或操作…" autoComplete="off" spellCheck={false}
        role="combobox" aria-expanded="true" aria-controls="command-list" aria-autocomplete="list"
        aria-activedescendant={filtered[active] ? `command-${filtered[active].id}` : undefined}/>
      <kbd>Esc</kbd>
    </div>
    <div className="command-results" id="command-list" role="listbox" aria-label="命令结果">
      {groups.map(group => <div className="command-group" key={group.name}>
        <p>{group.name}</p>
        {group.items.map(command => {
          const index = filtered.indexOf(command)
          return <button key={command.id} id={`command-${command.id}`} type="button" role="option"
            aria-selected={index === active} className={index === active ? 'is-active' : undefined}
            onMouseEnter={() => setActive(index)} onClick={() => execute(command)}>
            <span className="command-icon"><WorkspaceIcon name={command.icon}/></span>
            <span className="command-copy">
              <strong>{command.label}</strong>
              {command.hint && <small>{command.hint}</small>}
            </span>
            <WorkspaceIcon name="arrow"/>
          </button>
        })}
      </div>)}
      {!filtered.length && <p className="command-empty">没有匹配的工作区或操作。</p>}
    </div>
    <footer className="command-footer">
      <span><kbd>↑</kbd><kbd>↓</kbd> 选择</span>
      <span><kbd>↵</kbd> 打开</span>
      <span><kbd>esc</kbd> 关闭</span>
    </footer>
  </dialog>
}
