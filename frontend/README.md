# AI-SOP Frontend

Vue 3 + Vite + TypeScript + Element Plus 蓝色工业风实时仪表盘。

## 启动

```bash
npm install
npm run dev          # 开发 (默认 :5173,Vite 代理 /api -> :8000)
npm run typecheck    # vue-tsc 类型检查
npm run build        # 产出 dist/
```

## 主题

`src/styles/_variables.scss` — 颜色 / 字体 / 间距 / 阴影 单一来源。

主色板:

| Token | 颜色 | 用途 |
|---|---|---|
| `$bg-deep` | `#0a1929` | 页面背景 |
| `$bg-panel` | `#132f4c` | 卡片底 |
| `$accent-cyan` | `#00e5ff` | LED 激活 / 进度高亮 |
| `$accent-blue` | `#1976d2` | 渐变起点 / 强调 |
| `$accent-light` | `#66b2ff` | 次级文字 / 边框 |
| `$text-primary` | `#e3f2fd` | 主要文字 |

视觉特性:
- **车间方格地坪** 32px 双向 grid (`body::before`)
- **LED 状态点** 径向渐变 + 呼吸动画
- **环形进度** SVG `stroke-dasharray` 绑置信度
- **数字等宽** FPS / t_ms / 置信度用 JetBrains Mono
- **Element Plus 主题覆盖** 全部 CSS 变量在 `element-overrides.scss` 中重写

## 目录

```
src/
├── api/          # axios + 自动重连 WS
├── components/   # 9 个展示组件
├── stores/       # 4 个 Pinia store
├── styles/       # 主题与全局
├── views/        # 3 个页面 (Dashboard / History / Settings)
├── router/
├── App.vue
└── main.ts
```

## 后端约定

开发环境由 Vite 代理:
- `/api/*` → `http://localhost:8000/api/*`
- `/ws/*`  → `ws://localhost:8000/ws/*`

WS 消息类型: `frame` / `state` / `step_complete` / `step_started` / `finished` / `error`。
