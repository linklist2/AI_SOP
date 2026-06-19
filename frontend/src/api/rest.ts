import axios, { type AxiosInstance, type AxiosResponse } from 'axios'
import { ElMessage } from 'element-plus'

// In dev, Vite proxies /api -> :8000; in prod, the same paths work
// from the same origin.
const http: AxiosInstance = axios.create({
  baseURL: '/api',
  timeout: 30000
})

http.interceptors.response.use(
  (r: AxiosResponse) => r,
  (err) => {
    const msg = err?.response?.data?.detail || err?.message || '请求失败'
    if (err?.response?.status !== 404) {
      ElMessage.error(typeof msg === 'string' ? msg : JSON.stringify(msg))
    }
    return Promise.reject(err)
  }
)

export interface VideoInfo {
  id: string
  name: string
  path: string
  size_bytes: number
}

export interface UploadResponse {
  id: string
  name: string
  path: string
  size_bytes: number
  duration_sec?: number
  fps?: number
}

export type SessionStatus = 'idle' | 'running' | 'paused' | 'finished' | 'error'

export interface SessionInfo {
  id: string
  video_id: string
  video_name: string
  status: SessionStatus
  started_at?: number
  finished_at?: number
  progress: number
  total: number
}

export interface ConfigPayload {
  yolo_conf: number
  lstm_conf: number
  confirm_frames: number
  target_fps: number
  show_boxes: boolean
  show_keypoints: boolean
  save_snapshots: boolean
  save_log: boolean
}

// ---------- packing-detection (feat/packing-detection) ---------- //

export interface RecipeStep {
  id: string
  name: string
  target_class: string
  prerequisites: string[]
  min_duration_sec: number
  yolo_conf_threshold: number
}

export interface RecipeInfo {
  id: string
  name: string
  model_path: string
  data_yaml: string
  classes: string[]
  steps: RecipeStep[]
  created_at: string
  updated_at: string
  model_exists: boolean
  step_count: number
}

export interface CreateRecipeRequest {
  id: string
  name: string
  data_yaml: string
  steps: RecipeStep[]
  model_path?: string
}

export interface UpdateRecipeRequest {
  name?: string
  steps?: RecipeStep[]
  data_yaml?: string
}

export interface RecipeClassesInfo {
  recipe_id: string
  model_path: string
  model_exists: boolean
  classes: string[]
  yolo_loaded: boolean
}

export interface TrainRequest {
  recipe_id: string
  epochs: number
  imgsz: number
  batch: number
}

export type TrainJobStatus = 'pending' | 'running' | 'finished' | 'error' | 'cancelled'

export interface TrainJobInfo {
  id: string
  recipe_id: string
  status: TrainJobStatus
  started_at: string | null
  finished_at: string | null
  log_tail: string
  epochs: number
  imgsz: number
  batch: number
  error_message: string | null
  model_updated: boolean
}

export const rest = {
  // ----- videos -----
  listVideos: () => http.get<VideoInfo[]>('/videos').then((r) => r.data),
  uploadVideo: (file: File, onProgress?: (p: number) => void) => {
    const fd = new FormData()
    fd.append('file', file)
    return http
      .post<UploadResponse>('/videos/upload', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (e) => {
          if (onProgress && e.total) onProgress(e.loaded / e.total)
        }
      })
      .then((r) => r.data)
  },

  // ----- sessions -----
  createSession: (videoId: string, videoPath: string, opts?: { mode?: 'sop' | 'packing'; recipeId?: string }) =>
    http
      .post<SessionInfo>('/sessions', {
        video_id: videoId,
        video_path: videoPath,
        mode: opts?.mode ?? 'sop',
        recipe_id: opts?.recipeId,
      })
      .then((r) => r.data),
  getSession: (id: string) => http.get<SessionInfo>(`/sessions/${id}`).then((r) => r.data),
  listSessions: () => http.get<SessionInfo[]>('/sessions').then((r) => r.data),
  startSession: (id: string) => http.post<SessionInfo>(`/sessions/${id}/start`).then((r) => r.data),
  pauseSession: (id: string) => http.post<SessionInfo>(`/sessions/${id}/pause`).then((r) => r.data),
  resumeSession: (id: string) => http.post<SessionInfo>(`/sessions/${id}/resume`).then((r) => r.data),
  stopSession: (id: string) => http.post<SessionInfo>(`/sessions/${id}/stop`).then((r) => r.data),
  skipStep: (id: string) => http.post<SessionInfo>(`/sessions/${id}/skip-step`).then((r) => r.data),
  downloadLogUrl: (id: string) => `/api/sessions/${id}/log`,
  snapshotUrl: (id: string, stepIdx: number) => `/api/sessions/${id}/snapshots/${stepIdx}`,

  // ----- config -----
  getConfig: () => http.get<ConfigPayload>('/config').then((r) => r.data),
  updateConfig: (payload: Partial<ConfigPayload>) =>
    http.patch<ConfigPayload>('/config', payload).then((r) => r.data),
  health: () => http.get('/health').then((r) => r.data),

  // ----- recipes (packing-detection) -----
  listRecipes: () => http.get<RecipeInfo[]>('/recipes').then((r) => r.data),
  getRecipe: (id: string) => http.get<RecipeInfo>(`/recipes/${id}`).then((r) => r.data),
  createRecipe: (req: CreateRecipeRequest) =>
    http.post<RecipeInfo>('/recipes', req).then((r) => r.data),
  updateRecipe: (id: string, req: UpdateRecipeRequest) =>
    http.patch<RecipeInfo>(`/recipes/${id}`, req).then((r) => r.data),
  deleteRecipe: (id: string) => http.delete(`/recipes/${id}`),
  recipeClasses: (id: string) =>
    http.get<RecipeClassesInfo>(`/recipes/${id}/classes`).then((r) => r.data),

  // ----- train (packing-detection) -----
  listTrainJobs: (recipeId?: string) =>
    http
      .get<TrainJobInfo[]>('/train', { params: recipeId ? { recipe_id: recipeId } : {} })
      .then((r) => r.data),
  startTrain: (req: TrainRequest) =>
    http.post<TrainJobInfo>('/train', req).then((r) => r.data),
  getTrainJob: (jobId: string) =>
    http.get<TrainJobInfo>(`/train/${jobId}`).then((r) => r.data),
  cancelTrain: (jobId: string) =>
    http.post<TrainJobInfo>(`/train/${jobId}/cancel`).then((r) => r.data),
}
