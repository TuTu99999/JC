export function PersonLabel({ name, username, image }: { name?: string; username: string; image?: string }) {
  const displayName = name || username
  const initials = displayName.trim().split(/\s+/).slice(0, 2).map((part) => Array.from(part)[0]).join('').toLocaleUpperCase('vi')
  return <span className="inline-flex min-w-0 items-center gap-3">
    {image ? <img src={image} alt="" className="size-11 shrink-0 rounded-full object-cover" />
      : <span aria-hidden="true" className="grid size-11 shrink-0 place-items-center rounded-full bg-primary-soft font-semibold text-primary-hover">{initials}</span>}
    <span className="min-w-0"><strong className="block">{displayName || 'Chưa có tên'}</strong>
      {username && username !== displayName && <span className="text-xs text-text-secondary">@{username}</span>}
    </span>
  </span>
}
