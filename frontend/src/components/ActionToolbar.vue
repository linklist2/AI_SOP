<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useSessionStore } from '@/stores/sessionStore'
import { useStreamStore } from '@/stores/streamStore'
import { useLogStore } from '@/stores/logStore'
import { useRecipeStore } from '@/stores/recipeStore'
import { rest } from '@/api/rest'

const sessionStore = useSessionStore()
const streamStore = useStreamStore()
const logStore = useLogStore()
const recipeStore = useRecipeStore()
const uploading = ref(false)

onMounted(() => {
  recipeStore.refresh()
})

async function onUpload(e: Event) {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return
  uploading.value = true
  try {
    await sessionStore.uploadAndSelect(file)
    ElMessage.success('视频上传成功')
  } catch (err) {
    ElMessage.error((err as Error).message || '上传失败')
  } finally {
    uploading.value = false
    target.value = ''
  }
}

async function onSelect(e: Event) {
  const target = e.target as HTMLInputElement
  const id = target.value
  if (!id) return
  try {
    // If a recipe is selected, create a packing session bound to that recipe.
    // Otherwise fall back to the legacy sop-mode session.
    const recipeId = recipeStore.selectedId
    if (recipeId) {
      await sessionStore.selectVideo(id, { mode: 'packing', recipeId })
    } else {
      await sessionStore.selectVideo(id)
    }
  } catch {
    target.value = sessionStore.session?.video_id ?? ''
  }
}

async function onRecipeSelect(e: Event) {
  const target = e.target as HTMLInputElement
  recipeStore.select(target.value || null)
}

async function onStart() {
  if (!sessionStore.session) return
  // For packing mode, the session must already have been created with
  // a recipe_id (the create-session flow sets this). Here we just kick
  // off the inference.
  try {
    await sessionStore.start()
    logStore.clear()
    ElMessage.success('会话已启动')
  } catch (err) {
    ElMessage.error((err as Error).message || '启动失败')
  }
}

async function onPause() {
  try {
    await sessionStore.pause()
    ElMessage.info('已暂停')
  } catch (err) {
    ElMessage.error((err as Error).message || '操作失败')
  }
}

async function onResume() {
  try {
    await sessionStore.resume()
    ElMessage.success('已继续')
  } catch (err) {
    ElMessage.error((err as Error).message || '操作失败')
  }
}

async function onStop() {
  try {
    await sessionStore.stop()
    ElMessage.info('已停止')
  } catch (err) {
    ElMessage.error((err as Error).message || '操作失败')
  }
}

function onExportLog() {
  if (!sessionStore.session) {
    ElMessage.warning('当前没有可导出的会话')
    return
  }
  const url = rest.downloadLogUrl(sessionStore.session.id)
  window.open(url, '_blank')
}

function onClearStream() {
  streamStore.reset()
  ElMessage.info('已清空当前帧')
}
</script>

