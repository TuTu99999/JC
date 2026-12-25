import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { adminApi } from '@/api/endpoints/admin'
import { QueryView, ReadPage } from '@/components/ReadUI'
import { DataTable } from '@/components/ui/DataTable'
import type { Me } from '@/types/phase-one'
import { UserDirectory } from './UserDirectory'

export function UsersPage({ user }: { user: Me }) {
  const { userId } = useParams()
  return userId ? <UserProfile key={userId} id={userId} /> : <UserDirectory actor={user} />
}

function UserProfile({ id }: { id: string }) {
  const detail = useQuery({ queryKey: ['admin-user', id], queryFn: ({ signal }) => adminApi.user(id, signal) })
  return <ReadPage title={detail.data?.username ?? 'Chi tiết tài khoản'}>
    <Link className="read-link" to="/admin/users">Về danh sách người dùng</Link>
    <QueryView query={detail}>{(item) => <section className="panel space-y-4">
      <h2 className="section-title">Dự án và vai trò</h2>
      <DataTable label="Vai trò theo dự án" rows={item.memberships} rowKey={(row) => row.project_id + row.role} columns={[
        { id: 'project', label: 'Dự án', render: (row) => row.project_name },
        { id: 'role', label: 'Vai trò', render: (row) => row.role },
      ]} emptyMessage="Chưa có vai trò dự án." />
    </section>}</QueryView>
  </ReadPage>
}
