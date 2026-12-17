// Sesuai README_DEPLOYMENT.md bagian 8 (ditambah field yang benar-benar dikirim backend).
export type PPEName = "helmet" | "vest" | "gloves" | "goggles";
export type WorkerStatus = "patuh" | "tidak_patuh" | "tidak_pasti";
export type ModelId = "rfdetr" | "yolo";

export interface Worker {
  worker_id: number;
  first_frame: number;
  last_frame: number;
  ppe: Record<PPEName, boolean | null>;
  missing: PPEName[];
  status: WorkerStatus;
  crop_url?: string;
  // Optional scene-aware VLM check (only when the job was started with use_vlm).
  vlm_status?: WorkerStatus;
  vlm_rule_ids?: string[];
}
export interface TimelineEvent {
  frame: number; t: number; worker_id: number; event: string; crop_url?: string;
  source?: "vlm"; evidence?: string; // VLM events: `event` is a rule id such as "#19"
}
export type AreaCode = "S1" | "S2" | "S3" | "S4";
export interface VlmViolation { rule_id: string; worker_id: number | null; source: string; evidence: string }
export interface VlmWindow {
  frame: number; t: number; status: WorkerStatus; scenes: AreaCode[]; send_to_supervisor: boolean;
  rule_ids: string[]; violations: VlmViolation[]; frame_violations: string[];
  workers: { worker_id: number; status: WorkerStatus; missing: PPEName[]; rule_ids: string[]; scenes: AreaCode[] }[];
}
export interface VlmResult {
  status: WorkerStatus | null; // null: no window was decided (e.g. a very short video) or the VLM failed
  scenes: AreaCode[]; send_to_supervisor: boolean; windows: VlmWindow[];
  rules?: Record<string, string>; model?: string; min_worker_px?: number; error?: string | null;
}
export interface DetectionResult {
  job_id: string;
  media: {
    type: "image" | "video"; width: number; height: number; annotated_url: string;
    fps?: number; frames?: number; duration_s?: number;
  };
  workers: Worker[];
  timeline: TimelineEvent[];
  model: { detector: string; tracker: string };
  required_ppe: PPEName[];
  processing_s: number;
  vlm?: VlmResult | null;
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
  models?: { id: ModelId; label: string }[];
  vlm?: { enabled: boolean; sample_fps: number; min_worker_px: number };
}
