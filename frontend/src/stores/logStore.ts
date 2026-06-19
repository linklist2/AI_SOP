import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

export interface LogEvent {
  t_ms: number
  event: string
  step_idx?: number
  show?: string
  fine_label?: string
  label_cn?: string
  confidence?: number
  done_time_beijing?: string
  snapshot_url?: string | null
}

const MAX_ROWS = 5000

export const useLogStore = defineStore('log', () => {
  const events = ref<LogEvent[]>([])

  function record(e: LogEvent) {
    events.value.unshift(e)
    if (events.value.length > MAX_ROWS) events.value.length = MAX_ROWS
  }
  function clear() {
    events.value = []
  }

  const count = computed(() => events.value.length)

  return { events, count, record, clear }
})
