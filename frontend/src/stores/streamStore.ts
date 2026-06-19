import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

export interface Top3Item {
  label: string
  prob: number
  label_cn: string
}

export interface StreamState {
  type: 'state'
  session_id: string
  t_ms: number
  seq: number
  frame_id: number
  fps: number
  current_pred: string
  expected_show: string
  expected_idx: number
  total: number
  confidence: number
  hit_count: number
  confirm_frames: number
  top3: Top3Item[]
  yolo_conf: number
  lstm_conf: number
  steps: StepStatus[]
}

export interface StepStatus {
  index: number
  show: string
  fine_label: string
  done: boolean
  hit_count: number
  expected_conf: number
  done_time_sec: number | null
  snapshot_path: string | null
}

export interface FrameMsg {
  type: 'frame'
  session_id: string
  t_ms: number
  seq: number
  w: number
  h: number
  data_b64: string
}

export interface StepCompleteMsg {
  type: 'step_complete'
  session_id: string
  step_idx: number
  show: string
  fine_label: string
  label_cn: string
  confidence: number
  t_sec: number
  done_time_beijing: string
  snapshot_url: string | null
}

export interface StepStartedMsg {
  type: 'step_started'
  session_id: string
  step_idx: number
  show: string
  fine_label: string
  label_cn: string
}

export interface FinishedMsg {
  type: 'finished'
  session_id: string
  run_dir: string
  completed: number
  total: number
}

export const useStreamStore = defineStore('stream', () => {
  const latestFrame = ref<FrameMsg | null>(null)
  const latestState = ref<StreamState | null>(null)
  const latestStepComplete = ref<StepCompleteMsg | null>(null)
  const latestFinished = ref<FinishedMsg | null>(null)
  const lastError = ref<string | null>(null)

  // FPS rolling stats
  const frameTimestamps = ref<number[]>([])
  const fps = computed(() => {
    const arr = frameTimestamps.value
    if (arr.length < 2) return 0
    const span = (arr[arr.length - 1] - arr[0]) / 1000
    return span > 0 ? Math.round((arr.length - 1) / span * 10) / 10 : 0
  })

  function pushFrame(msg: FrameMsg) {
    latestFrame.value = msg
    const now = performance.now()
    const arr = frameTimestamps.value
    arr.push(now)
    if (arr.length > 30) arr.shift()
  }
  function pushState(msg: StreamState) {
    latestState.value = msg
  }
  function pushStepComplete(msg: StepCompleteMsg) {
    latestStepComplete.value = msg
  }
  function pushStepStarted(msg: StepStartedMsg) {
    // Could be used to reset hit counts visually
  }
  function pushFinished(msg: FinishedMsg) {
    latestFinished.value = msg
  }
  function pushError(code: string, message: string) {
    lastError.value = `[${code}] ${message}`
  }
  function reset() {
    latestFrame.value = null
    latestState.value = null
    latestStepComplete.value = null
    latestFinished.value = null
    lastError.value = null
    frameTimestamps.value = []
  }

  return {
    latestFrame,
    latestState,
    latestStepComplete,
    latestFinished,
    lastError,
    fps,
    pushFrame,
    pushState,
    pushStepComplete,
    pushStepStarted,
    pushFinished,
    pushError,
    reset
  }
})
