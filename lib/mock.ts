import type { DetectionResult, Health, Job } from "./types";

export const mockHealth: Health = {
  status: "ok", detector: "rfdetr-medium", conf: 0.25, required_ppe: ["helmet", "vest"],
  limits: { max_upload_mb: 100, max_duration_s: 60 }, vlm_mode: "mock", vlm_status: "ok",
};

export function mockResult(id: string, type: "image" | "video"): DetectionResult {
  const video = type === "video";
  return {
    job_id: id,
    media: { type, width: 1280, height: 720, annotated_url: "", ...(video ? { fps: 25, frames: 750, duration_s: 30 } : {}) },
    workers: [
      { worker_id: 1, first_frame: 0, last_frame: 740, ppe: { helmet: true, vest: true, gloves: null, goggles: null }, missing: [], status: "patuh" },
      { worker_id: 2, first_frame: 12, last_frame: 640, ppe: { helmet: true, vest: false, gloves: true, goggles: null }, missing: ["vest"], status: "tidak_patuh" },
      { worker_id: 3, first_frame: 300, last_frame: 304, ppe: { helmet: false, vest: true, gloves: null, goggles: null }, missing: [], status: "tidak_pasti" },
    ],
    timeline: video
      ? [{ frame: 120, t: 4.8, worker_id: 2, event: "vest_missing" }, { frame: 410, t: 16.4, worker_id: 1, event: "helmet_missing" }]
      : [],
    scene_violations: [
      { rule_id: "MOCK-R1", description: "[SAMPLE DATA] A worker is in the work area without complete PPE.", confidence: 0.8, frame_index: 120, worker_ids: [2] },
    ],
    vlm_status: "ok",
    model: { detector: "rfdetr-medium", tracker: "bytetrack", vlm: "mock-vlm" },
    required_ppe: ["helmet", "vest"],
    processing_s: 4.2,
  };
}

const started = new Map<string, number>();
export function mockJob(id: string): Job {
  const t0 = started.get(id) ?? Date.now();
  started.set(id, t0);
  const el = (Date.now() - t0) / 1000;
  const type = id.startsWith("mock-video") ? "video" : "image";
  if (el < 4) return { job_id: id, status: "running", progress: Math.min(0.95, el / 4) };
  return { job_id: id, status: "done", progress: 1, result: mockResult(id, type) };
}
