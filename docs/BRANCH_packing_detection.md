# 分支 `feat/packing-detection` 说明

## 这是什么

在浏览器中实时做**包装箱内配件/动作完整性检测**：摄像头拍到装配工位 → YOLO 实时识别 → 屏幕叠加检测框 + 每步完成度。

核心技术与 `main` 分支不同：
- **只用 YOLO**，**不加载 MediaPipe、不加载 LSTM**
- 支持**多个产品配方 (Recipe)**，每个配方绑定自己的 YOLO 模型
- SOP 步骤是**依赖图 (DAG)** 而非固定 5 步线性顺序
- 提供**模型训练入口**（前端 `/training` 页 + 后端 `/api/train` 异步任务）

## 数据模型

### Recipe JSON

存放在 `backend/storage/recipes/{id}.json`：

```json
{
  "id": "330",
  "name": "产品 330 (mobile_sar)",
  "model_path": "C:\\claudecode\\AI-SOP\\backend\\models\\yolo\\recipes\\330\\weights\\best.pt",
  "data_yaml": "C:\\claudecode\\AI-SOP\\backend\\storage\\datasets\\330\\data.yaml",
  "classes": ["取料", "放置", "撕膜", "取料2", "贴合", "翻转"],
  "steps": [
    {
      "id": "s1",
      "name": "取料",
      "target_class": "取料",
      "prerequisites": [],
      "min_duration_sec": 2.0,
      "yolo_conf_threshold": 0.25
    },
    {
      "id": "s2",
      "name": "放置",
      "target_class": "放置",
      "prerequisites": ["s1"],
      "min_duration_sec": 3.0,
      "yolo_conf_threshold": 0.25
    }
  ],
  "created_at": "2026-06-19T10:00:00",
  "updated_at": "2026-06-19T10:00:00"
}
```

- `prerequisites: []` = 无前置，可与任何步骤并行开始
- `prerequisites: ["s1","s2"]` = s1 **和** s2 都完成后才激活
- 多个 step 共享前置 → 前置一完成它们**同时**激活

API 创建时会自动校验 DAG：
- 拒绝自引用
- 拒绝引用不存在的 step id
- 拒绝成环（拓扑排序检测）

### 安全沙箱

`data_yaml` 路径**必须**在 `backend/storage/datasets/` 下——否则拒绝。防目录穿越。

## 后端新增

### 文件

| 路径 | 用途 |
|---|---|
| `backend/app/core/recipe.py` | Recipe 数据层（JSON 持久化 + DAG 校验） |
| `backend/app/core/model_cache.py` | 多 YOLO LRU 缓存（默认 2 槽） |
| `backend/app/core/state.py` | **追加** `PackingStateMachine`（保留原 `SopStateMachine`） |
| `backend/app/core/pipeline.py` | 加 `mode` 参数 + `_run_packing` 路径 |
| `backend/app/api/recipes.py` | `/api/recipes` CRUD + `/api/recipes/{id}/classes` |
| `backend/app/api/train.py` | `/api/train` 异步训练管理 |
| `backend/scripts/train_yolo_packing.py` | CLI 训练脚本（`python -m backend.scripts.train_yolo_packing`） |
| `backend/app/main.py` | lifespan 初始化 `yolo_cache` + 注册路由 |
| `backend/app/api/sessions.py` | `create_session` 接受 `mode` + `recipe_id` |
| `backend/app/core/config.py` | 4 个新 settings：`recipes_dir` / `train_jobs_dir` / `datasets_dir` / `yolo_recipes_dir` / `recipe_cache_size` |
| `backend/.env.example` | 对应 env 变量（可选） |

### 新 API 端点

```
GET    /api/recipes                       列出所有 recipe
POST   /api/recipes                       创建
GET    /api/recipes/{id}                  详情
PATCH  /api/recipes/{id}                  更新
DELETE /api/recipes/{id}                  删除
GET    /api/recipes/{id}/classes          返回 YOLO 类目 + 加载状态

POST   /api/train                          启动训练 → 返回 {job_id}
GET    /api/train?recipe_id={id}           列出某 recipe 的训练任务
GET    /api/train/{job_id}                 job 状态 + 日志尾部
POST   /api/train/{job_id}/cancel          取消

POST   /api/sessions                       新增 mode + recipe_id 字段
```

## 前端新增

### 路由

| 路径 | 组件 | 用途 |
|---|---|---|
| `/recipes` | `RecipesView.vue` | 配方列表（卡片表格） |
| `/recipes/new` | `RecipeEditView.vue` | 新建配方（DAG 编辑器） |
| `/recipes/:id` | `RecipeEditView.vue` | 编辑配方 |
| `/training` | `TrainingView.vue` | 训练列表（按 recipe 分组） |
| `/training/:jobId` | `TrainingJobView.vue` | 训练详情（实时日志轮询） |

### `AppHeader.vue` 新增导航

新增「配方管理」+「模型训练」两个入口。

### `ActionToolbar.vue`

