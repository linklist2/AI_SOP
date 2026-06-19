<script setup lang="ts">
import { computed } from 'vue'
import { useSessionStore } from '@/stores/sessionStore'
import { useStreamStore } from '@/stores/streamStore'

const sessionStore = useSessionStore()
const streamStore = useStreamStore()

// Read WS status from a custom event the DashboardView emits; if not present,
// just show an "—" placeholder.
import { onMounted, onBeforeUnmount, ref } from 'vue'
const wsStatus = ref<string>('—')
function onWs(e: Event) {
  const d = (e as CustomEvent).detail
  if (typeof d === 'string') wsStatus.value = d
}
onMounted(() => window.addEventListener('aisop:ws-status', onWs))
onBeforeUnmount(() => window.removeEventListener('aisop:ws-status', onWs))

const status = computed(() => sessionStore.status)
const fps = computed(() => streamStore.fps || streamStore.latestState?.fps || 0)
const elapsed = computed(() => {
  const t = streamStore.latestState?.t_ms ?? 0
  const sec = Math.floor(t / 1000)
  const pad = (n: number) => n.toString().padStart(2, '0')
  return `${pad(Math.floor(sec / 60))}:${pad(sec % 60)}`
})
const frameId = computed(() => streamStore.latestState?.frame_id ?? 0)
const progressPct = computed(() => {
  const s = streamStore.latestState
  if (!s || !s.total) return 0
  const done = s.steps.filter((x) => x.done).length
  return Math.round((done / s.total) * 100)
})
const targetFps = computed(() => streamStore.latestState?.fps ?? 15)

const STATUS_TEXT: Record<string, string> = {
  idle: '空闲',
  running: '识别中',
  paused: '已暂停',
  finished: '已完成',
  error: '出错'
}
function statusText(s: string) {
  return `${STATUS_TEXT[s] ?? s} / ${s.toUpperCase()}`
}
</script>

<template>
  <div class="status-bar surface">
    <div class="status-bar__left">
      <div class="status-bar__group">
        <span class="status-bar__label">会话 / SESSION</span>
        <span class="status-bar__value">{{ sessionStore.session?.video_name ?? '—' }}</span>
      </div>
      <div class="divider" />
      <div class="status-bar__group">
        <span class="status-bar__label">状态 / STATUS</span>
        <span :class="['status-pill', `status-pill--${status}`]">
          <span :class="['led', { 'led--active': status === 'running', 'led--done': status === 'finished' }]" />
          <span class="status-pill__text">{{ statusText(status) }}</span>
        </span>
      </div>
    </div>
    <div class="status-bar__center">
      <div class="metric">
        <span class="metric__label">帧率 / FPS</span>
        <span class="metric__value mono">{{ fps.toFixed(1) }} <span class="metric__sub">/ {{ targetFps }}</span></span>
      </div>
      <div class="metric">
        <span class="metric__label">帧号 / FRAME</span>
        <span class="metric__value mono">{{ frameId.toString().padStart(6, '0') }}</span>
      </div>
      <div class="metric">
        <span class="metric__label">已用时 / ELAPSED</span>
        <span class="metric__value mono">{{ elapsed }}</span>
      </div>
    </div>
    <div class="status-bar__right">
      <div class="progress">
        <div class="progress__label">
          <span>总体进度 / PROGRESS</span>
          <span class="mono">{{ progressPct }}%</span>
        </div>
        <div class="progress__track">
          <div class="progress__bar" :style="{ width: progressPct + '%' }">
            <div class="progress__shine" />
          </div>
        </div>
      </div>
      <div class="ws-tag" :class="`ws-tag--${wsStatus}`">
        <span class="ws-dot" />
        <span class="mono">WS {{ wsStatus }}</span>
      </div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.status-bar {
  display: flex;
  align-items: center;
  gap: $gap-5;
  padding: 12px 20px;
  margin: 12px 16px 0;
  flex-shrink: 0;
  position: relative;
  overflow: hidden;

  &::before {
    content: '';
    position: absolute;
    top: 0;
    left: 0;
    width: 3px;
    height: 100%;
    background: linear-gradient(180deg, $accent-cyan, $accent-blue);
  }
}

.status-bar__left,
.status-bar__center,
.status-bar__right {
  display: flex;
  align-items: center;
  gap: $gap-4;
}

.status-bar__center {
  flex: 1;
  justify-content: center;
}

.status-bar__group {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.status-bar__label {
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 1.5px;
  color: $text-muted;
}

.status-bar__value {
  font-size: 14px;
  color: $text-primary;
  font-weight: 600;
}

.divider {
  width: 1px;
  height: 24px;
  background: $border-soft;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid $border-soft;
  background: rgba(102, 178, 255, 0.06);

  &.status-pill--running {
    border-color: rgba(0, 229, 255, 0.5);
    background: rgba(0, 229, 255, 0.1);
  }
  &.status-pill--paused {
    border-color: rgba(255, 179, 0, 0.5);
    background: rgba(255, 179, 0, 0.1);
  }
  &.status-pill--finished {
    border-color: rgba(0, 200, 83, 0.5);
    background: rgba(0, 200, 83, 0.1);
  }
  &.status-pill--error {
    border-color: rgba(255, 82, 82, 0.5);
    background: rgba(255, 82, 82, 0.1);
  }
}

.status-pill__text {
  font-family: $font-mono;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 1px;
}

.metric {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 96px;
  padding: 0 $gap-3;
  border-left: 1px solid $border-soft;
  &:first-child { border-left: 0; }
}

.metric__label {
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 1.5px;
  color: $text-muted;
}

.metric__value {
  font-size: 16px;
  font-weight: 700;
  color: $text-primary;
}

.metric__sub {
  color: $text-muted;
  font-size: 12px;
}

.progress {
  min-width: 200px;

  &__label {
    display: flex;
    justify-content: space-between;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.5px;
    color: $text-muted;
    margin-bottom: 4px;
  }

  &__track {
    height: 6px;
    background: rgba(10, 25, 41, 0.6);
    border-radius: 3px;
    overflow: hidden;
    border: 1px solid $border-soft;
  }

  &__bar {
    height: 100%;
    background: linear-gradient(90deg, $accent-blue, $accent-cyan);
    box-shadow: 0 0 8px rgba(0, 229, 255, 0.5);
    position: relative;
    transition: width 0.4s ease;
  }

  &__shine {
    position: absolute;
    inset: 0;
    background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.3), transparent);
    background-size: 50% 100%;
    animation: progress-shine 2s linear infinite;
  }
}

.ws-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid $border-soft;
  background: rgba(10, 25, 41, 0.6);
  font-size: 11px;
  letter-spacing: 1px;
  color: $text-secondary;
  white-space: nowrap;
}
.ws-dot {
  width: 8px; height: 8px; border-radius: 50%;
  background: $text-muted;
  box-shadow: 0 0 6px currentColor;
}
.ws-tag--open   { color: $accent-cyan;  .ws-dot { background: $accent-cyan; } }
.ws-tag--connecting { color: $warn-amber; .ws-dot { background: $warn-amber; } }
.ws-tag--closed, .ws-tag--error { color: $error-red; .ws-dot { background: $error-red; } }
.ws-tag--closing { color: $warn-amber; .ws-dot { background: $warn-amber; } }

@keyframes progress-shine {
  0%   { background-position: -50% 0; }
  100% { background-position: 150% 0; }
}
</style>
