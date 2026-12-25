import { useState, type ReactNode } from 'react'
import { Button } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/PageHeader'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { PersonLabel } from '@/components/ui/PersonLabel'
import { ArtifactLabel } from '@/components/ui/ArtifactLabel'
import { CardSummary } from '@/components/ui/CardSummary'
import { CopyId } from '@/components/ui/CopyId'
import { EvidencePanel } from '@/components/ui/EvidencePanel'
import { Timeline } from '@/components/ui/Timeline'
import { EmptyState } from '@/components/ui/EmptyState'
import { InlineFeedback } from '@/components/ui/InlineFeedback'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { Drawer } from '@/components/ui/Drawer'
import { Tabs } from '@/components/ui/Tabs'
import { DataTable } from '@/components/ui/DataTable'
import { Field } from '@/components/ui/Field'
import { ErrorDetails } from '@/components/ui/ErrorDetails'
import { Skeleton } from '@/components/ui/Skeleton'
import { PageState } from '@/components/ui/PageState'
import { CardServiceChip } from '@/components/ui/CardServiceChip'

const person = { name: 'Nguyễn Minh Anh', username: 'minhanh' }
const artifact = { name: 'Ứng dụng mẫu', packageName: 'vn.releasepass.sample', versionName: '2.0', versionCode: '20' }
const cardId = 'RP-DEMO-0000-0000-0001'
const when = 1_797_000_000
const rows = [{ id: '1', name: 'Bản thử nghiệm' }, { id: '2', name: 'Bản ổn định' }, { id: '3', name: 'Bản xem trước' }]
const columns = [{ id: 'name', label: 'Tên bản phát hành', render: (row: typeof rows[number]) => row.name,
  compare: (a: typeof rows[number], b: typeof rows[number]) => a.name.localeCompare(b.name, 'vi') }]

function Sample({ name, children }: { name: string; children: ReactNode }) {
  return <section className="panel space-y-4">
    <h2 className="text-section font-semibold">{name}</h2>
    {children}
  </section>
}

