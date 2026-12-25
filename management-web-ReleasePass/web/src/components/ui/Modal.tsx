import { useId, useLayoutEffect, useRef, type ReactNode } from 'react'

export function Modal({ open, onClose, title, description, className = '', children, headerAction }: {
  open: boolean; onClose: () => void; title: string; description?: ReactNode; className?: string; children: ReactNode; headerAction?: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  const descriptionId = useId()
  useLayoutEffect(() => {
    const dialog = ref.current
    if (!open || !dialog) return
    const trigger = document.activeElement
    dialog.showModal()
    dialog.querySelector<HTMLElement>('[data-initial-focus]')?.focus()
    return () => {
      dialog.close()
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus()
    }
  }, [open])
  return <dialog ref={ref} className={`ui-dialog ${className}`} aria-labelledby={titleId}
    aria-describedby={description ? descriptionId : undefined}
    onCancel={(event) => { event.preventDefault(); onClose() }}>
    {open && <div className="space-y-4">
      <div className="flex items-center justify-between gap-4">
        <h2 id={titleId} className="text-section font-semibold">{title}</h2>
        {headerAction}
      </div>
      {description && <div id={descriptionId}>{description}</div>}
      {children}
    </div>}
  </dialog>
}
