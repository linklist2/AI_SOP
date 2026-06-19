import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { rest, type RecipeInfo } from '@/api/rest'

export const useRecipeStore = defineStore('recipe', () => {
  const recipes = ref<RecipeInfo[]>([])
  const selectedId = ref<string | null>(null)
  const loading = ref(false)

  const selected = computed(() =>
    recipes.value.find(r => r.id === selectedId.value) || null
  )

  async function refresh() {
    loading.value = true
    try {
      recipes.value = await rest.listRecipes()
    } finally {
      loading.value = false
    }
  }

  function select(id: string | null) {
    selectedId.value = id
  }

  return {
    recipes,
    selectedId,
    selected,
    loading,
    refresh,
    select,
  }
})