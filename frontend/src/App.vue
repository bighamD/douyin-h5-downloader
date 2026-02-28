<template>
  <main class="min-h-screen px-4 pb-12 pt-6">
    <section class="mx-auto max-w-md space-y-4">
      <header class="card p-5 shadow-glow">
        <p class="text-xs uppercase tracking-[0.22em] text-nyc-accent">Douyin Helper</p>
        <h1 class="mt-2 text-2xl font-semibold">分享链接一键下载</h1>
        <p class="mt-2 text-sm text-nyc-soft">输入抖音分享文本，解析后下载。下载完成后服务器会自动删除本地缓存。</p>
      </header>

      <section class="card p-4">
        <label for="share" class="mb-2 block text-sm text-nyc-soft">分享文本</label>
        <textarea
          id="share"
          v-model="shareText"
          rows="5"
          placeholder="粘贴抖音分享文本（包含 https://v.douyin.com/...）"
          class="w-full rounded-xl border border-nyc-border bg-black/20 p-3 text-sm outline-none focus:border-nyc-accent"
        />

        <button
          :disabled="loading || !shareText.trim()"
          class="mt-3 w-full rounded-xl bg-nyc-accent px-4 py-3 text-sm font-semibold text-black disabled:cursor-not-allowed disabled:opacity-50"
          @click="startDownload"
        >
          {{ loading ? '处理中...' : '开始下载' }}
        </button>
      </section>

      <section class="card p-4">
        <p class="text-sm text-nyc-soft">API 地址（Cloudflare Tunnel）</p>
        <div class="mt-2 flex gap-2">
          <input
            v-model="apiBaseInput"
            type="url"
            placeholder="https://api.example.com"
            class="w-full rounded-xl border border-nyc-border bg-black/20 px-3 py-2 text-sm outline-none focus:border-nyc-accent"
          />
          <button
            class="rounded-xl bg-white px-3 py-2 text-sm font-semibold text-black"
            @click="saveApiBase"
          >
            保存
          </button>
        </div>
      </section>

      <section v-if="task" class="card p-4">
        <p class="text-sm text-nyc-soft">任务ID: {{ task.task_id }}</p>
        <p class="mt-2 text-base">状态: <span class="font-semibold">{{ statusLabel(task.status) }}</span></p>
        <p v-if="task.message" class="mt-2 text-sm text-nyc-soft">{{ task.message }}</p>

        <div v-if="task.status === 'ready' && task.download_url" class="mt-4">
          <button
            :disabled="downloadState.inProgress"
            class="block w-full rounded-xl bg-white px-4 py-3 text-center text-sm font-semibold text-black"
            @click="startBrowserDownload"
          >
            {{ downloadState.inProgress ? '下载中...' : `点击下载 ${task.file_name || '视频'}` }}
          </button>

          <div v-if="downloadState.inProgress || downloadState.percent !== null" class="mt-3">
            <div class="h-2 w-full overflow-hidden rounded-full bg-white/15">
              <div
                class="h-full rounded-full bg-nyc-accent transition-all"
                :style="{ width: `${downloadState.percent ?? 0}%` }"
              />
            </div>
            <p class="mt-2 text-xs text-nyc-soft">
              <span v-if="downloadState.percent !== null">进度 {{ downloadState.percent }}%</span>
              <span v-else>进度计算中</span>
              · {{ formatBytes(downloadState.loaded) }}
              <span v-if="downloadState.total"> / {{ formatBytes(downloadState.total) }}</span>
            </p>
          </div>
        </div>

        <p v-if="task.status === 'deleted'" class="mt-3 text-sm text-emerald-400">
          已下载并自动删除服务器文件。
        </p>
        <p v-if="task.status === 'failed'" class="mt-3 text-sm text-red-400">任务失败，请重试。</p>
      </section>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import {
  createTask,
  downloadWithProgress,
  getApiBaseUrl,
  getTask,
  setApiBaseUrl,
  type TaskResponse,
  type TaskStatus,
} from './api'

const shareText = ref('')
const loading = ref(false)
const task = ref<TaskResponse | null>(null)
const apiBaseInput = ref(getApiBaseUrl())
const downloadState = ref({
  inProgress: false,
  loaded: 0,
  total: null as number | null,
  percent: null as number | null,
})
let pollTimer: number | null = null

const statusLabelMap: Record<TaskStatus, string> = {
  queued: '排队中',
  running: '解析下载中',
  ready: '可下载',
  downloading: '下载中',
  deleted: '已删除缓存',
  failed: '失败',
}

const statusLabel = (status: TaskStatus): string => statusLabelMap[status] || status

const stopPolling = (): void => {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
}

const startPolling = (taskId: string): void => {
  stopPolling()
  pollTimer = window.setInterval(async () => {
    try {
      const data = await getTask(taskId)
      task.value = data
      if (['ready', 'deleted', 'failed'].includes(data.status)) {
        loading.value = false
      }
      if (['deleted', 'failed'].includes(data.status)) {
        stopPolling()
      }
    } catch {
      loading.value = false
      stopPolling()
    }
  }, 1500)
}

const startDownload = async (): Promise<void> => {
  if (!shareText.value.trim() || loading.value) {
    return
  }
  loading.value = true
  task.value = null
  stopPolling()

  try {
    const created = await createTask(shareText.value.trim())
    const first = await getTask(created.task_id)
    task.value = first
    startPolling(created.task_id)
  } catch {
    loading.value = false
    task.value = {
      task_id: '-',
      status: 'failed',
      message: '请求失败，请检查 API 地址和网络',
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    }
  }
}

const saveApiBase = (): void => {
  if (!apiBaseInput.value.trim()) {
    return
  }
  setApiBaseUrl(apiBaseInput.value)
}

const markDownloading = async (): Promise<void> => {
  if (!task.value) {
    return
  }
  task.value = { ...task.value, status: 'downloading' }
}

const formatBytes = (bytes: number): string => {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`
}

const startBrowserDownload = async (): Promise<void> => {
  if (!task.value || !task.value.download_url || downloadState.value.inProgress) {
    return
  }
  await markDownloading()
  downloadState.value = { inProgress: true, loaded: 0, total: null, percent: 0 }
  try {
    await downloadWithProgress(
      task.value.download_url,
      `${task.value.file_name || task.value.video_id || 'douyin_video'}.mp4`,
      (p) => {
        downloadState.value = {
          inProgress: true,
          loaded: p.loaded,
          total: p.total,
          percent: p.percent,
        }
      },
    )
  } finally {
    downloadState.value.inProgress = false
  }
}

onBeforeUnmount(() => {
  stopPolling()
})
</script>
