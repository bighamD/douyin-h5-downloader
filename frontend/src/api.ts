export type TaskStatus = 'queued' | 'running' | 'ready' | 'downloading' | 'deleted' | 'failed'

export interface TaskResponse {
  task_id: string
  status: TaskStatus
  message?: string
  created_at: string
  updated_at: string
  file_name?: string
  video_id?: string
  download_url?: string
}

const API_BASE = import.meta.env.VITE_API_BASE_URL
const API_BASE_KEY = 'douyin_api_base_url'

export function getApiBaseUrl(): string {
  if (typeof window === 'undefined') {
    return API_BASE
  }
  const saved = window.localStorage.getItem(API_BASE_KEY)?.trim()
  return saved || API_BASE
}

export function setApiBaseUrl(url: string): void {
  if (typeof window === 'undefined') {
    return
  }
  window.localStorage.setItem(API_BASE_KEY, url.trim())
}

export interface DownloadProgress {
  loaded: number
  total: number | null
  percent: number | null
}

export async function createTask(shareText: string): Promise<{ task_id: string }> {
  const res = await fetch(`${getApiBaseUrl()}/api/tasks`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ share_text: shareText }),
  })
  if (!res.ok) {
    throw new Error(`Create task failed: ${res.status}`)
  }
  return await res.json()
}

export async function getTask(taskId: string): Promise<TaskResponse> {
  const res = await fetch(`${getApiBaseUrl()}/api/tasks/${taskId}`)
  if (!res.ok) {
    throw new Error(`Query task failed: ${res.status}`)
  }
  return await res.json()
}

export function resolveDownloadUrl(relativeUrl: string): string {
  return `${getApiBaseUrl()}${relativeUrl}`
}

export async function downloadWithProgress(
  relativeUrl: string,
  fileName: string,
  onProgress: (p: DownloadProgress) => void,
): Promise<void> {
  const url = resolveDownloadUrl(relativeUrl)
  const res = await fetch(url)
  if (!res.ok) {
    throw new Error(`Download failed: ${res.status}`)
  }

  const totalHeader = res.headers.get('content-length')
  const total = totalHeader ? Number(totalHeader) : null

  if (!res.body) {
    const blob = await res.blob()
    const href = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = href
    a.download = fileName
    a.click()
    URL.revokeObjectURL(href)
    onProgress({ loaded: blob.size, total, percent: total ? 100 : null })
    return
  }

  const reader = res.body.getReader()
  const chunks: BlobPart[] = []
  let loaded = 0

  while (true) {
    const { done, value } = await reader.read()
    if (done) {
      break
    }
    if (value) {
      chunks.push(new Uint8Array(value))
      loaded += value.byteLength
      onProgress({
        loaded,
        total,
        percent: total ? Math.min(100, Math.round((loaded / total) * 100)) : null,
      })
    }
  }

  const blob = new Blob(chunks, { type: 'video/mp4' })
  const href = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = href
  a.download = fileName
  a.click()
  URL.revokeObjectURL(href)
  onProgress({ loaded, total, percent: 100 })
}
