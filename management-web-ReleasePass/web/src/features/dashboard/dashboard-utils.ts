export const cardLink = (id: string, tab: string) => `/admin/cards?${new URLSearchParams({ card: id, tab })}`
export const dashboardTones = {
  amber: 'bg-amber-50 text-amber-800', blue: 'bg-blue-50 text-blue-800',
  slate: 'bg-slate-100 text-slate-600', teal: 'bg-teal-50 text-teal-800',
}
