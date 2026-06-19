import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { rest, type SessionInfo, type VideoInfo } from '@/api/rest'

export const useSessionStore = defineStore('session', () => {
  const videos = ref<VideoInfo[]>([])
  const session = ref<SessionInfo | null>(null)
  const uploading = ref(false)
  const uploadProgress = ref(0)
  const error = ref<string | null>(null)
  const loading = ref(false)

  const status = computed(() => session.value?.status ?? 'idle')
  const isRunning = computed(() => status.value === 'running')
  const isPaused = computed(() => status.value === 'paused')
  const isFinished = computed(() => status.value === 'finished')

  async function refreshVideos() {
    loading.value = true
    try {
      videos.value = await rest.listVideos()
    } catch (e) {
      error.value = (e as Error).message
    } finally {
      loading.value = false
    }
  }

  async function selectVideo(videoId: string, opts?: { mode?: 'sop' | 'packing'; recipeId?: string }) {
    const v = videos.value.find((x) => x.id === videoId)
    if (!v) throw new Error('video not found')
    loading.value = true
    try {
      session.value = await rest.createSession(v.id, v.path, opts)
      error.value = null
    } catch (e) {
      error.value = (e as Error).message
    } finally {
      loading.value = false
    }
  }

  async function uploadAndSelect(file: File) {
    uploading.value = true
    uploadProgress.value = 0
    try {
      const up = await rest.uploadVideo(file, (p) => (uploadProgress.value = p))
      await refreshVideos()
      await selectVideo(up.id)
    } finally {
      uploading.value = false
    }
  }

  async function start() {
    if (!session.value) return
    session.value = await rest.startSession(session.value.id)
  }
  async function pause() {
    if (!session.value) return
    session.value = await rest.pauseSession(session.value.id)
  }
  async function resume() {
    if (!session.value) return
    session.value = await rest.resumeSession(session.value.id)
  }
  async function stop() {
    if (!session.value) return
    session.value = await rest.stopSession(session.value.id)
  }
  function reset() {
    session.value = null
  }

  return {
    videos,
    session,
    uploading,
    uploadProgress,
    error,
    loading,
    status,
    isRunning,
    isPaused,
    isFinished,
    refreshVideos,
    selectVideo,
    uploadAndSelect,
    start,
    pause,
    resume,
    stop,
    reset
  }
})
