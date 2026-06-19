<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useConfigStore } from '@/stores/configStore'
import { rest } from '@/api/rest'

const configStore = useConfigStore()

const yoloConf = ref(0.30)
const lstmConf = ref(0.50)
const confirmFrames = ref(8)
const targetFps = ref(15)
const showBoxes = ref(true)
const showKeypoints = ref(true)
const saveSnapshots = ref(true)
const saveLog = ref(true)
const saving = ref(false)
const health = ref<{ ok: boolean; device: string | null; model_dir: string } | null>(null)

async function refreshHealth() {
  try {
    health.value = await rest.health()
  } catch {
    health.value = null
  }
}

onMounted(async () => {
  await configStore.load()
  applyLocal()
  refreshHealth()
  setInterval(refreshHealth, 5000)
})

function applyLocal() {
  const c = configStore.config
  yoloConf.value = c.yolo_conf
  lstmConf.value = c.lstm_conf
  confirmFrames.value = c.confirm_frames
  targetFps.value = c.target_fps
  showBoxes.value = c.show_boxes
  showKeypoints.value = c.show_keypoints
  saveSnapshots.value = c.save_snapshots
  saveLog.value = c.save_log
}

async function save() {
  saving.value = true
  try {
    await configStore.save({
      yolo_conf: yoloConf.value,
      lstm_conf: lstmConf.value,
      confirm_frames: confirmFrames.value,
      target_fps: targetFps.value,
      show_boxes: showBoxes.value,
      show_keypoints: showKeypoints.value,
      save_snapshots: saveSnapshots.value,
      save_log: saveLog.value
    })
    ElMessage.success('设置已保存')
  } catch (e) {
    ElMessage.error((e as Error).message || '保存失败')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="settings">
    <div class="settings__grid">
      <div class="card surface">
        <h3 class="section-title">系统状态</h3>
        <div class="kv">
          <div class="kv__row">
            <span class="kv__k">后端连接</span>
            <span :class="['pill', health ? 'pill--green' : 'pill--red']">
              {{ health ? '在线 / ONLINE' : '离线 / OFFLINE' }}
            </span>
          </div>
          <div class="kv__row">
            <span class="kv__k">推理设备</span>
            <span class="kv__v mono">{{ health?.device ?? '—' }}</span>
          </div>
          <div class="kv__row">
            <span class="kv__k">模型目录</span>
            <span class="kv__v mono text-muted">{{ health?.model_dir ?? '—' }}</span>
          </div>
        </div>
      </div>

      <div class="card surface">
        <h3 class="section-title">推理阈值</h3>
        <div class="form">
          <div class="form__row">
            <label>YOLO 置信度</label>
            <el-slider v-model="yoloConf" :min="0.05" :max="0.95" :step="0.05" show-input :show-input-controls="false" />
            <span class="form__hint">越低 → 检测更激进，误检多</span>
          </div>
          <div class="form__row">
            <label>LSTM 置信度</label>
            <el-slider v-model="lstmConf" :min="0.10" :max="0.95" :step="0.05" show-input :show-input-controls="false" />
            <span class="form__hint">越高 → 需要更确定才计数 hit</span>
          </div>
          <div class="form__row">
            <label>确认帧数</label>
            <el-input-number v-model="confirmFrames" :min="1" :max="60" />
            <span class="form__hint">连续 N 帧 ≥ LSTM 阈值才触发步骤完成</span>
          </div>
          <div class="form__row">
            <label>目标帧率</label>
            <el-input-number v-model="targetFps" :min="5" :max="30" />
            <span class="form__hint">前端接收的视频帧率 (FPS)</span>
          </div>
        </div>
      </div>

      <div class="card surface">
        <h3 class="section-title">显示 / 存储</h3>
        <div class="toggles">
          <el-switch v-model="showBoxes" active-text="显示 YOLO 检测框" />
          <el-switch v-model="showKeypoints" active-text="显示 MediaPipe 关键点" />
          <el-switch v-model="saveSnapshots" active-text="步骤完成时保存证据截图" />
          <el-switch v-model="saveLog" active-text="导出完整日志" />
        </div>
      </div>
    </div>

    <div class="action-bar">
      <el-button type="primary" :loading="saving" @click="save">保存设置</el-button>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.settings {
  display: flex;
  flex-direction: column;
  gap: $gap-4;
  padding: 16px;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}

.settings__grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  grid-template-rows: auto auto;
  gap: $gap-3;
}

.settings__grid > .card:first-child {
  grid-row: span 2;
}

.card {
  padding: $gap-4 $gap-5;
}

.kv {
  display: flex;
  flex-direction: column;
  gap: $gap-3;

  &__row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 6px 0;
    border-bottom: 1px dashed $border-soft;
    &:last-child { border-bottom: 0; }
  }
  &__k {
    font-size: 11px;
    color: $text-muted;
    letter-spacing: 1px;
    text-transform: uppercase;
    font-weight: 700;
  }
  &__v {
    font-size: 13px;
    color: $text-primary;
  }
}

.form {
  display: flex;
  flex-direction: column;
  gap: $gap-4;

  &__row {
    display: grid;
    grid-template-columns: 100px 1fr;
    align-items: center;
    column-gap: $gap-3;
    row-gap: 2px;

    label {
      font-size: 12px;
      color: $text-secondary;
      font-weight: 600;
    }
  }

  &__hint {
    grid-column: 2;
    font-size: 11px;
    color: $text-muted;
    margin-top: 2px;
  }
}

.toggles {
  display: flex;
  flex-direction: column;
  gap: $gap-3;
  padding: $gap-2 0;
}

.action-bar {
  display: flex;
  justify-content: flex-end;
  padding: 0 8px;
}

@media (max-width: 1100px) {
  .settings__grid { grid-template-columns: 1fr; }
  .settings__grid > .card:first-child { grid-row: auto; }
}
</style>
