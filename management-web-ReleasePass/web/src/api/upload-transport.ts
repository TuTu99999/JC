// The API client supplies authentication, maintenance checks, and error parsing.
export function uploadTransport(onProgress: (percent: number) => void) {
  return (url: string, init: RequestInit): Promise<Response> => new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open(init.method ?? 'POST', url)
    xhr.responseType = 'arraybuffer'
    new Headers(init.headers).forEach((value, name) => xhr.setRequestHeader(name, value))
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) onProgress(Math.min(100, Math.round(event.loaded / event.total * 100)))
    }
    xhr.onload = () => {
      const headers = new Headers()
      for (const line of xhr.getAllResponseHeaders().trim().split(/[\r\n]+/)) {
        const colon = line.indexOf(':')
        if (colon > 0) headers.append(line.slice(0, colon), line.slice(colon + 1).trim())
      }
      if (xhr.status === 0) { reject(new Error('Upload failed')); return }
      try {
        const noBody = [204, 205, 304].includes(xhr.status)
        resolve(new Response(noBody ? null : xhr.response as ArrayBuffer, { status: xhr.status, headers }))
      } catch (error) {
        reject(error)
      }
    }
    xhr.onerror = xhr.onabort = xhr.ontimeout = () => reject(new Error('Upload failed'))
    xhr.send(init.body as Blob)
  })
}
