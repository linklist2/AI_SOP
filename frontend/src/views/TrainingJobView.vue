<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { rest, type TrainJobInfo } from '@/api/rest'

const route = useRoute()
const router = useRouter()

const jobId = computed(() => route.params.jobId as string)
const job = ref<TrainJobInfo | null>(null)
const polling = ref(false)
let timer: number | undefined

async function refresh() {
  polling.value = true
  try {
    job.value = await rest.getTrainJob(jobId.value)
  } catch (e) {
    // toast shown
  } finally {
    polling.value = false
  }
  if (job.value && (job.value.status === 'running' || job.value.status === 'pending')) {
    if (timer === undefined) {
      timer = window.setInterval(refresh, 1500)
    }
  } else if (timer !== undefined) {
    window.clearInterval(timer)
    timer = undefined
  }
}

async function cancelJob() {
  try {
    await rest.cancelTrain(jobId.value)
    ElMessage.info('已发送取消信号')
    await refresh()
  } catch (e) {
    /* toast */
  }
}

onMounted(refresh)
onBeforeUnmount(() => {
  if (timer !== undefined) window.clearInterval(timer)
})

const isTerminal = computed(() => {
  if (!job.value) return false
  return ['finished', 'error', 'cancelled'].includes(job.value.status)
})
</script>

<template>
  <div class="training-job">
    <header class="view-head surface">
      <div>
        <h2 class="view-title">训练任务 / {{ jobId }}</h2>
        <p class="view-sub">
          <template v-if="job">
            配方 <strong>{{ job.recipe_id }}</strong>
            · 状态 <span :class="['status-pill', `status-pill--${job.status}`]">{{ job.status }}</span>
          </template>
          <template v-else>加载中…</template>
        </p>
      </div>
      <div class="head-actions">
        <el-button @click="router.push('/training')">返回训练列表</el-button>
        <el-button
          v-if="job && !isTerminal"
          type="danger"
          :loading="polling"
          @click="cancelJob"
        >
          取消训练
        </el-button>
      </div>
    </header>

    <div class="grid">
      <section class="card surface">
        <h3 class="card-title">元数据</h3>
        <div v-if="job" class="meta">
          <div class="meta-row"><span>状态</span><span>{{ job.status }}</span></div>
          <div class="meta-row"><span>开始</span><span>{{ job.started_at || '—' }}</span></div>
          <div class="meta-row"><span>结束</span><span>{{ job.finished_at || '—' }}</span></div>
          <div class="meta-row"><span>epochs</span><span>{{ job.epochs }}</span></div>
          <div class="meta-row"><span>imgsz</span><span>{{ job.imgsz }}</span></div>
          <div class="meta-row"><span>batch</span><span>{{ job.batch }}</span></div>
          <div class="meta-row"><span>模型更新</span><span>{{ job.model_updated ? '是' : '否' }}</span></div>
          <div v-if="job.error_message" class="meta-row error">
            <span>错误</span><span>{{ job.error_message }}</span>
          </div>
        </div>
      </section>

      <section class="card log-card surface">
        <h3 class="card-title">
          训练日志（末尾 4KB）
          <span v-if="job && (job.status === 'running' || job.status === 'pending')" class="polling-dot" />
        </h3>
        <pre class="log-box">{{ job ? job.log_tail || '(空)' : '' }}</pre>
      </section>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.training-job {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: $gap-4;
  padding: 16px;
  min-height: 0;
  overflow: auto;
}

.view-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: $gap-4 $gap-5;
}

.view-title {
  font-size: 18px;
  color: $text-primary;
  margin: 0;
  font-weight: 700;
}

.view-sub {
  font-size: 12px;
  color: $text-muted;
  margin: 4px 0 0 0;
}

.head-actions { display: flex; gap: 8px; }

.grid {
  display: grid;
  grid-template-columns: minmax(280px, 1fr) minmax(0, 2fr);
  gap: $gap-4;
  flex: 1;
  min-height: 0;
}

@media (max-width: 1024px) {
  .grid { grid-template-columns: 1fr; }
}

.card {
  padding: $gap-4;
  display: flex;
  flex-direction: column;
}

.card-title {
  font-size: 12px;
  color: $accent-cyan;
  margin: 0 0 $gap-3 0;
  letter-spacing: 1px;
  font-weight: 700;
  display: flex;
  align-items: center;
  gap: 8px;
}

.meta {
  display: grid;
  grid-template-columns: 1fr;
  gap: 6px;
}

.meta-row {
  display: grid;
  grid-template-columns: 80px 1fr;
  gap: 8px;
  font-size: 12px;
  font-family: $font-mono;
  color: $text-secondary;
  span:first-child { color: $text-muted; }
}

.meta-row.error span:last-child { color: $error-red; }

.log-card { min-height: 0; }
.log-box {
  flex: 1;
  margin: 0;
  padding: $gap-3;
  background: rgba(0, 0, 0, 0.45);
  border: 1px solid $border-soft;
  border-radius: $radius-sm;
  color: #b9eaff;
  font-family: $font-mono;
  font-size: 11px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-all;
  overflow: auto;
  min-height: 320px;
}

.polling-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: $accent-cyan;
  box-shadow: 0 0 8px $accent-cyan;
  animation: pulse 1.5s infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 1; }
}

.status-pill {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 3px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.5px;
  text-transform: uppercase;
}
.status-pill--running { background: rgba(0, 229, 255, 0.15); color: $accent-cyan; }
.status-pill--pending { background: rgba(255, 179, 0, 0.15); color: $warn-amber; }
.status-pill--finished { background: rgba(0, 200, 83, 0.15); color: $success-green; }
.status-pill--error { background: rgba(255, 82, 82, 0.15); color: $error-red; }
.status-pill--cancelled { background: rgba(144, 164, 174, 0.15); color: $text-muted; }
</style>