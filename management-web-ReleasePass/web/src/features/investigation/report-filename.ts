export function reportFilename(version: number, generatedAt: number): string {
  const parts = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit',
    year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' }).formatToParts(new Date(generatedAt * 1000))
  const value = (type: string) => parts.find((part) => part.type === type)!.value
  return `ReleasePass_Bao-cao-su-co_${value('day')}-${value('month')}-${value('year')}_${value('hour')}-${value('minute')}-${value('second')}_v${version}.pdf`
}
