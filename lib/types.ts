// Sesuai README_DEPLOYMENT.md bagian 8 (ditambah field yang benar-benar dikirim backend).
export type PPEName = "helmet" | "vest" | "gloves" | "goggles";
export type WorkerStatus = "patuh" | "tidak_patuh" | "tidak_pasti";
export type ModelId = "rfdetr" | "yolo";
export type VlmStatus = "pending" | "ok" | "unavailable" | "timeout";

export interface Worker {
  worker_id: number;
  first_frame: number;
  last_frame: number;
  ppe: Record<PPEName, boolean | null>;
  missing: PPEName[];
  status: WorkerStatus;
  crop_url?: string;
}
export interface TimelineEvent { frame: number; t: number; worker_id: number; event: string; crop_url?: string }
export interface SceneViolation {
  rule_id: string; description: string; confidence: number; frame_index: number; worker_ids: number[];
}
export interface DetectionResult {
  job_id: string;
  media: {
    type: "image" | "video"; width: number; height: number; annotated_url: string;
    fps?: number; frames?: number; duration_s?: number;
  };
  workers: Worker[];
  timeline: TimelineEvent[];
  scene_violations: SceneViolation[];
  vlm_status: VlmStatus;
  vlm_detail?: string;
  model: { detector: string; tracker: string; vlm: string | null };
  required_ppe: PPEName[];
  processing_s: number;
}
export interface Job {
  job_id: string;
  status: "queued" | "running" | "done" | "failed";
  progress: number | null;
  result?: DetectionResult | null;
  error?: string | null;
}
export interface Health {
  status: string; detector: string; conf: number; required_ppe: PPEName[];
  limits: { max_upload_mb: number; max_duration_s: number };
  vlm_mode: string; vlm_status: string;
  models?: { id: ModelId; label: string }[];
}
