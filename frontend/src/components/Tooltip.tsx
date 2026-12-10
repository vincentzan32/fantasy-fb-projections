import { createContext, useCallback, useContext, useLayoutEffect, useRef, useState, type ReactNode } from 'react'

// One floating tooltip for the whole app. Marks call show() on pointer/focus and hide() on leave.
// Content is rendered as React children (text nodes), never as raw HTML.

interface TipState { x: number; y: number; content: ReactNode }
interface TipApi { show: (x: number, y: number, content: ReactNode) => void; hide: () => void }

const Ctx = createContext<TipApi>({ show: () => {}, hide: () => {} })

export function TooltipProvider({ children }: { children: ReactNode }) {
  const [tip, setTip] = useState<TipState | null>(null)
  const show = useCallback((x: number, y: number, content: ReactNode) => setTip({ x, y, content }), [])
  const hide = useCallback(() => setTip(null), [])
  return (
    <Ctx.Provider value={{ show, hide }}>
      {children}
      {tip && <Tip tip={tip} />}
    </Ctx.Provider>
  )
}

/** Below-right of the pointer, flipped to the other side of it where it would leave the
 * screen (on a phone that's most of the time). */
function Tip({ tip }: { tip: TipState }) {
  const ref = useRef<HTMLDivElement>(null)
  const [pos, setPos] = useState({ left: tip.x + 14, top: tip.y + 14 })
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const { width, height } = el.getBoundingClientRect()
    let left = tip.x + 14
    let top = tip.y + 14
    if (left + width > window.innerWidth - 8) left = Math.max(8, tip.x - 14 - width)
    if (top + height > window.innerHeight - 8) top = Math.max(8, tip.y - 14 - height)
    setPos({ left, top })
  }, [tip])
  return (
    <div ref={ref} className="tooltip" style={{ ...pos, maxWidth: 'calc(100vw - 16px)' }} role="status">
      {tip.content}
    </div>
  )
}

export const useTooltip = () => useContext(Ctx)

/** Pointer + keyboard handlers that show `content` for a mark. */
export function useTipHandlers(content: ReactNode) {
  const { show, hide } = useTooltip()
  return {
    onPointerMove: (e: React.PointerEvent) => show(e.clientX, e.clientY, content),
    onPointerLeave: hide,
    onFocus: (e: React.FocusEvent<Element>) => {
      const r = e.currentTarget.getBoundingClientRect()
      show(r.right, r.top, content)
    },
    onBlur: hide,
    tabIndex: 0,
  }
}

/** Tooltip row: value first (strong), label second, keyed by a short line of the series color. */
export function TipRow({ color, label, value }: { color?: string; label: string; value: string }) {
  return (
    <div className="flex items-center gap-2 whitespace-nowrap">
      {color && <span style={{ width: 12, height: 2, background: color, display: 'inline-block' }} />}
      <strong className="tabular">{value}</strong>
      <span className="muted">{label}</span>
    </div>
  )
}
