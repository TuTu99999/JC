import { LoaderCircle } from 'lucide-react'
import type { ButtonHTMLAttributes } from 'react'

const styles = {
  primary: 'bg-primary text-white hover:bg-primary-hover',
  secondary: 'border-control-border bg-surface text-text-primary hover:bg-surface-subtle',
  danger: 'bg-danger text-white hover:bg-danger/90',
  ghost: 'text-text-primary hover:bg-surface-subtle',
}

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: keyof typeof styles
  loading?: boolean
  loadingLabel?: string
}

export function Button({ variant = 'primary', loading, loadingLabel = 'Đang xử lý…', disabled, className = '', type = 'button', children, ...props }: Props) {
  return <button {...props} type={type} disabled={disabled || loading} aria-busy={loading || undefined}
    className={`ui-button ${styles[variant]} ${className}`}>
    {loading ? <><LoaderCircle aria-hidden="true" size={20} className="motion-safe:animate-spin" />{loadingLabel}</> : children}
  </button>
}
