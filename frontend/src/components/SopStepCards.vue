<script setup lang="ts">
import { computed } from 'vue'
import { useStreamStore } from '@/stores/streamStore'
import StepCard from './StepCard.vue'

const streamStore = useStreamStore()
const steps = computed(() => streamStore.latestState?.steps ?? [])
const total = computed(() => streamStore.latestState?.total ?? steps.value.length ?? 5)
</script>

<template>
  <div class="sop-cards surface">
    <h3 class="section-title">
      SOP 步骤卡 / Step Cards
      <span class="section-title__hint">{{ total }} 步标准作业流程</span>
    </h3>
    <div class="grid">
      <StepCard
        v-for="i in total"
        :key="i - 1"
        :index="i - 1"
        :total="total"
        :step="steps[i - 1] ?? null"
      />
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.sop-cards {
  padding: $gap-4 $gap-5;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.section-title__hint {
  margin-left: auto;
  font-size: 10px;
  font-weight: 500;
  letter-spacing: 0.5px;
  color: $text-muted;
  text-transform: none;
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: $gap-3;
  flex: 1;
  min-height: 0;
}
</style>
