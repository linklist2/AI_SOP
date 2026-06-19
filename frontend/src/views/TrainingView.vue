<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { rest, type RecipeInfo, type TrainJobInfo } from '@/api/rest'

const route = useRoute()
const router = useRouter()

const recipes = ref<RecipeInfo[]>([])
const jobsByRecipe = ref<Record<string, TrainJobInfo[]>>({})
const starting = ref<string | null>(null)
const loading = ref(false)

async function refresh() {
  loading.value = true
  try {
    recipes.value = await rest.listRecipes()
    const all = await rest.listTrainJobs()
    const map: Record<string, TrainJobInfo[]> = {}
    for (const j of all) {
      if (!map[j.recipe_id]) map[j.recipe_id] = []
      map[j.recipe_id].push(j)
    }
    // Sort each recipe's jobs newest first
    for (const k of Object.keys(map)) {
      map[k].sort((a, b) => (b.started_at || '').localeCompare(a.started_at || ''))
    }
    jobsByRecipe.value = map
  } finally {
    loading.value = false
  }
}

onMounted(refresh)

const highlightRecipe = computed(() => (route.query.recipe as string) || '')

async function startTrain(r: RecipeInfo) {
  starting.value = r.id
  try {
    const job = await rest.startTrain({
      recipe_id: r.id,
      epochs: 80,
      imgsz: 960,
      batch: 8,
    })
    ElMessage.success(`训练任务已启动: ${job.id}`)
    router.push(`/training/${job.id}`)
  } catch (e) {
    /* toast shown */
  } finally {
    starting.value = null
  }
}

function statusColor(s: string) {
  if (s === 'finished') return '#00c853'
  if (s === 'running') return '#00e5ff'
  if (s === 'error') return '#ff5252'
  if (s === 'cancelled') return '#ffb300'
  return '#90a4ae'
}
</script>

<template>
  <div class="training-view">
    <header class="view-head surface">
      <div>
        <h2 class="view-title">模型训练 / Training</h2>
        <p class="view-sub">为每个配方单独训练 YOLO 模型（替换 <code>backend/models/yolo/recipes/&lt;id&gt;/best.pt</code>）。</p>
      </div>
    </header>

    <div v-loading="loading" class="recipe-grid">
      <div
        v-for="r in recipes"
        :key="r.id"
        :class="['recipe-card', 'surface', highlightRecipe === r.id ? 'recipe-card--highlight' : '']"
      >
        <div class="recipe-card__head">
          <h3 class="recipe-card__title">{{ r.name }} <span class="text-muted mono">{{ r.id }}</span></h3>
          <span :class="['badge', r.model_exists ? 'badge--ok' : 'badge--warn']">
            {{ r.model_exists ? '✓ 模型就绪' : '✗ 未训练' }}
          </span>
        </div>
        <div class="recipe-card__classes">
          <span v-if="r.classes.length === 0" class="text-muted">类别未加载</span>
          <span v-else>{{ r.classes.join(' / ') }}</span>
        </div>
        <div class="recipe-card__jobs">
          <h4 class="jobs-title">最近训练任务</h4>
          <div v-if="(jobsByRecipe[r.id] || []).length === 0" class="text-muted jobs-empty">暂无</div>
          <ul v-else class="jobs-list">
            <li v-for="j in jobsByRecipe[r.id].slice(0, 3)" :key="j.id">
              <router-link :to="`/training/${j.id}`" class="job-link">
                <span :style="{ color: statusColor(j.status), fontWeight: 700 }">{{ j.status }}</span>
                <span class="job-id mono">{{ j.id }}</span>
                <span class="job-meta">{{ j.started_at || '—' }}</span>
              </router-link>
            </li>
          </ul>
        </div>
        <div class="recipe-card__actions">
          <el-button
            type="primary"
            :loading="starting === r.id"
            @click="startTrain(r)"
          >
            {{ r.model_exists ? '重新训练' : '开始训练' }}
          </el-button>
          <el-button @click="router.push(`/recipes/${r.id}`)">编辑配方</el-button>
        </div>
      </div>
      <div v-if="recipes.length === 0 && !loading" class="empty surface">
        <p class="text-muted">还没有配方，请先到「配方管理」创建一个。</p>
        <el-button @click="router.push('/recipes')">→ 配方管理</el-button>
      </div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.training-view {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: $gap-4;
  padding: 16px;
  min-height: 0;
  overflow: auto;
}

.view-head {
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
  line-height: 1.5;
}

.recipe-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
  gap: $gap-4;
}

.recipe-card {
  padding: $gap-4;
  display: flex;
  flex-direction: column;
  gap: $gap-3;
}

.recipe-card--highlight {
  border-color: $accent-cyan;
  box-shadow: 0 0 12px rgba(0, 229, 255, 0.3);
}

.recipe-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $gap-2;
}

.recipe-card__title {
  font-size: 14px;
  color: $text-primary;
  margin: 0;
  font-weight: 700;
}

.recipe-card__classes {
  font-size: 12px;
  color: $text-secondary;
  font-family: $font-mono;
}

.recipe-card__jobs {
  border-top: 1px solid $border-soft;
  padding-top: $gap-2;
}

.jobs-title {
  font-size: 11px;
  color: $text-muted;
  margin: 0 0 $gap-2 0;
  letter-spacing: 1px;
  font-weight: 700;
}

.jobs-empty {
  font-size: 11px;
  padding: 4px 0;
}

.jobs-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.job-link {
  display: grid;
  grid-template-columns: 80px 1fr auto;
  gap: 8px;
  font-size: 11px;
  text-decoration: none;
  color: $text-primary;
  padding: 4px 8px;
  border-radius: 3px;
  background: rgba(10, 25, 41, 0.5);
  &:hover { background: rgba(102, 178, 255, 0.08); }
}

.job-id { color: $text-secondary; font-size: 10px; }
.job-meta { color: $text-muted; font-size: 10px; }

.recipe-card__actions {
  display: flex;
  gap: 8px;
  margin-top: auto;
}

.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 3px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.5px;
}
.badge--ok {
  background: rgba(0, 200, 83, 0.15);
  color: $success-green;
  border: 1px solid rgba(0, 200, 83, 0.4);
}
.badge--warn {
  background: rgba(255, 179, 0, 0.15);
  color: $warn-amber;
  border: 1px solid rgba(255, 179, 0, 0.4);
}

.empty {
  grid-column: 1 / -1;
  padding: 60px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: $gap-4;
}
</style>