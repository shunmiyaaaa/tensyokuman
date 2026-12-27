import { useEffect, useRef, useState, type ReactNode } from 'react'
import { LoaderCircle, X } from 'lucide-react'
import { err } from './api'
export function Action({
  run,
  children,
  className = '',
  disabled = false,
}: {
  run: () => Promise<unknown>
  children: ReactNode
  className?: string
  disabled?: boolean
}) {
  const [busy, setBusy] = useState(false)
  return (
    <button
      type="button"
      className={className}
      disabled={disabled || busy}
      onClick={async () => {
        setBusy(true)
        try {
          await run()
        } catch (e) {
          alert(err(e))
        } finally {
          setBusy(false)
        }
      }}
    >
      {busy ? <LoaderCircle className="spin" /> : null}
      {children}
    </button>
  )
}
export function Modal({ close, children, title }: { close: () => void; children: ReactNode; title: string }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current!
    d.showModal()
    return () => d.close()
  }, [])
  return (
    <dialog
      aria-label={title}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <div>
        <header className="spread">
          <h2>{title}</h2>
          <button className="icon" aria-label="閉じる" onClick={close}>
            <X />
          </button>
        </header>
        <div className="stack">{children}</div>
      </div>
    </dialog>
  )
}
export function Brand() {
  return (
    <div className="brand">
      <img width="36" height="36" alt="" src="/mark.svg" />
      転職マン
    </div>
  )
}