顶部新增**配方选择器**：
- 选了配方 → `selectVideo` 会带 `{ mode: 'packing', recipeId }` 创建 session
- 不选 → 创建传统 SOP session

## 训练流程

### 准备数据（用 M-Train）

1. 用 M-Train 标注产品图片，导出 YOLO 格式
2. 把 `data.yaml` + `train/images` + `train/labels` 放到 `backend/storage/datasets/<recipe_id>/`
3. data.yaml 至少包含 `names: {0: "类别1", 1: "类别2", ...}`

### 创建配方

**方式 A：前端 GUI**
1. 浏览器 `/recipes/new`
2. 输入 ID、名称、`data_yaml` 路径
3. 添加 SOP 步骤（每步指定 target_class / prerequisites / min_duration_sec / yolo_conf_threshold）
4. 保存

**方式 B：手动写 JSON**
```bash
# 编辑 backend/storage/recipes/330.json
# 后端下次启动时自动加载
```

### 训练

**方式 A：前端**
1. 浏览器 `/training`
2. 找到 recipe，点击「开始训练」
3. 跳转到 `/training/{job_id}` 看实时日志

**方式 B：CLI**
```bash
cd backend
.venv/Scripts/python.exe -m backend.scripts.train_yolo_packing \
    --recipe-id 330 \
    --data backend/storage/datasets/330/data.yaml \
    --epochs 80 --imgsz 960 --batch 8
```

训练产物：
```
backend/models/yolo/recipes/330/weights/best.pt   ← 推理时使用
backend/models/yolo/recipes/330/weights/last.pt
backend/models/yolo/recipes/330/done.flag        ← 触发 model_cache 失效
```

训练期间会写到日志：
```
backend/storage/train_jobs/{job_id}.log
```

### 启动推理

1. 浏览器回 `/`（Dashboard）
2. 顶部「配方」下拉选刚训练好的 recipe
3. 选视频 + 点开始识别
4. 视频流出现 YOLO 框，右侧卡片按 prerequisites DAG 推进

## DAG 状态机判定（4 个 AND 条件）

每帧调 `PackingStateMachine.update()`，4 个条件全满足才完成一步：

1. **前置全完成** —— 该 step 在 `prerequisites` 里的所有其他 step 都 `done`
2. **时间门** —— `wall_t - step.started_at ≥ step.min_duration_sec`
3. **连续命中** —— 严格连续 N 帧（默认 N=4）有检测
4. **YOLO 信心** —— 该帧最大匹配的 YOLO `conf ≥ step.yolo_conf_threshold`

## 合并回 main 的安全检查

```bash
# 1. 确认 main 分支的 sop 路径未被破坏
git diff main..feat/packing-detection \
    -- backend/app/core/features.py \
    -- backend/app/core/fusion.py \
    -- backend/app/utils/draw.py
# 期望：完全为空（这三个文件在 packing 分支上未改动）

# 2. 合并
git checkout main
git merge feat/packing-detection
# 预期：干净 fast-forward 或简单 3-way merge
```

合并后：
- `SopStateMachine` 在 main 上仍可用（recipe 分支没动它）
- `PackingStateMachine` 是新增，向后兼容
- `mode='sop'` 路径走原 `SopStateMachine`（默认值），main 上原 5 步流水线不破坏
- `mode='packing'` 路径走新的 YOLO-only 流水线 + DAG 状态机

## 限制

- 一个 GPU 默认 2 个 YOLO 模型常驻；可通过 `RECIPE_CACHE_SIZE=4` 调整
- 训练 job 没有 cancel 中断训练代码的硬限制（kill -9 即可）
- DAG 编辑**不自动迁移**：删除一个 step 时如果有别的 step 引用它，需要先改引用

## 文件清单（这次改动）

```
新增：
  backend/app/core/recipe.py
  backend/app/core/model_cache.py
  backend/app/api/recipes.py
  backend/app/api/train.py
  backend/scripts/__init__.py
  backend/scripts/train_yolo_packing.py
  frontend/src/views/RecipesView.vue
  frontend/src/views/RecipeEditView.vue
  frontend/src/views/TrainingView.vue
  frontend/src/views/TrainingJobView.vue
  frontend/src/stores/recipeStore.ts
  docs/BRANCH_packing_detection.md

修改：
  backend/app/core/state.py            # 追加 PackingStateMachine（不删 SopStateMachine）
  backend/app/core/config.py           # 4 个新 settings
  backend/.env.example                  # env 变量注释
  backend/app/core/pipeline.py         # mode + recipe + _run_packing
  backend/app/main.py                   # yolo_cache lifespan
  backend/app/api/sessions.py           # mode + recipe_id 透传
  backend/app/schemas/__init__.py       # Recipe* / Train* + recipe_id
  frontend/src/router/index.ts          # 4 个新路由
  frontend/src/api/rest.ts              # recipes/train 客户端
  frontend/src/stores/sessionStore.ts   # createSession 接受 opts
  frontend/src/components/AppHeader.vue # 2 个 nav 入口
  frontend/src/components/ActionToolbar.vue # 配方选择器
```