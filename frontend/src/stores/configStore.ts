import { defineStore } from 'pinia'
import { ref } from 'vue'
import { rest, type ConfigPayload } from '@/api/rest'

export const useConfigStore = defineStore('config', () => {
  const config = ref<ConfigPayload>({
    yolo_conf: 0.30,
    lstm_conf: 0.50,
    confirm_frames: 8,
    target_fps: 15,
    show_boxes: true,
    show_keypoints: true,
    save_snapshots: true,
    save_log: true
  })
  const loaded = ref(false)

  async function load() {
    if (loaded.value) return
    try {
      config.value = await rest.getConfig()
      loaded.value = true
    } catch {
      // backend may be offline — keep defaults
    }
  }

  async function save(patch: Partial<ConfigPayload>) {
    config.value = { ...config.value, ...patch }
    try {
      config.value = await rest.updateConfig(patch)
    } catch {
      // best-effort
    }
  }

  return { config, load, save, loaded }
})