<template>
  <div class="toolbar surface">
    <div class="toolbar__group">
      <span class="toolbar__label">配方</span>
      <select
        class="select select--recipe"
        :value="recipeStore.selectedId ?? ''"
        @change="onRecipeSelect"
      >
        <option value="">— 不选 (SOP) —</option>
        <option v-for="r in recipeStore.recipes" :key="r.id" :value="r.id">
          {{ r.name }} ({{ r.id }} · {{ r.step_count }} 步)
        </option>
      </select>
    </div>

    <div class="toolbar__divider" />

    <div class="toolbar__group">
      <span class="toolbar__label">视频</span>
      <select
        :key="sessionStore.session?.id ?? 'none'"
        class="select"
        :value="sessionStore.session?.video_id ?? ''"
        @change="onSelect"
      >
        <option value="" disabled>— 请选择视频 —</option>
        <option v-for="v in sessionStore.videos" :key="v.id" :value="v.id">
          {{ v.name }} ({{ (v.size_bytes / 1024 / 1024).toFixed(1) }} MB)
        </option>
      </select>
      <label class="btn btn--ghost">
        <input type="file" accept="video/*" hidden @change="onUpload" />
        <span>{{ uploading ? '上传中...' : '⬆ 上传视频' }}</span>
      </label>
      <el-progress
        v-if="sessionStore.uploading"
        :percentage="Math.round(sessionStore.uploadProgress * 100)"
        :stroke-width="4"
        style="width: 120px"
      />
    </div>

    <div class="toolbar__divider" />

    <div class="toolbar__group">
      <span class="toolbar__label">控制</span>
      <button
        class="btn btn--primary"
        :disabled="!sessionStore.session || sessionStore.isRunning || sessionStore.isPaused"
        @click="onStart"
      >
        ▶ 开始识别
      </button>
      <button
        class="btn btn--warning"
        :disabled="!sessionStore.isRunning"
        @click="onPause"
      >
        ⏸ 暂停
      </button>
      <button
        class="btn btn--warning"
        :disabled="!sessionStore.isPaused"
        @click="onResume"
      >
        ⏵ 继续
      </button>
      <button
        class="btn btn--danger"
        :disabled="!sessionStore.isRunning && !sessionStore.isPaused"
        @click="onStop"
      >
        ⏹ 停止
      </button>
    </div>

    <div class="toolbar__divider" />

    <div class="toolbar__group">
      <span class="toolbar__label">导出</span>
      <button class="btn btn--ghost" :disabled="!sessionStore.session" @click="onExportLog">
        ⬇ 导出日志
      </button>
      <button class="btn btn--ghost" @click="onClearStream">⟲ 清空</button>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.toolbar {
  display: flex;
  align-items: center;
  gap: $gap-4;
  padding: 10px 18px;
  flex-wrap: wrap;
}

.toolbar__group {
  display: flex;
  align-items: center;
  gap: $gap-2;
}

.toolbar__label {
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 1.5px;
  color: $text-muted;
  margin-right: 4px;
}

.toolbar__divider {
  width: 1px;
  height: 24px;
  background: $border-soft;
  margin: 0 4px;
}

.select {
  background: rgba(10, 25, 41, 0.6);
  border: 1px solid rgba(102, 178, 255, 0.32);
  color: $text-primary;
  font-family: $font-sans;
  font-size: 12px;
  padding: 6px 10px;
  border-radius: $radius-sm;
  outline: none;
  min-width: 220px;
  max-width: 280px;
  cursor: pointer;

  &:hover, &:focus {
    border-color: rgba(0, 229, 255, 0.6);
    box-shadow: 0 0 8px rgba(0, 229, 255, 0.2);
  }

  option {
    background: #0a1929;
    color: $text-primary;
  }
}

.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 6px 14px;
  border-radius: $radius-sm;
  border: 1px solid transparent;
  background: transparent;
  color: $text-primary;
  font-family: $font-sans;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.5px;
  cursor: pointer;
  transition: all 0.2s ease;
  white-space: nowrap;

  &:disabled {
    opacity: 0.45;
    cursor: not-allowed;
  }

  &--primary {
    background: linear-gradient(135deg, #00e5ff 0%, #1976d2 100%);
    color: #0a1929;
    border-color: #00e5ff;
    box-shadow: 0 0 8px rgba(0, 229, 255, 0.4);
    &:hover:not(:disabled) {
      box-shadow: 0 0 16px rgba(0, 229, 255, 0.6);
      transform: translateY(-1px);
    }
  }

  &--ghost {
    background: rgba(102, 178, 255, 0.08);
    border-color: rgba(102, 178, 255, 0.32);
    color: $text-secondary;
    &:hover:not(:disabled) {
      background: rgba(102, 178, 255, 0.18);
      border-color: rgba(0, 229, 255, 0.6);
      color: $text-primary;
    }
  }

  &--warning {
    background: rgba(255, 179, 0, 0.12);
    border-color: rgba(255, 179, 0, 0.45);
    color: #ffd54f;
    &:hover:not(:disabled) {
      background: rgba(255, 179, 0, 0.22);
    }
  }

  &--danger {
    background: rgba(255, 82, 82, 0.12);
    border-color: rgba(255, 82, 82, 0.45);
    color: #ff8a80;
    &:hover:not(:disabled) {
      background: rgba(255, 82, 82, 0.22);
    }
  }
}
</style>
