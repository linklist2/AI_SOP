<script setup lang="ts">
import { computed } from 'vue'
import { ElMessage } from 'element-plus'
import { useStreamStore } from '@/stores/streamStore'
import { useSessionStore } from '@/stores/sessionStore'
import { rest } from '@/api/rest'

const streamStore = useStreamStore()
const sessionStore = useSessionStore()

const currentStep = computed(() => {
  const s = streamStore.latestState
  if (!s) return null
  return s.steps[s.expected_idx] ?? null
})

const total = computed(() => streamStore.latestState?.total ?? 0)
const isDone = computed(() => {
  const s = streamStore.latestState
  return !!s && s.expected_idx >= s.total
})
const stepNo = computed(() => {
  const idx = streamStore.latestState?.expected_idx ?? 0
  return Math.min(idx + 1, total.value || idx + 1)
})
const expectedShow = computed(() =>
  isDone.value ? '全部完成 / ALL DONE' : (streamStore.latestState?.expected_show ?? '等待中')
)

// Show how long this stage has been active so users understand the pace.
const stageElapsed = computed(() => {
  const t = streamStore.latestState?.t_ms ?? 0
  return Math.floor(t / 1000)
})
const confidence = computed(() => streamStore.latestState?.confidence ?? 0)
const hitCount = computed(() => streamStore.latestState?.hit_count ?? 0)
const confirmFrames = computed(() => streamStore.latestState?.confirm_frames ?? 8)

// Circular progress (radius 36, stroke 8)
const radius = 36
const circumference = 2 * Math.PI * radius
const dashOffset = computed(() => circumference * (1 - confidence.value))

const hitRatio = computed(() => {
  if (!confirmFrames.value) return 0
  return Math.min(1, hitCount.value / confirmFrames.value)
})

// If the model's top-1 is *not* the expected step and never converges,
// let the user force-advance so the demo doesn't get stuck.
const top1 = computed(() => {
  const t3 = streamStore.latestState?.top3
  if (!t3 || t3.length === 0) return null
  return t3[0]
})
const top1IsExpected = computed(() => {
  if (!top1.value || !currentStep.value) return true
  return top1.value.label === currentStep.value.fine_label
})
async function skipCurrentStep() {
  if (!sessionStore.session) return
  try {
    await rest.skipStep(sessionStore.session.id)
    ElMessage.info(`已强制完成第 ${stepNo.value} 步`)
  } catch (e) {
    ElMessage.error((e as Error).message || '跳过失败')
  }
}
</script>

<template>
  <div class="current-step surface">
    <h3 class="section-title">当前步骤 / Current Step</h3>

    <div class="row">
      <div class="ring-wrap">
        <svg viewBox="0 0 88 88" width="88" height="88">
          <defs>
            <linearGradient id="ringGrad" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stop-color="#00e5ff" />
              <stop offset="1" stop-color="#1976d2" />
            </linearGradient>
          </defs>
          <circle
            cx="44" cy="44" :r="radius"
            fill="none"
            stroke="rgba(102,178,255,0.15)"
            stroke-width="6"
          />
          <circle
            cx="44" cy="44" :r="radius"
            fill="none"
            stroke="url(#ringGrad)"
            stroke-width="6"
            stroke-linecap="round"
            :stroke-dasharray="circumference"
            :stroke-dashoffset="dashOffset"
            transform="rotate(-90 44 44)"
            style="transition: stroke-dashoffset 0.3s ease"
          />
        </svg>
        <div class="ring-center mono">
          <div class="ring-pct">{{ (confidence * 100).toFixed(0) }}<span class="ring-unit">%</span></div>
        </div>
      </div>

      <div class="info">
        <div class="step-no mono">
          <span :class="['pill', isDone ? 'pill--green' : 'pill--cyan']">{{ isDone ? 'ALL' : 'STEP' }}</span>
          <span class="step-no__value">
            <span v-if="isDone" style="color: #00c853">已完成</span>
            <template v-else>{{ String(stepNo).padStart(2, '0') }} <span class="text-muted">/ {{ String(total).padStart(2, '0') }}</span></template>
          </span>
        </div>
        <div class="step-name">{{ expectedShow }}</div>
        <div v-if="!isDone" class="stage-elapsed mono">本步已观察 {{ stageElapsed }} 秒</div>
        <div class="step-meta">
          <div class="meta-cell">
            <div class="meta-cell__label">EXPECTED CONF</div>
            <div class="meta-cell__value mono text-cyan">{{ confidence.toFixed(3) }}</div>
          </div>
          <div class="meta-cell">
            <div class="meta-cell__label">HITS</div>
            <div class="meta-cell__value mono">
              {{ hitCount }} <span class="text-muted">/ {{ confirmFrames }}</span>
            </div>
          </div>
        </div>
        <div class="hit-bar">
          <div class="hit-bar__fill" :style="{ width: (hitRatio * 100) + '%' }" />
        </div>
        <div v-if="!isDone && (sessionStore.isRunning || sessionStore.isPaused)" class="skip-hint">
          <span class="skip-hint__label">{{ top1IsExpected ? '运行中' : '模型首选' }}:</span>
          <span class="skip-hint__value">{{ top1?.label_cn || top1?.label || expectedShow }} · {{ ((top1?.prob ?? 0) * 100).toFixed(0) }}%</span>
          <button class="skip-btn" @click="skipCurrentStep">强制完成本步 ⤳</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.current-step {
  padding: $gap-4 $gap-5;
}

