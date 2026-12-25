import { useId, type ReactNode } from 'react'

export function Field({ label, description, error, children }: {
  label: string; description?: string; error?: string
  children: (props: { id: string; 'aria-invalid': boolean; 'aria-describedby'?: string }) => ReactNode
}) {
  const id = useId()
  const describedBy = [description && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ')
  return <div className="space-y-1">
    <label htmlFor={id} className="block font-semibold">{label}</label>
    {description && <p id={`${id}-hint`} className="text-xs text-text-secondary">{description}</p>}
    {children({ id, 'aria-invalid': !!error, 'aria-describedby': describedBy || undefined })}
    <div aria-live="polite">{error && <p id={`${id}-error`} className="text-danger">{error}</p>}</div>
  </div>
}
