import { ReadPage } from '@/components/ReadUI'

export function Unavailable({ title }: { title: string }) {
  return <ReadPage title={title}><p className="panel text-muted-foreground">Chức năng cần backend hỗ trợ.</p></ReadPage>
}
