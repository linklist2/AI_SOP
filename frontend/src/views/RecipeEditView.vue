<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { rest, type RecipeInfo, type RecipeStep } from '@/api/rest'

const route = useRoute()
const router = useRouter()

const isNew = computed(() => route.name === 'recipe-new')
const recipeId = computed(() => (route.params.id as string) || '')

const name = ref('')
const dataYaml = ref('')
const steps = ref<RecipeStep[]>([])
const classes = ref<string[]>([])
const loading = ref(false)
const saving = ref(false)
const initial = ref<RecipeInfo | null>(null)

async function load() {
  if (isNew.value) {
    // suggest a default id from query
    name.value = ''
    dataYaml.value = ''
    steps.value = []
    classes.value = []
    return
  }
  loading.value = true
  try {
    const r = await rest.getRecipe(recipeId.value)
    initial.value = r
    name.value = r.name
    dataYaml.value = r.data_yaml
    classes.value = r.classes
    steps.value = JSON.parse(JSON.stringify(r.steps))
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(() => route.params.id, load)

function addStep() {
  steps.value.push({
    id: `s${steps.value.length + 1}`,
    name: '',
    target_class: classes.value[0] || '',
    prerequisites: [],
    min_duration_sec: 2.0,
    yolo_conf_threshold: 0.25,
  })
}

function removeStep(i: number) {
  steps.value.splice(i, 1)
}

function moveStep(i: number, delta: number) {
  const j = i + delta
  if (j < 0 || j >= steps.value.length) return
  const tmp = steps.value[i]
  steps.value[i] = steps.value[j]
  steps.value[j] = tmp
}

function stepIds() {
  return steps.value.map(s => s.id)
}

async function save() {
  saving.value = true
  try {
    if (isNew.value) {
      const created = await rest.createRecipe({
        id: recipeId.value,
        name: name.value,
        data_yaml: dataYaml.value,
        steps: steps.value,
      })
      ElMessage.success(`配方 ${created.id} 已创建`)
      router.push(`/recipes/${created.id}`)
    } else {
      await rest.updateRecipe(recipeId.value, {
        name: name.value,
        steps: steps.value,
      })
      ElMessage.success('已保存')
      await load()
    }
  } catch (e) {
    /* toast */
  } finally {
    saving.value = false
  }
}

function cyclesPresent(): boolean {
  // Quick client-side check: each prerequisite must reference a step
  // defined earlier (index < self). This is a sufficient (not necessary)
  // condition for DAG; backend still validates.
  const order: string[] = steps.value.map(s => s.id)
  for (const s of steps.value) {
    for (const pre of s.prerequisites) {
      if (pre === s.id) return true
      if (!order.includes(pre)) return true
      if (order.indexOf(pre) > order.indexOf(s.id)) return true
    }
  }
  return false
}
</script>

<template>
  <div class="recipe-edit">
    <header class="view-head surface">
      <div>
        <h2 class="view-title">
          {{ isNew ? '新建配方' : `编辑配方：${recipeId}` }}
        </h2>
        <p class="view-sub">
          定义产品 SOP 步骤 + 依赖图。每步绑定一个 YOLO 类别，<br>
          <code>prerequisites</code> 留空表示可与任何步骤并行开始。
        </p>
      </div>
      <div class="head-actions">
        <el-button @click="router.push('/recipes')">返回列表</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </div>
    </header>

    <div v-loading="loading" class="grid">
      <section class="card surface">
        <h3 class="card-title">基础</h3>
        <el-form label-position="top">
          <el-form-item label="配方 ID" v-if="isNew">
            <el-input v-model="recipeId" placeholder="例如 330 / mobile_sar" />
          </el-form-item>
          <el-form-item label="配方名称">
            <el-input v-model="name" placeholder="例如 产品 330 (mobile_sar)" />
          </el-form-item>
          <el-form-item label="YOLO data.yaml 路径">
            <el-input
              v-model="dataYaml"
              :disabled="!isNew"
              placeholder="例如 backend/storage/datasets/330/data.yaml"
            />
          </el-form-item>
          <el-form-item v-if="classes.length" label="YOLO 类别">
            <div class="chips">
              <span v-for="c in classes" :key="c" class="chip">{{ c }}</span>
            </div>
          </el-form-item>
          <el-form-item v-else>
            <span class="text-muted">保存配方后自动从 data.yaml 推断</span>
          </el-form-item>
        </el-form>
      </section>

      <section class="card surface">
        <div class="card-head">
          <h3 class="card-title">SOP 步骤依赖图</h3>
          <el-button size="small" type="primary" @click="addStep">+ 添加步骤</el-button>
        </div>
        <p v-if="steps.length === 0" class="text-muted">点击"添加步骤"开始。</p>
        <div v-else class="step-list">
          <div v-for="(s, i) in steps" :key="i" class="step-row">
            <div class="step-row__idx mono">{{ String(i + 1).padStart(2, '0') }}</div>
            <div class="step-row__fields">
              <el-form label-position="top" :inline="false">
                <el-row :gutter="8">
                  <el-col :span="6">
                    <el-form-item label="ID">
                      <el-input v-model="s.id" placeholder="s1" />
                    </el-form-item>
                  </el-col>
                  <el-col :span="9">
                    <el-form-item label="名称">
                      <el-input v-model="s.name" placeholder="取料 / 放置 / ..." />
                    </el-form-item>
                  </el-col>
                  <el-col :span="9">
                    <el-form-item label="绑定 YOLO 类别">
                      <el-select v-model="s.target_class" placeholder="选择类别" style="width:100%">
                        <el-option v-for="c in classes" :key="c" :label="c" :value="c" />
                      </el-select>
                    </el-form-item>
                  </el-col>
                </el-row>
                <el-row :gutter="8">
                  <el-col :span="12">
                    <el-form-item label="前置步骤 (prerequisites)">
                      <el-select
                        v-model="s.prerequisites"
                        multiple
                        filterable
                        placeholder="可多选；留空=无前置，可与任何步骤并行"
                        style="width:100%"
                      >
                        <el-option
                          v-for="opt in stepIds().filter(x => x !== s.id)"
                          :key="opt"
                          :label="opt"
                          :value="opt"
                        />
                      </el-select>
                    </el-form-item>
                  </el-col>
                  <el-col :span="6">
                    <el-form-item label="最短耗时 (秒)">
                      <el-input-number v-model="s.min_duration_sec" :min="0.5" :step="0.5" />
                    </el-form-item>
                  </el-col>
                  <el-col :span="6">
                    <el-form-item label="YOLO 置信度门槛">
                      <el-input-number
                        v-model="s.yolo_conf_threshold"
                        :min="0.05"
                        :max="0.95"
                        :step="0.05"
                      />
                    </el-form-item>
                  </el-col>
                </el-row>
              </el-form>
            </div>
            <div class="step-row__actions">
              <el-button size="small" :disabled="i === 0" @click="moveStep(i, -1)">↑</el-button>
              <el-button size="small" :disabled="i === steps.length - 1" @click="moveStep(i, 1)">↓</el-button>
              <el-button size="small" type="danger" @click="removeStep(i)">删</el-button>
            </div>
          </div>
        </div>
        <el-alert
          v-if="cyclesPresent()"
          type="error"
          show-icon
          :closable="false"
          title="DAG 校验失败"
          description="存在自引用、未知步骤、或步骤 A 的前置指向比它后定义的步骤 B (会形成环)。请修正后保存。"
        />
      </section>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.recipe-edit {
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
  line-height: 1.5;
}

.head-actions {
  display: flex;
  gap: 8px;
}

.grid {
  display: grid;
  grid-template-columns: minmax(280px, 1fr) minmax(0, 3fr);
  gap: $gap-4;
}

@media (max-width: 1024px) {
  .grid { grid-template-columns: 1fr; }
}

.card {
  padding: $gap-4;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: $gap-3;
}

.card-title {
  font-size: 14px;
  color: $accent-cyan;
  margin: 0 0 $gap-3 0;
  letter-spacing: 1px;
  font-weight: 700;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.chip {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 3px;
  background: rgba(0, 229, 255, 0.08);
  border: 1px solid rgba(0, 229, 255, 0.3);
  color: $accent-cyan;
  font-size: 11px;
  font-family: $font-mono;
}

.step-list {
  display: flex;
  flex-direction: column;
  gap: $gap-3;
}

.step-row {
  display: flex;
  align-items: stretch;
  gap: $gap-3;
  padding: $gap-3;
  background: rgba(10, 25, 41, 0.6);
  border: 1px solid $border-soft;
  border-radius: $radius-md;
}

.step-row__idx {
  font-size: 14px;
  font-weight: 700;
  color: $accent-cyan;
  align-self: flex-start;
  padding-top: 4px;
}

.step-row__fields {
  flex: 1;
  min-width: 0;
}

.step-row__actions {
  display: flex;
  flex-direction: column;
  gap: 4px;
  align-self: flex-start;
}
</style>