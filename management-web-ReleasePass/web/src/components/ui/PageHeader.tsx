import type { ReactNode } from 'react'

export function PageHeader({ title, description, action, menu }: {
  title: string; description?: string; action?: ReactNode; menu?: ReactNode
}) {
  return <header className="flex flex-wrap items-start justify-between gap-4">
    <div className="min-w-0">
      <h1 className="text-page font-bold">{title}</h1>
      {description && <p className="mt-1 text-text-secondary">{description}</p>}
    </div>
    {(action || menu) && <div className="flex flex-wrap items-center gap-2">{action}{menu}</div>}
  </header>
}
