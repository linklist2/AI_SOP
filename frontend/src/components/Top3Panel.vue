<script setup lang="ts">
import { computed } from 'vue'
import { useStreamStore } from '@/stores/streamStore'

const streamStore = useStreamStore()
const top3 = computed(() => streamStore.latestState?.top3 ?? [])
</script>

<template>
  <div class="top3 surface">
    <h3 class="section-title">
      TOP-3 候选
      <span class="section-title__hint">LSTM 多尺度投票</span>
    </h3>

    <div v-if="top3.length === 0" class="empty">
      <div class="empty-text">模型推理尚未就绪</div>
    </div>

    <ul v-else class="list">
      <li v-for="(item, i) in top3" :key="item.label" class="row-item">
        <div class="rank mono">{{ i + 1 }}</div>
        <div class="body">
          <div class="label">
            <span class="label-cn">{{ item.label_cn }}</span>
            <span class="label-en mono text-muted">{{ item.label }}</span>
          </div>
          <div class="bar">
            <div
              class="bar__fill"
              :class="{ 'bar__fill--top': i === 0 }"
              :style="{ width: (item.prob * 100) + '%' }"
            />
          </div>
        </div>
        <div class="prob mono">
          <span :class="{ 'text-cyan': i === 0 }">{{ item.prob.toFixed(2) }}</span>
        </div>
      </li>
    </ul>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.top3 {
  padding: $gap-4 $gap-5;
  display: flex;
  flex-direction: column;
}

.section-title__hint {
  margin-left: auto;
  font-size: 10px;
  font-weight: 500;
  letter-spacing: 0.5px;
  color: $text-muted;
  text-transform: none;
}

.empty {
  padding: $gap-4 0;
  text-align: center;
  color: $text-muted;
  font-size: 13px;
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: $gap-3;
}

.row-item {
  display: flex;
  align-items: center;
  gap: $gap-3;
}

.rank {
  width: 22px;
  height: 22px;
  border-radius: 4px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
  background: rgba(102, 178, 255, 0.1);
  color: $accent-light;
  border: 1px solid $border-soft;
  flex-shrink: 0;
}

.row-item:nth-child(1) .rank {
  background: rgba(0, 229, 255, 0.15);
  color: $accent-cyan;
  border-color: rgba(0, 229, 255, 0.5);
}

.body {
  flex: 1;
  min-width: 0;
}

.label {
  display: flex;
  align-items: baseline;
  gap: $gap-2;
  font-size: 13px;
  font-weight: 600;
  color: $text-primary;
  margin-bottom: 4px;
}

.label-en {
  font-size: 10px;
  letter-spacing: 0.5px;
  text-transform: none;
}

.bar {
  height: 6px;
  background: rgba(10, 25, 41, 0.6);
  border-radius: 3px;
  overflow: hidden;
  border: 1px solid $border-soft;

  &__fill {
    height: 100%;
    background: linear-gradient(90deg, $accent-blue, $accent-light);
    border-radius: 3px;
    transition: width 0.3s ease;

    &--top {
      background: linear-gradient(90deg, $accent-cyan, #4ff0ff);
      box-shadow: 0 0 8px rgba(0, 229, 255, 0.5);
    }
  }
}

.prob {
  min-width: 42px;
  text-align: right;
  font-size: 15px;
  font-weight: 700;
  color: $text-primary;
}
</style>
