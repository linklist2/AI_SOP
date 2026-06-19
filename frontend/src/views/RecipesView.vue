<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { rest, type RecipeInfo } from '@/api/rest'

const router = useRouter()
const recipes = ref<RecipeInfo[]>([])
const loading = ref(false)

async function refresh() {
  loading.value = true
  try {
    recipes.value = await rest.listRecipes()
  } catch (e) {
    // rest interceptor already shows the toast
  } finally {
    loading.value = false
  }
}

onMounted(refresh)

function createNew() {
  router.push('/recipes/new')
}

function edit(r: RecipeInfo) {
  router.push(`/recipes/${r.id}`)
}

async function remove(r: RecipeInfo) {
  try {
    await ElMessageBox.confirm(
      `确定删除配方 "${r.name}" (${r.id})? 此操作不可撤销。`,
      '删除配方',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  try {
    await rest.deleteRecipe(r.id)
    ElMessage.success(`已删除 ${r.id}`)
    await refresh()
  } catch (e) {
    /* toast shown */
  }
}

function goTraining(r: RecipeInfo) {
  router.push({ path: '/training', query: { recipe: r.id } })
}
</script>

<template>
  <div class="recipes-view">
    <header class="view-head surface">
      <div>
        <h2 class="view-title">配方管理 / Recipes</h2>
        <p class="view-sub">每个产品一份配方，绑定自己的 YOLO 模型与 SOP 步骤依赖图。</p>
      </div>
      <el-button type="primary" @click="createNew">+ 新建配方</el-button>
    </header>

    <el-table
      v-loading="loading"
      :data="recipes"
      class="surface recipes-table"
      stripe
    >
      <el-table-column prop="id" label="ID" width="120" />
      <el-table-column prop="name" label="名称" min-width="180" />
      <el-table-column prop="classes" label="类别" min-width="160">
        <template #default="{ row }">
          <span v-if="row.classes.length === 0" class="text-muted">未加载</span>
          <span v-else>{{ row.classes.join(' / ') }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="step_count" label="步骤数" width="80" />
      <el-table-column label="模型状态" width="120">
        <template #default="{ row }">
          <span :class="['badge', row.model_exists ? 'badge--ok' : 'badge--warn']">
            {{ row.model_exists ? '✓ 已训练' : '✗ 未训练' }}
          </span>
        </template>
      </el-table-column>
      <el-table-column prop="updated_at" label="更新时间" width="180" />
      <el-table-column label="操作" width="260" fixed="right">
        <template #default="{ row }">
          <el-button size="small" @click="edit(row)">编辑</el-button>
          <el-button size="small" type="success" @click="goTraining(row)">训练</el-button>
          <el-button size="small" type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
      <template #empty>
        <div class="empty">
          <p class="text-muted">还没有配方。点击右上角"新建配方"开始。</p>
        </div>
      </template>
    </el-table>
  </div>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.recipes-view {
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

.recipes-table {
  flex: 1;
}

.empty {
  text-align: center;
  padding: 40px 0;
}

.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 3px;
  font-size: 11px;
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
</style>