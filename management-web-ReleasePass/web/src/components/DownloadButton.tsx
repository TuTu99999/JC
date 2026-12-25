import { Download } from 'lucide-react'
import { useState } from 'react'
import { ErrorBanner } from './ErrorBanner'

export function DownloadButton({ fetchFile, filename, label }: {
  fetchFile: () => Promise<Response>
  filename: string
  label: string
}) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(null)

  async function download() {
    setPending(true)
    setError(null)
    try {
      const response = await fetchFile()
      const blob = await response.blob()
      if (!blob.size) throw new Error('Tệp tải xuống rỗng. Vui lòng thử lại.')
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.append(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (failure) {
      setError(failure)
    } finally {
      setPending(false)
    }
  }

  return <div className="space-y-2">
    <button type="button" disabled={pending} className="read-button whitespace-nowrap" onClick={() => void download()}>
      <Download aria-hidden="true" size={16} /> {pending ? 'Đang tải…' : label}
    </button>
    {error ? <ErrorBanner error={error} /> : null}
  </div>
}