export default function UiGallery() {
  const [drawer, setDrawer] = useState(false)
  const [dialog, setDialog] = useState(false)
  const [confirmed, setConfirmed] = useState(false)
  return <main className="mx-auto max-w-[1440px] space-y-6 p-6 xl:p-8">
    <PageHeader title="Thư viện giao diện" description="Dữ liệu minh họa. Dùng Tab để kiểm tra focus, các phím mũi tên để đổi tab và Escape để đóng hộp thoại." />
    <Sample name="Button">
      <div className="flex flex-wrap gap-2">
        <Button>Tiếp tục</Button><Button variant="secondary">Xem chi tiết</Button>
        <Button variant="danger">Thu hồi</Button><Button variant="ghost">Bỏ qua</Button>
        <Button loading loadingLabel="Đang lưu…">Lưu</Button><Button disabled>Đã khóa</Button>
      </div>
      <InlineFeedback state="warning">Nút bị khóa khi thiếu thông tin bắt buộc.</InlineFeedback>
    </Sample>
    <Sample name="PageHeader">
      <PageHeader title="Yêu cầu phát hành (minh họa)" description="Theo dõi trạng thái bản APK." action={<Button>Tạo yêu cầu</Button>} />
    </Sample>
    <Sample name="StatusBadge">
      <div className="flex flex-wrap gap-2">
        {(['DRAFT', 'PENDING_APPROVAL', 'APPROVED', 'CONNECTED', 'PIN_VERIFIED', 'CARD_ISSUED', 'IN_READER',
          'REVOKED', 'SIGNATURE_VALID', 'DEPLOYABLE', 'GRANT_PENDING', 'GRANT_ACCEPTED', 'STARTED', 'SUCCEEDED',
          'UNKNOWN', 'EXPIRING', 'FAILED'] as const).map((status) => <StatusBadge key={status} status={status} />)}
      </div>
    </Sample>
    <Sample name="PersonLabel / ArtifactLabel / CardSummary">
      <PersonLabel {...person} /><ArtifactLabel {...artifact} />
      <CardSummary owner={person} status="CARD_ISSUED" imageName="Android thử nghiệm" cardId={cardId} />
      <CardSummary status="IN_READER" cardId="" />
    </Sample>
    <Sample name="CopyId">
      <CopyId value={cardId} label="Card ID minh họa" />
      <CopyId value={cardId} label="Card ID bị khóa" disabled />
      <CopyId value="" label="Card ID" />
    </Sample>
    <Sample name="EvidencePanel / Timeline">
      <EvidencePanel entries={[
        { id: 'signature', label: 'Chữ ký', result: 'Chữ ký hợp lệ', state: 'success', source: 'Backend minh họa', seconds: when },
        { id: 'approval', label: 'Hiệu lực duyệt', result: 'Đã hết hạn', state: 'error', source: 'Backend minh họa', seconds: when },
      ]} />
      <EvidencePanel entries={[]} />
      <Timeline entries={[{ id: '1', actor: person.name, action: 'Đã gửi yêu cầu', result: 'Chờ duyệt', seconds: when }]} />
      <Timeline entries={[]} />
    </Sample>
    <Sample name="EmptyState / InlineFeedback / Skeleton">
      <EmptyState action={<Button variant="secondary">Tải lại</Button>}>Chưa có yêu cầu minh họa.</EmptyState>
      <InlineFeedback state="loading">Đang gửi yêu cầu…</InlineFeedback>
      <InlineFeedback state="error">Không thể lưu yêu cầu.</InlineFeedback>
      <InlineFeedback state="success">Đã lưu yêu cầu.</InlineFeedback>
      <InlineFeedback state="info">Phiên bản đang chờ duyệt.</InlineFeedback>
      <Skeleton />
    </Sample>
    <Sample name="ConfirmDialog / Drawer">
      <div className="flex flex-wrap gap-2">
        <Button variant="danger" onClick={() => { setConfirmed(false); setDialog(true) }}>Thu hồi thẻ</Button>
        <Button variant="secondary" onClick={() => setDrawer(true)}>Mở ngăn</Button>
      </div>
      <ConfirmDialog open={dialog} onClose={() => setDialog(false)} onConfirm={() => { setDialog(false); setConfirmed(true) }}
        action="Thu hồi thẻ" subject={person.name} consequence="Thẻ sẽ mất quyền ký." reasonLabel="Lý do thu hồi" />
      <InlineFeedback state="success">{confirmed && 'Đã xác nhận thu hồi thẻ minh họa.'}</InlineFeedback>
      <Drawer open={drawer} onClose={() => setDrawer(false)} title="Chi tiết minh họa"><ArtifactLabel {...artifact} /></Drawer>
    </Sample>
    <Sample name="Tabs / DataTable">
      <Tabs label="Trạng thái bảng" items={[
        { id: 'normal', label: 'Có dữ liệu', content: <DataTable label="Bản phát hành" rows={rows} columns={columns} rowKey={(row) => row.id} pageSize={2} /> },
        { id: 'loading', label: 'Đang tải', content: <DataTable label="Bản phát hành" rows={[]} columns={columns} rowKey={(row) => row.id} loading /> },
        { id: 'empty', label: 'Trống', content: <DataTable label="Bản phát hành" rows={[]} columns={columns} rowKey={(row) => row.id} /> },
        { id: 'error', label: 'Lỗi', content: <DataTable label="Bản phát hành" rows={[]} columns={columns} rowKey={(row) => row.id} error="Không thể tải bản phát hành." /> },
      ]} />
    </Sample>
    <Sample name="Field / ErrorDetails">
      <Field label="Số lượt ký" description="Số nguyên dương.">{(props) => <input {...props} className="read-select" type="number" />}</Field>
      <Field label="Mã dự án" error="Nhập mã dự án.">{(props) => <input {...props} className="read-select" />}</Field>
      <Field label="Chính sách">{(props) => <input {...props} className="read-select" disabled value="Đang khóa" />}</Field>
      <ErrorDetails code="VERSION_CONFLICT" correlationId="minh-hoa-01" />
    </Sample>
    <Sample name="PageState / CardServiceChip">
      <PageState state="loading" /><PageState state="refreshing"><ArtifactLabel {...artifact} /></PageState>
      <PageState state="empty" /><PageState state="offline"><ArtifactLabel {...artifact} /></PageState>
      <PageState state="expired" /><PageState state="forbidden" /><PageState state="maintenance" />
      <div className="flex flex-wrap gap-2">
        <CardServiceChip backend="online" bridge="online" reader="online" mock />
        <CardServiceChip backend="online" bridge="offline" reader="unknown" mock />
        <CardServiceChip backend="offline" bridge="unknown" reader="unknown" mock />
      </div>
    </Sample>
  </main>
}
