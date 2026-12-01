import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'

export type ToastKind = 'success' | 'error' | 'info'
type ToastPush = (message: string, kind?: ToastKind) => void
interface ToastItem { id: number; kind: ToastKind; message: string }

const ToastContext = createContext<ToastPush>(() => {})
export function useToast() { return useContext(ToastContext) }

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const nextId = useRef(0)
  const timers = useRef(new Map<number, ReturnType<typeof setTimeout>>())

  const dismiss = useCallback((id: number) => {
    const timer = timers.current.get(id)
    if (timer) { clearTimeout(timer); timers.current.delete(id) }
    setItems(previous => previous.filter(item => item.id !== id))
  }, [])

  const push = useCallback<ToastPush>((message, kind = 'success') => {
    const id = ++nextId.current
    setItems(previous => [...previous.slice(-2), { id, kind, message }])
    timers.current.set(id, setTimeout(() => dismiss(id), 4800))
  }, [dismiss])

  useEffect(() => () => { for (const timer of timers.current.values()) clearTimeout(timer) }, [])

  return <ToastContext.Provider value={push}>
    {children}
    <div className="toast-stack" aria-live="polite" aria-relevant="additions">
      {items.map(item => <ToastCard key={item.id} item={item} onDismiss={() => dismiss(item.id)}/>)}
    </div>
  </ToastContext.Provider>
}

function ToastCard({ item, onDismiss }: { item: ToastItem; onDismiss: () => void }) {
  const glyph = item.kind === 'success' ? '✓' : item.kind === 'error' ? '!' : 'i'
  return <div className={`toast toast-${item.kind}`} role={item.kind === 'error' ? 'alert' : 'status'}>
    <span className="toast-icon" aria-hidden="true">{glyph}</span>
    <p>{item.message}</p>
    <button type="button" className="toast-close" aria-label="关闭提示" onClick={onDismiss}>×</button>
  </div>
}
