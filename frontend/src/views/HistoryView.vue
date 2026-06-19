<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { rest, type SessionInfo } from '@/api/rest'

const sessions = ref<SessionInfo[]>([])
const loading = ref(false)

async function refresh() {
  loading.value = true
  try {
    sessions.value = await rest.listSessions()
  } catch (e) {
    ElMessage.error((e as Error).message || '加载失败')
  } finally {
    loading.value = false
  }
}

function fmtTime(ts?: number) {
  if (!ts) return '—'
  const d = new Date(ts * 1000)
  return d.toLocaleString('zh-CN', { hour12: false })
}

const STATUS_LABEL: Record<string, string> = {
  idle: '空闲',
  running: '识别中',
  paused: '已暂停',
  finished: '已完成',
  error: '出错'
}

function statusText(s: string) {
  return STATUS_LABEL[s] ?? s
}

function statusClass(s: SessionInfo['status']) {
  return {
    finished: 'pill--green',
    running: 'pill--cyan',
    paused: 'pill--amber',
    error: 'pill--red',
    idle: 'pill--grey'
  }[s]
}

onMounted(refresh)
</script>

<template>
  <div class="history">
    <div class="page-head surface">
      <h3 class="section-title">
        历史会话
        <span class="section-title__hint">本机内存中保存的最近会话</span>
      </h3>
      <button class="btn-refresh" @click="refresh">⟲ 刷新</button>
    </div>

    <div class="table-wrap surface">
      <table class="hist-table">
        <thead>
          <tr>
            <th>会话 ID</th>
            <th>视频</th>
            <th>状态</th>
            <th>进度</th>
            <th>开始时间</th>
            <th>结束时间</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody v-if="sessions.length">
          <tr v-for="s in sessions" :key="s.id">
            <td class="mono text-cyan">{{ s.id.slice(0, 8) }}</td>
            <td>{{ s.video_name }}</td>
            <td><span :class="['pill', statusClass(s.status)]">{{ statusText(s.status) }}</span></td>
            <td class="mono">{{ s.progress }} / {{ s.total }}</td>
            <td class="mono text-muted">{{ fmtTime(s.started_at) }}</td>
            <td class="mono text-muted">{{ fmtTime(s.finished_at) }}</td>
            <td>
              <a :href="`/api/sessions/${s.id}/log`" target="_blank" class="dl">下载日志</a>
            </td>
          </tr>
        </tbody>
        <tbody v-else>
          <tr><td colspan="7" class="empty">暂无历史会话</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.history {
  display: flex;
  flex-direction: column;
  gap: $gap-3;
  padding: 16px;
  flex: 1;
  min-height: 0;
}

.page-head {
  display: flex;
  align-items: center;
  padding: 12px 20px;
  position: relative;
  flex-shrink: 0;
}

.btn-refresh {
  margin-left: auto;
  padding: 6px 14px;
  background: rgba(102, 178, 255, 0.08);
  border: 1px solid $border-soft;
  color: $text-secondary;
  border-radius: 4px;
  font-size: 12px;
  cursor: pointer;
  &:hover { background: rgba(0, 229, 255, 0.12); color: $text-primary; }
}

.table-wrap {
  flex: 1;
  min-height: 0;
  padding: $gap-4 $gap-5;
  overflow: auto;
}

.hist-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;

  th {
    text-align: left;
    padding: 8px 12px;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.5px;
    color: $accent-light;
    border-bottom: 1px solid rgba(0, 229, 255, 0.4);
  }

  td {
    padding: 10px 12px;
    border-bottom: 1px solid $border-soft;
    color: $text-primary;
  }

  tbody tr:hover td { background: rgba(102, 178, 255, 0.06); }
}

.dl {
  color: $accent-cyan;
  text-decoration: none;
  border-bottom: 1px dashed $accent-cyan;
  &:hover { color: $accent-light; }
}

.empty {
  text-align: center;
  padding: $gap-5;
  color: $text-muted;
  font-style: italic;
}
</style>
