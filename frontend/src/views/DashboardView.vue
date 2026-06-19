<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import SessionStatusBar from '@/components/SessionStatusBar.vue'
import VideoStreamPlayer from '@/components/VideoStreamPlayer.vue'
import CurrentStepPanel from '@/components/CurrentStepPanel.vue'
import Top3Panel from '@/components/Top3Panel.vue'
import ActionToolbar from '@/components/ActionToolbar.vue'
import SopStepCards from '@/components/SopStepCards.vue'
import ExecutionLogPanel from '@/components/ExecutionLogPanel.vue'
import { useSessionStore } from '@/stores/sessionStore'
import { useStreamStore } from '@/stores/streamStore'
import { useLogStore } from '@/stores/logStore'
import { useConfigStore } from '@/stores/configStore'
import { WsClient, type WsStatus } from '@/api/ws'
import { rest } from '@/api/rest'

const sessionStore = useSessionStore()
const streamStore = useStreamStore()
const logStore = useLogStore()
const configStore = useConfigStore()

const ws = ref<WsClient | null>(null)
const wsStatus = ref<WsStatus>('idle')

const wsUrl = ref<string>('')

function buildWsUrl(sessionId: string) {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const host = window.location.host // vite dev proxy passes through /ws
  return `${proto}//${host}/ws/session/${sessionId}`
}

function teardownWs() {
  if (ws.value) {
    ws.value.close()
    ws.value = null
  }
  wsStatus.value = 'idle'
}

function setupWs(sessionId: string) {
  teardownWs()
  wsUrl.value = buildWsUrl(sessionId)
  const c = new WsClient(wsUrl.value)
  c.on('frame', (m) => streamStore.pushFrame(m as never))
  c.on('state', (m) => streamStore.pushState(m as never))
  c.on('step_complete', (m) => {
    const sc = m as { step_idx: number; show: string; fine_label: string; label_cn: string; confidence: number; t_sec: number; done_time_beijing: string; snapshot_url: string | null }
    streamStore.pushStepComplete(sc as never)
    logStore.record({
      t_ms: Date.now(),
      event: 'step_completed',
      step_idx: sc.step_idx,
      show: sc.show,
      fine_label: sc.fine_label,
      label_cn: sc.label_cn,
      confidence: sc.confidence,
      done_time_beijing: sc.done_time_beijing,
      snapshot_url: sc.snapshot_url
    })
  })
  c.on('step_started', (m) => {
    const ss = m as { step_idx: number; show: string; fine_label: string; label_cn: string }
    logStore.record({
      t_ms: Date.now(),
      event: 'step_started',
      step_idx: ss.step_idx,
      show: ss.show,
      fine_label: ss.fine_label,
      label_cn: ss.label_cn
    })
  })
  c.on('finished', (m) => {
    streamStore.pushFinished(m as never)
    logStore.record({ t_ms: Date.now(), event: 'session_finished' })
  })
  c.on('error', (m) => {
    const e = m as { code: string; message: string }
    streamStore.pushError(e.code, e.message)
    ElMessage.error(`${e.code}: ${e.message}`)
  })
  c.onStatus((s) => {
    wsStatus.value = s
    window.dispatchEvent(new CustomEvent('aisop:ws-status', { detail: s }))
  })
  c.connect()
  ws.value = c
}

onMounted(async () => {
  await Promise.all([sessionStore.refreshVideos(), configStore.load()])
})

onBeforeUnmount(() => teardownWs())

// (Re)connect WS whenever the session id changes
watch(
  () => sessionStore.session?.id,
  (id) => {
    if (id) setupWs(id)
    else teardownWs()
  }
)

// Send pause/resume/stop over WS
watch(
  () => sessionStore.status,
  (s, prev) => {
    if (!ws.value) return
    if (prev === 'running' && s === 'paused') ws.value.send({ type: 'pause' })
    if (prev === 'paused' && s === 'running') ws.value.send({ type: 'resume' })
    if ((s === 'finished' || s === 'error') && prev === 'running') {
      ws.value.send({ type: 'stop' })
    }
  }
)

// Poll the backend for session status. The pipeline transitions to
// `finished` once the source video is exhausted; without polling, the
// frontend `session.status` would stay `running` forever (it only gets
// refreshed by user-initiated REST calls like pause/resume/stop).
//
// Race condition note: when the user navigates away while the fetch is
// in-flight, the component may be unmounted before the response lands.
// Writing to sessionStore from an unmounted component can trigger a
// `parentNode of null` error in Vue's unmount path. We guard against
// that with an `isMounted` flag.
let pollTimer: number | undefined
let isMounted = false
function startStatusPoll() {
  stopStatusPoll()
  pollTimer = window.setInterval(async () => {
    if (!isMounted) return
    const s = sessionStore.session
    if (!s) return
    if (s.status === 'finished' || s.status === 'error') {
      stopStatusPoll()
      return
    }
    try {
      const fresh = await rest.getSession(s.id)
      if (!isMounted) return
      if (sessionStore.session?.id === fresh.id) {
        sessionStore.session = fresh
      }
    } catch (e) {
      // network blip — keep polling
    }
  }, 1500)
}
function stopStatusPoll() {
  if (pollTimer !== undefined) {
    window.clearInterval(pollTimer)
    pollTimer = undefined
  }
}
onMounted(() => {
  isMounted = true
})
watch(
  () => sessionStore.session?.id,
  (id) => {
    if (id) startStatusPoll()
    else stopStatusPoll()
  },
  { immediate: true }
)
onBeforeUnmount(() => {
  isMounted = false
  stopStatusPoll()
})
</script>

<template>
  <div class="dashboard">
    <SessionStatusBar />
    <ActionToolbar />

    <div class="dashboard__main">
      <div class="dashboard__left">
        <div class="video-wrap">
          <VideoStreamPlayer />
        </div>
        <ExecutionLogPanel />
      </div>

      <div class="dashboard__right">
        <CurrentStepPanel />
        <Top3Panel />
        <SopStepCards />
      </div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.dashboard {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  padding: 0 16px 16px;
  gap: $gap-3;
}

.dashboard__main {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(360px, 1fr);
  gap: $gap-3;
}

.dashboard__left {
  display: flex;
  flex-direction: column;
  gap: $gap-3;
  min-height: 0;
}

.dashboard__right {
  display: flex;
  flex-direction: column;
  gap: $gap-3;
  min-height: 0;
  overflow-y: auto;
  padding-right: 4px;
}

.video-wrap {
  background: $bg-deep;
  border: 1px solid $border-soft;
  border-radius: $radius-lg;
  padding: $gap-2;
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  max-height: 56%;
  min-height: 320px;
}

@media (max-width: 1280px) {
  .dashboard__main {
    grid-template-columns: 1fr;
  }
}
</style>
