# AI-SOP — 工业装配 SOP 实时识别系统

> 在浏览器中实时显示 5 步装配流程的检测结果、置信度、Top-3 候选与证据截图。

本仓库基于 [xiabie666/AI-SOP](https://github.com/xiabie666/AI-SOP) 重构。原项目是 PyQt5 桌面单体应用，本次重构拆分为：

- **后端** — Python 3.10+ / FastAPI / YOLOv8 / MediaPipe / LSTM，通过 WebSocket 推送 JPEG 帧 + JSON 状态
- **前端** — Vue 3 + Vite + Element Plus + Pinia，深蓝现代工业风主题
- **legacy** — 原 PyQt5 桌面代码，只读保留作为参考

---

## 目录结构

```
AI-SOP/
├── backend/                # FastAPI 后端
│   ├── app/
│   │   ├── main.py         # FastAPI 入口 + lifespan 加载模型
│   │   ├── api/            # REST 路由 (videos, sessions, config)
│   │   │   └── sessions.py # 会话生命周期 / 日志 / 截图 / skip-step
│   │   ├── core/           # 推理核心
│   │   │   ├── pipeline.py # InferencePipeline 异步主循环 (YOLO/MediaPipe 并行)
│   │   │   ├── state.py    # SopStateMachine 5 步状态机 + CSV/LSTM 联合判定
│   │   │   ├── fusion.py   # LSTM 多尺度投票 (48/72/96 帧)
│   │   │   ├── models.py   # ModelBundle YOLO+LSTM+MediaPipe 加载
│   │   │   ├── features.py # 单帧特征 (YOLO 框 + 手部 21 关键点) → 146 维
│   │   │   ├── actions.py  # 5 步定义 / CSV 加载 / S1 边界常量
│   │   │   ├── video_source.py
│   │   │   └── session.py
│   │   ├── ws/             # WebSocket 处理器 + ConnectionManager
│   │   ├── schemas/        # Pydantic 消息模型
│   │   ├── utils/          # 图像编码 / 截图 / 绘制 / 时间
│   │   └── data/           # 时间线模板 CSV
│   │       └── full_timeline_10videos_template.csv
│   ├── models/             # 预训练权重 (git-lfs)
│   │   ├── yolo/weights/best.pt
│   │   └── lstm/{best_lstm_fine.pt, config.json, id2label.json}
│   ├── data/sample_videos/ # 示例视频
│   ├── storage/
│   │   ├── uploads/        # 用户上传视频
│   │   └── runs/           # 每次会话输出 (snapshots, events.csv, result.json)
│   ├── requirements.txt
│   └── .env.example
├── frontend/               # Vue 3 前端
│   ├── src/
│   │   ├── views/          # Dashboard / History / Settings
│   │   ├── components/     # VideoStreamPlayer / SopStepCards / CurrentStepPanel / ...
│   │   ├── stores/         # Pinia (session, stream, config, log)
│   │   ├── api/            # rest.ts (axios) + ws.ts (自动重连)
│   │   ├── styles/         # 蓝色工业风 SCSS 变量与主题
│   │   ├── router/         # hash 路由
│   │   ├── App.vue
│   │   └── main.ts
│   ├── package.json
│   └── vite.config.ts      # /api 和 /ws 代理到 :8000
├── legacy/                 # 原 PyQt5 桌面应用 (只读参考)
│   ├── ai_sop_gui.py
│   ├── train_yolo_mirror.py
│   ├── train_lstm_action.py
│   └── requirements.txt
└── README.md
```

---

## 快速启动

### 环境要求

| 工具 | 版本 | 备注 |
|---|---|---|
| Python | 3.10 或 3.11 | 3.12+ MediaPipe 无官方轮子 |
| Node.js | ≥ 18 | 前端 dev server |
| 浏览器 | Chrome / Edge / Firefox | 需要 WebSocket 支持 |
| GPU (可选) | NVIDIA + CUDA 12.1 | CPU 也能跑，速度慢 5-10 倍 |

### 1. 启动后端

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env        # Windows
# cp .env.example .env        # Linux / macOS
```

**GPU 加速（推荐）**：如果有 NVIDIA 显卡，重新装 CUDA 版 torch：

```bash
# 进入 venv 后：
pip uninstall -y torch torchvision
pip install torch==2.2.2+cu121 torchvision==0.17.2+cu121 \
    --index-url https://download.pytorch.org/whl/cu121
# 验证：
python -c "import torch; print('cuda:', torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else '')"
```

启动：

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
# 或带热重载（开发时用）：
# uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

打开 http://localhost:8000/docs 看到 Swagger UI 即表示成功。
启动日志里 `ModelBundle loaded: device=cuda:0` 表示 GPU 加速已启用。

### 2. 启动前端

```bash
cd frontend
npm install
npm run dev
```

打开 http://localhost:5173 即可看到蓝色工业风仪表盘。

> **Windows 上 `npm` 找不到？** 确认 Node.js 安装时勾选了 "Add to PATH"。或者在 Git Bash 里直接：
> ```bash
> PATH="/c/Program Files/nodejs:$PATH" node node_modules/vite/bin/vite.js
> ```

### 3. 跑通端到端

1. 打开 http://localhost:5173
2. 顶栏 **VIDEO** 下拉选择 `mirror_demo_01.mp4`（或点 **⬆ Upload** 上传新视频）
3. 工具栏点 **▶ Start** —— 后端开始推理
4. 视频流面板（左侧大屏）出现实时 JPEG 帧，含 YOLO 检测框 + MediaPipe 手部关键点
5. 右侧 **当前步骤** 卡片：环形置信度 + Hits 命中计数
6. **TOP-3 候选** 实时滚动
7. 底部 **SOP 步骤卡** 5 张卡片按 S1→S2→S3→S4→S5 依次亮起（青色辉光 → 绿色完成）
8. 每步完成自动写证据截图到 `backend/storage/runs/<session>/snapshots/`
9. 点 **⬇ Export Log** 下载 zip（events.csv + result.json + 5 张截图）

视频播完后 1-2 秒内，**STATUS** 会自动从 `RUNNING` 切到 `COMPLETED`。

![image-20260619155458214](https://gitee.com/zdzxczxcz/typora-img/raw/master/TyporaImg/20260619155458684.png)

---

## 系统架构

### 推理流水线

```
用户选视频 → POST /api/sessions
              ↓
后端创建 Session + asyncio.Task
              ↓
   ┌──────────────────────────────┐
   │ InferencePipeline.run()      │  每帧 33ms (30fps)
   │                              │
   │  1. cv2 读一帧               │
   │  2. YOLO + MediaPipe 并行     │  两个独立 ThreadPoolExecutor
   │  3. 拼成 146 维特征向量        │  YOLO 4 类(5 维) + 双手 21 点(63 维) × 2
   │  4. 攒 48/72/96 帧滑窗         │  feat_queue
   │  5. LSTM 跑三次 + 取平均       │  multi_scale_vote
   │  6. 查 full softmax 表         │  expected_conf
   │  7. 状态机判定是否完成本步      │  SopStateMachine.update
   │  8. 推 WS: frame / state /    │
   │     step_complete / finished  │
   └──────────────────────────────┘
```

### 步骤完成判定（4 个 AND 条件）

每帧调 `SopStateMachine.update()`，4 个条件**全部满足**才判定完成、推进到下一步：

| 条件 | 阈值 | 出处 |
|---|---|---|
| **时间门** | 至少过去 `max(2.0s, 60% × CSV 时长)` | `core/state.py:159` |
| **LSTM 信心** | `expected_conf ≥ 0.20` | `api/sessions.py:42` |
| **连续命中** | 严格连续 4 帧 confidence ≥ 阈值 | `api/sessions.py:43` |
| **S1 额外规则** | 信心 ≥ 0.40 且 margin over sibling ≥ 0.05 | `core/actions.py:15-16` |

**`expected_conf` 的来源**：LSTM 输出 6 类 softmax 分布（`background`, `S1`~`S5`），状态机**直接查当前期望类别对应的概率**——不是 top-1 误判，也不会因为 expected 不在 top-3 而漏掉。

**CSV 时间门** 来自 `backend/app/data/full_timeline_10videos_template.csv`：

| Step | CSV 时长 | 60% 时间门 |
|---|---|---|
| S1 安装底座骨架 | 31s | 18.6s |
| S2 固定骨架镜面 | 13s | 7.8s |
| S3 安装右边螺丝 | 7s | 4.2s |
| S4 安装左边螺丝 | 12s | 7.2s |
| S5 安装完成检查 | 22s | 13.2s |

> **改时间门系数**：`core/state.py:159` 改 `0.6` → `0.5`（更早允许完成）或 `0.8`（更严）。
>
> **改 LSTM 阈值**：`api/sessions.py:42` 改 `lstm_conf=0.20` → 0.30（更严）或 0.15（更宽松）。重启后端生效。
>
> **改 `confirm_frames`**：`api/sessions.py:43` 改 `confirm_frames=4` → 6 或 8（更稳但步骤推进更慢）。

### LSTM 多尺度投票

`core/fusion.py:multi_scale_vote`：

```python
SOURCE_WINDOWS = [48, 72, 96]   # 帧数；视频 30fps 时分别对应 1.6s / 2.4s / 3.2s
```

每攒够一帧就跑：
1. 取最近 48 帧 → LSTM → 6 维概率
2. 取最近 72 帧 → LSTM → 6 维概率（如果够 72 帧）
3. 取最近 96 帧 → LSTM → 6 维概率（如果够 96 帧）
4. 三次结果**取平均**作为本帧的最终 softmax
5. **再叠一层平滑**：过去 96 帧里出现最多的类别 = top-1

效果：消除单帧的偶然判断、消除不同时间尺度的边界抖动。

### WebSocket 消息

后端 → 前端（5 类消息）：

| 消息 | 频率 | 字段 |
|---|---|---|
| `frame` | 节流 ~15fps | `data_b64`（JPEG q=70, max_w 960）+ `t_ms` + `seq` |
| `state` | 每帧 | `expected_idx`, `expected_show`, `confidence`, `hit_count`, `top3[]`, `steps[]` |
| `step_complete` | 仅完成时 | `step_idx`, `confidence`, `snapshot_url`, `done_time_beijing` |
| `step_started` | 仅开始时 | `step_idx`, `show` |
| `finished` | 仅结束时 | `completed`, `total` |

前端 → 后端：

| 消息 | 作用 |
|---|---|
| `hello` | 连接握手 / 20s 心跳 |
| `pause` / `resume` / `stop` | 暂停/继续/停止当前会话 |
| `set_params` | 运行时调参（lstm_conf 等） |

**背压策略**：`ConnectionManager` 100ms 发送超时；超时则丢 `frame` 帧（不影响状态消息），连续 10 次丢则主动 close 让前端重连。

### 前端实时数据流

```
WS frame/state 消息
    ↓ WsClient (自动重连, 指数退避 1s→15s)
    ↓ streamStore.pushFrame/pushState
    ↓ Vue reactivity
VideoStreamPlayer    CurrentStepPanel    Top3Panel    SopStepCards
    ↓                    ↓                  ↓           ↓
<img :src=...>      SVG 圆环 + Hits    进度条       LED 卡片
                    + 强制完成按钮                   + 截图缩略图

WS step_complete
    ↓ logStore.record
ExecutionLogPanel (可点击截图放大)
```

**重要状态同步机制**：`DashboardView.vue` 每 1.5s 轮询 `GET /api/sessions/{id}`，确保后端 `finished` 状态及时反映到前端。**仅在 session running 时轮询**，避免冗余请求。

---

## REST API 速查

| Method | Path | 用途 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| GET | `/api/videos` | 列出 `data/sample_videos/` 下的视频 |
| POST | `/api/videos/upload` | 上传视频到 `storage/uploads/` |
| POST | `/api/sessions` | 创建会话（返回 session_id） |
| GET | `/api/sessions` | 列出所有会话 |
| GET | `/api/sessions/{id}` | 会话状态快照 |
| POST | `/api/sessions/{id}/start` | 启动推理 |
| POST | `/api/sessions/{id}/pause` | 暂停 |
| POST | `/api/sessions/{id}/resume` | 继续 |
| POST | `/api/sessions/{id}/stop` | 停止 |
| POST | `/api/sessions/{id}/skip-step` | 强制完成当前步骤 |
| GET | `/api/sessions/{id}/log` | 下载 zip（events.csv + result.json + 截图） |
| GET | `/api/sessions/{id}/snapshots/{idx}` | 某步的截图 |
| GET | `/api/config` | 当前运行参数 |
| PATCH | `/api/config` | 改运行参数 |
| WS | `/ws/session/{id}` | 实时消息流 |

详细字段说明：访问 http://localhost:8000/docs

---

## 关键参数与调优

| 参数 | 当前默认值 | 出处 | 说明 |
|---|---|---|---|
| `yolo_conf` | 0.30 | `api/config.py:13` | YOLO 检测框置信度阈值 |
| `lstm_conf` | 0.20 | `api/config.py:14` | LSTM 步骤完成门槛 |
| `confirm_frames` | 4 | `api/config.py:15` | 连续命中多少帧算完成 |
| `target_fps` | 15 | `.env` | WebSocket 帧推送频率 |
| `STEP_MIN_STAGE_SEC` | 2.0 | `core/actions.py:24` | 时间门绝对下限 |
| CSV 时间门系数 | 0.6 (60%) | `core/state.py:159` | 步骤最小占比 |
| `S1_SWITCH_MARGIN` | 0.05 | `core/actions.py:15` | S1 信心必须比 sibling 高这么多 |
| `S1_SWITCH_MIN_CONF` | 0.40 | `core/actions.py:16` | S1 信心绝对下限 |

**想提高准确率**（牺牲速度）：
- `lstm_conf` → 0.30
- `confirm_frames` → 6
- CSV 系数 → 0.7

**想看演示**（更宽松）：
- `lstm_conf` → 0.15
- `confirm_frames` → 3
- CSV 系数 → 0.5

---

## 添加新视频

LSTM 只用 1 个视频（`mirror_demo_01.mp4`）训练过，**泛化能力有限**。要加新视频：

1. **拍/收集视频** → 存到 `backend/data/sample_videos/<your_video>.mp4`
2. **手工标注时间线** → 打开 `backend/app/data/full_timeline_10videos_template.csv`，末尾追加 5 行：
   ```csv
   your_video.mp4,1,32,S1,assemble,base_frame_joint,,base_frame_done,1,,第一步：安装底座与骨架连接处
   your_video.mp4,33,46,S2,fix,frame_mirror,,frame_mirror_fix_done,1,,第二步：固定骨架与镜面
   your_video.mp4,47,54,S3,screw,right_screw,,right_screw_done,1,,第三步：安装右边螺丝
   your_video.mp4,55,67,S4,screw,left_screw,,left_screw_done,1,,第四步：安装左边螺丝
   your_video.mp4,68,90,S5,check,final_check,,final_check_done,1,,第五步：安装完成检查
   ```
   `start_sec`/`end_sec` 用秒为单位，**根据实际视频内容手填**（用播放器看，按 `S` 键打点）。
3. **重启后端** → 选新视频 → 跑。

> 想让 LSTM 在新视频上更准，需要重训。参考 `legacy/train_lstm_action.py` + `legacy/train_yolo_mirror.py`。重训建议至少 5-10 个不同工人/角度的标注视频。

---

## 验证清单

### 后端冒烟

```bash
curl http://localhost:8000/api/health
# {"ok": true, "device": "cuda:0", "model_dir": "..."}

curl http://localhost:8000/api/videos
# [{"id": "sample::mirror_demo_01.mp4", ...}]

curl http://localhost:8000/api/config
# {"yolo_conf": 0.3, "lstm_conf": 0.2, "confirm_frames": 4, ...}
```

### 前端 TypeScript 检查

```bash
cd frontend
npm run typecheck
```

### 端到端

参见「跑通端到端」一节。

---

## 故障排查

| 现象 | 解决 |
|---|---|
| `uvicorn` 报 `ModuleNotFoundError: mediapipe` | `pip install mediapipe==0.10.14`；确认 Python ≤ 3.11 |
| `model_bundle load failed: file not found` | 确认 `backend/models/yolo/weights/best.pt` 与 `backend/models/lstm/best_lstm_fine.pt` 存在（用 git-lfs 拉取） |
| 前端 `npm` 找不到（Windows） | Node.js 安装时勾选 "Add to PATH"；或 Git Bash 里用绝对路径启动 vite |
| 前端 `WebSocket connection failed` | 确认后端已启动 `:8000`；Vite 代理 `ws://localhost:8000` |
| 中文方框 / 乱码 | 后端 `utils/draw.py` 中 `_candidate_font_paths` 找不到中文字体；Windows 上 `C:/Windows/Fonts/msyh.ttc` 应存在 |
| 帧率低 / 卡顿 | 把 `.env` 里 `TARGET_FPS=10`，或 `MAX_FRAME_WIDTH=640`；CPU 推理时显著慢 |
| `ImportError: libgl.so.1` | `apt install libgl1` (Linux) |
| MediaPipe `_graph is None` | 这是 singleton 资源；本项目已不关闭 MediaPipe 实例，若仍出现，重启后端 |
| 步骤推进过快 / 过慢 | 调 `core/state.py:159` 的 0.6 系数；或 `api/sessions.py:42-43` 的 `lstm_conf` / `confirm_frames` |
| 视频播完不自动 finished | 1.5s 内会自更新（轮询），如未更新检查后端 `GET /api/sessions/{id}` 是否返回 `status: finished` |
| 切换路由无反应 | 浏览器 Console 看 Vue warn；常见是 WsClient 状态 slot 被覆盖，刷新页面 |

---

## 与原版相比

| 维度 | 原版 (PyQt5) | 重构后 (Web) |
|---|---|---|
| 远程访问 | ✗ 仅本机 | ✓ 浏览器访问，平板/大屏通用 |
| 路径配置 | 硬编码 `F:/aisop` | `.env` + `pydantic-settings` |
| UI 风格 | Qt 默认 + 蓝色 QSS | 工业深蓝 + LED 状态 + 环形进度 |
| 状态保存 | 截图 + CSV 在本地 | 同上 + 可通过 HTTP 下载 zip |
| 二次开发 | 改 Python/Qt 强耦合 | 后端纯 Python async，前端 Vue 解耦 |
| AI 模型调用 | 同步 QThread | 异步 + 线程池，可水平扩展 |
| 推理硬件 | CPU 为主 | GPU/CPU 自动检测（CUDA 12.1） |
| 完成判定 | 简单 hit 计数 | CSV 时间门 + LSTM 信心 + 连续帧确认 + S1 边界 |
| YOLO/MediaPipe | 串行 | 双线程池并行 |

---

## 许可

本仓库遵循原项目许可证。
