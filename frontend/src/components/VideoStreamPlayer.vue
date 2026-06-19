<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useStreamStore } from '@/stores/streamStore'

const streamStore = useStreamStore()
const canvasRef = ref<HTMLCanvasElement | null>(null)
const imgRef = ref<HTMLImageElement | null>(null)
const aspectRatio = ref(16 / 9)

const dataUrl = computed(() => {
  const f = streamStore.latestFrame
  if (!f || !f.data_b64) return ''
  return `data:image/jpeg;base64,${f.data_b64}`
})

function redrawOverlay() {
  // No-op for now: bounding-box drawing could happen here when the
  // backend includes box data in the frame message. We just keep the
  // canvas sized to match the image.
  const canvas = canvasRef.value
  const img = imgRef.value
  if (!canvas || !img) return
  canvas.width = img.naturalWidth || img.clientWidth
  canvas.height = img.naturalHeight || img.clientHeight
}

function onImgLoad() {
  if (imgRef.value) {
    const w = imgRef.value.naturalWidth
    const h = imgRef.value.naturalHeight
    if (w && h) aspectRatio.value = w / h
  }
  redrawOverlay()
}

watch(() => streamStore.latestFrame?.seq, () => {
  // schedule a redraw on next frame
  requestAnimationFrame(redrawOverlay)
})

onBeforeUnmount(() => {
  // nothing to clean up
})
</script>

<template>
  <div class="video-frame" :style="{ aspectRatio: aspectRatio }">
    <div class="video-frame__corners">
      <span v-for="i in 4" :key="i" :class="`corner corner-${i}`" />
    </div>
    <div class="video-frame__title">
      <span class="pill pill--cyan">LIVE STREAM</span>
      <span class="resolution mono">
        {{ streamStore.latestFrame?.w ?? 0 }} × {{ streamStore.latestFrame?.h ?? 0 }}
      </span>
    </div>
    <div v-if="!dataUrl" class="video-frame__placeholder">
      <div class="placeholder-inner">
        <div class="placeholder-icon">
          <svg viewBox="0 0 64 64" width="64" height="64" aria-hidden="true">
            <rect x="6" y="14" width="52" height="36" rx="4" fill="none" stroke="currentColor" stroke-width="1.5" opacity="0.4" />
            <path d="M26 24 L40 32 L26 40 Z" fill="currentColor" opacity="0.4" />
          </svg>
        </div>
        <div class="placeholder-text">等待视频流...</div>
        <div class="placeholder-sub">请先选择视频并点击 Start</div>
      </div>
    </div>
    <img
      v-show="dataUrl"
      ref="imgRef"
      :src="dataUrl"
      class="video-frame__img"
      alt="live video stream"
      @load="onImgLoad"
    />
    <canvas ref="canvasRef" class="video-frame__canvas" />
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.video-frame {
  position: relative;
  width: 100%;
  max-height: 100%;
  background: #030c1a;
  border: 1px solid rgba(0, 229, 255, 0.4);
  border-radius: $radius-lg;
  overflow: hidden;
  box-shadow: inset 0 0 0 1px rgba(0, 229, 255, 0.1), 0 0 24px rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: center;
  justify-content: center;
}

.video-frame__img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
  background: #000;
}

.video-frame__canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}

.video-frame__title {
  position: absolute;
  top: 12px;
  left: 12px;
  right: 12px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  z-index: 3;
  pointer-events: none;
}

.resolution {
  font-size: 11px;
  color: $text-secondary;
  background: rgba(10, 25, 41, 0.7);
  padding: 2px 8px;
  border-radius: 4px;
  border: 1px solid $border-soft;
  letter-spacing: 1px;
}

.video-frame__placeholder {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: $text-muted;
}

.placeholder-inner {
  text-align: center;
}

.placeholder-icon {
  color: $accent-cyan;
  opacity: 0.5;
  margin-bottom: 16px;
  animation: pulse-soft 2s ease-in-out infinite;
}

.placeholder-text {
  font-size: 18px;
  color: $text-secondary;
  font-weight: 600;
  letter-spacing: 1px;
}

.placeholder-sub {
  font-size: 12px;
  color: $text-muted;
  margin-top: 8px;
  letter-spacing: 0.5px;
}

@keyframes pulse-soft {
  0%, 100% { opacity: 0.4; }
  50%      { opacity: 0.8; }
}

/* Corner brackets */
.video-frame__corners {
  position: absolute;
  inset: 0;
  pointer-events: none;
  z-index: 2;
}

.corner {
  position: absolute;
  width: 18px;
  height: 18px;
  border-color: $accent-cyan;
  filter: drop-shadow(0 0 4px rgba(0, 229, 255, 0.6));
  &.corner-1 { top: 4px;    left: 4px;    border-top: 2px solid; border-left: 2px solid; }
  &.corner-2 { top: 4px;    right: 4px;   border-top: 2px solid; border-right: 2px solid; }
  &.corner-3 { bottom: 4px; left: 4px;    border-bottom: 2px solid; border-left: 2px solid; }
  &.corner-4 { bottom: 4px; right: 4px;   border-bottom: 2px solid; border-right: 2px solid; }
}
</style>
