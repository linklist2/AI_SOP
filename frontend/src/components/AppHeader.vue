<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { WsClient, type WsStatus } from '@/api/ws'
import { useSessionStore } from '@/stores/sessionStore'

const route = useRoute()
const router = useRouter()
const sessionStore = useSessionStore()

const navItems = [
  { name: 'dashboard', path: '/', label: '实时仪表盘', icon: 'DataLine' },
  { name: 'recipes', path: '/recipes', label: '配方管理', icon: 'Collection' },
  { name: 'training', path: '/training', label: '模型训练', icon: 'Cpu' },
  { name: 'history', path: '/history', label: '历史记录', icon: 'Clock' },
  { name: 'settings', path: '/settings', label: '系统设置', icon: 'Setting' }
]

const now = ref(new Date())
let timer: number | undefined
let navClickHandler: ((e: Event) => void) | null = null

const wsStatus = ref<WsStatus>('idle')
const globalWs = ref<WsClient | null>(null)

onMounted(() => {
  timer = window.setInterval(() => (now.value = new Date()), 1000)

  // Last-resort fallback: capture-phase click listener on the header nav.
  // If the router-link handler is ever swallowed (e.g. by a global
  // pointer-events:none ancestor added transiently, or by an
  // element-plus toast that captured focus), this still routes the click.
  const nav = document.querySelector('.app-header .nav')
  if (nav) {
    navClickHandler = (e: Event) => {
      const target = e.target as HTMLElement | null
      const a = target?.closest('a')
      if (!a) return
      const href = a.getAttribute('href') || ''
      if (!href.startsWith('#/')) return
      const path = href.slice(1)  // "#/history" -> "/history"
      if (route.path === path) return
      e.preventDefault()
      e.stopPropagation()
      router.push(path).catch(() => {
        if (typeof window !== 'undefined') {
          window.location.hash = '#' + path
        }
      })
    }
    nav.addEventListener('click', navClickHandler, true)
  }
})
onBeforeUnmount(() => {
  if (timer) window.clearInterval(timer)
  globalWs.value?.close()
  const nav = document.querySelector('.app-header .nav')
  if (nav && navClickHandler) nav.removeEventListener('click', navClickHandler, true)
})

const timeStr = computed(() => {
  const d = now.value
  const pad = (n: number) => n.toString().padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
})

const sessionLabel = computed(() => sessionStore.session?.video_name ?? '未选择视频')

// The scanline is a "system is alive" visual cue. Stop it from animating
// once the session is no longer running so a finished/paused/idle session
// doesn't keep flashing at the user.
const scanlineActive = computed(() => sessionStore.isRunning)
</script>

<template>
  <header class="app-header">
    <div class="header-inner">
      <div class="brand">
        <div class="brand-mark">
          <svg viewBox="0 0 32 32" width="32" height="32" aria-hidden="true">
            <circle cx="16" cy="16" r="10" fill="none" stroke="currentColor" stroke-width="2" opacity="0.4" />
            <circle cx="16" cy="16" r="3" fill="currentColor" />
            <path d="M16 2 L16 6 M16 26 L16 30 M2 16 L6 16 M26 16 L30 16" stroke="currentColor" stroke-width="2" stroke-linecap="round" opacity="0.6" />
          </svg>
        </div>
        <div class="brand-text">
          <div class="brand-title">AI-SOP</div>
          <div class="brand-sub">工业装配 SOP 实时识别</div>
        </div>
      </div>

      <nav class="nav">
        <a
          v-for="item in navItems"
          :key="item.name"
          :href="'#' + item.path"
          :class="['nav-item', { active: route.name === item.name }]"
        >
          <span class="nav-bar" />
          <span class="nav-label">{{ item.label }}</span>
        </a>
      </nav>

      <div class="meta">
        <div class="meta-item">
          <span class="meta-label">当前会话</span>
          <span class="meta-value mono">{{ sessionLabel }}</span>
        </div>
        <div class="meta-item meta-time">
          <span class="meta-label">系统时间</span>
          <span class="meta-value mono">{{ timeStr }}</span>
        </div>
      </div>
    </div>
    <div :class="['scanline', { 'scanline--idle': !scanlineActive }]" />
  </header>
</template>

<style lang="scss" scoped>
@use '@/styles/variables' as *;

.app-header {
  position: relative;
  height: 64px;
  background: linear-gradient(180deg, rgba(19, 47, 76, 0.95) 0%, rgba(10, 25, 41, 0.95) 100%);
  border-bottom: 1px solid rgba(0, 229, 255, 0.32);
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);
  z-index: 10;
  flex-shrink: 0;
  overflow: hidden;
}

.header-inner {
  height: 100%;
  display: flex;
  align-items: center;
  gap: $gap-5;
  padding: 0 $gap-5;
  position: relative;
  z-index: 2;
}

.brand {
  display: flex;
  align-items: center;
  gap: $gap-3;
  color: $accent-cyan;
  filter: drop-shadow(0 0 6px rgba(0, 229, 255, 0.4));
}

.brand-mark {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: $radius-md;
  background: rgba(0, 229, 255, 0.08);
  border: 1px solid rgba(0, 229, 255, 0.4);
}

.brand-title {
  font-size: 20px;
  font-weight: 800;
  letter-spacing: 2px;
  color: $text-primary;
}

.brand-sub {
  font-size: 11px;
  color: $text-muted;
  letter-spacing: 1px;
  margin-top: 2px;
}

.nav {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-left: $gap-5;
}

.nav-item {
  position: relative;
  background: transparent;
  border: 0;
  color: $text-secondary;
  font-family: $font-sans;
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.5px;
  padding: 10px 18px;
  cursor: pointer;
  border-radius: $radius-sm;
  text-decoration: none;
  transition: color 0.2s ease, background 0.2s ease;

  .nav-bar {
    position: absolute;
    left: 18px;
    right: 18px;
    bottom: 2px;
    height: 2px;
    background: transparent;
    border-radius: 2px;
    transition: background 0.2s ease, box-shadow 0.2s ease;
  }

  &:hover {
    color: $text-primary;
    background: rgba(102, 178, 255, 0.08);
  }

  &.active {
    color: $accent-cyan;
    background: rgba(0, 229, 255, 0.1);

    .nav-bar {
      background: $accent-cyan;
      box-shadow: 0 0 8px rgba(0, 229, 255, 0.7);
    }
  }
}

.meta {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: $gap-4;
}

.meta-item {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  padding: 6px 14px;
  border: 1px solid $border-soft;
  border-radius: $radius-md;
  background: rgba(10, 25, 41, 0.6);
}

.meta-label {
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 1.5px;
  color: $text-muted;
}

.meta-value {
  font-size: 13px;
  color: $text-primary;
  font-weight: 600;
  margin-top: 2px;
}

.meta-time .meta-value {
  color: $accent-cyan;
}

/* Animated scan line under header */
.scanline {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  height: 1px;
  background: linear-gradient(
    90deg,
    transparent 0%,
    rgba(0, 229, 255, 0.6) 50%,
    transparent 100%
  );
  background-size: 200% 100%;
  animation: scan 4s linear infinite;
}
.scanline--idle {
  /* Dim the line and freeze it once the session is no longer running. */
  opacity: 0.25;
  animation: none;
  background-position: 0% 0%;
}
</style>