.row {
  display: flex;
  gap: $gap-5;
  align-items: center;
}

.ring-wrap {
  position: relative;
  width: 88px;
  height: 88px;
  flex-shrink: 0;
}

.ring-center {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.ring-pct {
  font-size: 22px;
  font-weight: 700;
  color: $text-primary;
}

.ring-unit {
  font-size: 12px;
  color: $text-muted;
  margin-left: 2px;
}

.info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: $gap-2;
}

.step-no {
  display: flex;
  align-items: center;
  gap: $gap-2;
  font-size: 12px;
  color: $text-muted;
  letter-spacing: 1.5px;
  font-weight: 700;

  &__value {
    font-size: 18px;
    color: $text-primary;
    font-weight: 700;
    letter-spacing: 1px;
  }
}

.step-name {
  font-size: 18px;
  font-weight: 700;
  color: $accent-cyan;
  line-height: 1.3;
  text-shadow: 0 0 8px rgba(0, 229, 255, 0.3);
}

.stage-elapsed {
  font-size: 10px;
  color: $text-muted;
  letter-spacing: 1px;
  margin-top: -2px;
}

.step-meta {
  display: flex;
  gap: $gap-4;
  margin-top: 4px;
}

.meta-cell {
  &__label {
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 1.5px;
    color: $text-muted;
  }
  &__value {
    font-size: 16px;
    font-weight: 700;
    color: $text-primary;
    margin-top: 2px;
  }
}

.hit-bar {
  height: 4px;
  background: rgba(10, 25, 41, 0.6);
  border-radius: 2px;
  overflow: hidden;
  border: 1px solid $border-soft;
  margin-top: 4px;

  &__fill {
    height: 100%;
    background: linear-gradient(90deg, $accent-blue, $accent-cyan);
    box-shadow: 0 0 6px rgba(0, 229, 255, 0.6);
    transition: width 0.2s ease;
  }
}

.skip-hint {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 6px;
  padding: 6px 10px;
  border: 1px dashed rgba(255, 179, 0, 0.5);
  background: rgba(255, 179, 0, 0.08);
  border-radius: 4px;
  font-size: 11px;

  &__label {
    color: $warn-amber;
    font-weight: 700;
    letter-spacing: 1px;
  }
  &__value {
    color: $text-primary;
    flex: 1;
    font-family: $font-mono;
  }
}
.skip-btn {
  background: rgba(255, 179, 0, 0.15);
  border: 1px solid rgba(255, 179, 0, 0.6);
  color: #ffd54f;
  padding: 2px 8px;
  border-radius: 3px;
  font-size: 11px;
  cursor: pointer;
  font-weight: 700;
  letter-spacing: 0.5px;
  &:hover {
    background: rgba(255, 179, 0, 0.3);
  }
}
</style>
