<script setup lang="ts">
import { computed } from 'vue'
import { useLogStore } from '@/stores/logStore'

const logStore = useLogStore()
const events = computed(() => logStore.events)

function eventColor(event: string) {
  if (event === 'step_completed') return 'pill--green'
  if (event === 'step_started') return 'pill--cyan'
  if (event === 'step_timeout') return 'pill--red'
  if (event === 'error') return 'pill--red'
  return 'pill--grey'
}
</script>

<template>
  <div class="log-panel surface">
    <h3 class="section-title">
      执行日志 / Execution Log
      <span class="section-title__hint">
        共 {{ logStore.count }} 条
      </span>
      <button class="btn-clear" @click="logStore.clear">清空</button>
    </h3>

    <div class="table-wrap">
      <table class="log-table">
        <thead>
          <tr>
            <th class="col-time">时间</th>
            <th class="col-event">事件</th>
            <th class="col-step">步骤</th>
            <th class="col-label">标签</th>
            <th class="col-conf">置信度</th>
            <th class="col-snap">截图</th>
          </tr>
        </thead>
        <tbody v-if="events.length">
          <tr v-for="(ev, i) in events" :key="i">
            <td class="col-time mono">
              {{ (ev.t_ms / 1000).toFixed(2) }}s
            </td>
            <td>
              <span :class="['pill', eventColor(ev.event)]">{{ ev.event }}</span>
            </td>
            <td class="mono">{{ ev.step_idx != null ? String(ev.step_idx).padStart(2, '0') : '—' }}</td>
            <td class="text-cyan">{{ ev.label_cn || ev.show || '—' }}</td>
            <td class="mono">
              <span v-if="typeof ev.confidence === 'number'">{{ (ev.confidence * 100).toFixed(1) }}%</span>
              <span v-else>—</span>
            </td>
            <td>
              <a v-if="ev.snapshot_url" :href="ev.snapshot_url" target="_blank" class="snap-link">查看</a>
              <span v-else class="text-dim">—</span>
            </td>
          </tr>
        </tbody>
        <tbody v-else>
          <tr>
            <td colspan="6" class="empty-row">暂无日志事件</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.log-panel {
  display: flex;
  flex-direction: column;
  padding: $gap-4 $gap-5;
  min-height: 0;
  flex: 1;
}

.section-title__hint {
  margin-left: auto;
  font-size: 10px;
  font-weight: 500;
  letter-spacing: 0.5px;
  color: $text-muted;
  text-transform: none;
}

.btn-clear {
  margin-left: $gap-3;
  padding: 2px 10px;
  background: rgba(102, 178, 255, 0.08);
  border: 1px solid $border-soft;
  color: $text-secondary;
  border-radius: 4px;
  font-size: 10px;
  letter-spacing: 1px;
  cursor: pointer;
  &:hover { background: rgba(102, 178, 255, 0.18); color: $text-primary; }
}

.table-wrap {
  flex: 1;
  min-height: 0;
  overflow: auto;
  border: 1px solid $border-soft;
  border-radius: $radius-md;
  background: rgba(10, 25, 41, 0.4);
}

.log-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;

  thead {
    position: sticky;
    top: 0;
    z-index: 1;
    background: rgba(10, 25, 41, 0.95);
  }

  th {
    text-align: left;
    padding: 8px 12px;
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 1.5px;
    color: $accent-light;
    text-transform: uppercase;
    border-bottom: 1px solid rgba(0, 229, 255, 0.4);
  }

  td {
    padding: 7px 12px;
    color: $text-primary;
    border-bottom: 1px solid $border-soft;
  }

  tbody tr:hover td {
    background: rgba(102, 178, 255, 0.08);
  }
}

.col-time { width: 80px; color: $text-muted; }
.col-event { width: 130px; }
.col-step { width: 50px; }
.col-conf { width: 80px; }
.col-snap { width: 80px; }

.snap-link {
  color: $accent-cyan;
  text-decoration: none;
  border-bottom: 1px dashed $accent-cyan;
  font-size: 11px;
  &:hover { color: $accent-light; }
}

.empty-row {
  text-align: center;
  color: $text-muted;
  padding: $gap-5 !important;
  font-style: italic;
}
</style>
