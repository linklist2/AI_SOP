<script setup lang="ts">
import { computed } from 'vue'
import type { StepStatus } from '@/stores/streamStore'
import { rest } from '@/api/rest'
import { useSessionStore } from '@/stores/sessionStore'
import { useStreamStore } from '@/stores/streamStore'

const props = defineProps<{
  step: StepStatus | null
  index: number
  total: number
}>()

const sessionStore = useSessionStore()
const streamStore = useStreamStore()

const isDone = computed(() => !!props.step?.done)

const isActive = computed(() => {
  if (!props.step) return false
  if (isDone.value) return false
  // active when the state's expected_idx matches this step's index
  return streamStore.latestState?.expected_idx === props.step.index
})

const showText = computed(() => props.step?.show ?? `第 ${props.index + 1} 步`)
const doneTime = computed(() => {
  if (!props.step?.done_time_sec && props.step?.done_time_sec !== 0) return '—'
  const sec = props.step.done_time_sec
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`
})

const confidence = computed(() => {
  const c = props.step?.expected_conf
  return typeof c === 'number' ? (c * 100).toFixed(0) : '—'
})

const snapshotUrl = computed(() => {
  // The backend exposes snapshots via /api/sessions/{id}/snapshots/{stepIdx}
  // and glob-matches the saved file by index. The actual on-disk path
  // (snapshot_path) is not used by the client — only the index.
  if (!props.step?.done || !sessionStore.session) return ''
  return rest.snapshotUrl(sessionStore.session.id, props.step.index)
})
</script>

<template>
  <div :class="['step-card', { 'is-done': isDone, 'is-active': isActive && !isDone }]">
    <div class="step-card__head">
      <span :class="['led', { 'led--done': isDone, 'led--active': isActive && !isDone }]" />
      <span class="step-card__no mono">
        S{{ String(index + 1).padStart(2, '0') }}
        <span class="text-muted">/ {{ String(total).padStart(2, '0') }}</span>
      </span>
    </div>

    <div class="step-card__name">
      <span v-if="!step" class="text-muted">—</span>
      <span v-else>{{ showText.replace(/^第\d+步：/, '') }}</span>
    </div>

    <div class="step-card__thumb">
      <img
        v-if="isDone && snapshotUrl"
        :src="snapshotUrl"
        :alt="`step ${index + 1} snapshot`"
        class="thumb-img"
      />
      <div v-else class="thumb-placeholder">
        <div class="thumb-icon">⟳</div>
        <div class="thumb-text">{{ isDone ? '无截图' : isActive ? '识别中' : '等待中' }}</div>
      </div>
    </div>

    <div class="step-card__meta">
      <div v-if="isDone" class="meta-line">
        <span class="meta-line__label">完成于</span>
        <span class="meta-line__value mono">{{ doneTime }}</span>
      </div>
      <div v-else-if="isActive" class="meta-line">
        <span class="meta-line__label">置信度</span>
        <span class="meta-line__value mono text-cyan">{{ confidence }}%</span>
      </div>
      <div v-else class="meta-line">
        <span class="meta-line__label text-muted">—</span>
      </div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.step-card {
  flex: 1 1 0;
  min-width: 0;
  background: $bg-panel;
  border: 1px solid $border-soft;
  border-radius: $radius-lg;
  padding: $gap-3 $gap-4;
  display: flex;
  flex-direction: column;
  gap: $gap-2;
  position: relative;
  overflow: hidden;
  transition: all 0.25s ease;

  &::before {
    content: '';
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 2px;
    background: transparent;
  }

  &.is-active {
    border-color: $accent-cyan;
    box-shadow: 0 0 18px rgba(0, 229, 255, 0.4);
    background: linear-gradient(180deg, rgba(0, 229, 255, 0.08) 0%, $bg-panel 60%);
    &::before { background: linear-gradient(90deg, $accent-cyan, $accent-blue); }
  }
  &.is-done {
    border-color: rgba(0, 200, 83, 0.5);
    background: linear-gradient(180deg, rgba(0, 200, 83, 0.06) 0%, $bg-panel 60%);
    &::before { background: linear-gradient(90deg, $success-green, $accent-blue); }
  }
}

.step-card__head {
  display: flex;
  align-items: center;
  gap: $gap-2;
}

.step-card__no {
  font-size: 11px;
  font-weight: 700;
  color: $accent-light;
  letter-spacing: 1.5px;
}

.step-card__name {
  font-size: 13px;
  font-weight: 600;
  color: $text-primary;
  line-height: 1.3;
  min-height: 36px;
  display: flex;
  align-items: center;
}

.step-card__thumb {
  width: 100%;
  aspect-ratio: 16 / 9;
  background: rgba(10, 25, 41, 0.6);
  border: 1px solid $border-soft;
  border-radius: $radius-sm;
  overflow: hidden;
  position: relative;
}

.thumb-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.thumb-placeholder {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  color: $text-muted;
}

.thumb-icon {
  font-size: 24px;
  color: $text-dim;
  animation: spin 4s linear infinite;
}

.thumb-text {
  font-size: 9px;
  letter-spacing: 1.5px;
  color: $text-muted;
}

.step-card__meta {
  font-size: 11px;
  letter-spacing: 0.5px;
}

.meta-line {
  display: flex;
  align-items: baseline;
  gap: 4px;

  &__label {
    font-size: 9px;
    color: $text-muted;
    font-weight: 700;
    letter-spacing: 1.5px;
  }
  &__value {
    font-size: 13px;
    color: $text-primary;
    font-weight: 700;
  }
}

@keyframes spin {
  to { transform: rotate(360deg); }
}
</style>
