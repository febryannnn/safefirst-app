import type { DetectionResult, Health, Job } from "./types";

export const mockHealth: Health = {
  status: "ok", detector: "rfdetr-medium", conf: 0.25, required_ppe: ["helmet", "vest"],
  vlm: { enabled: true, sample_fps: 1.7, min_worker_px: 70 },
  limits: { max_upload_mb: 100, max_duration_s: 60 },
};

export function mockResult(id: string, type: "image" | "video"): DetectionResult {
  const video = type === "video";
  return {
    job_id: id,
    media: { type, width: 1280, height: 720, annotated_url: "", ...(video ? { fps: 25, frames: 750, duration_s: 30 } : {}) },
    workers: [
      { worker_id: 1, first_frame: 0, last_frame: 740, ppe: { helmet: true, vest: true, gloves: null, goggles: null }, missing: [], status: "patuh", vlm_status: "patuh", vlm_rule_ids: [] },
      { worker_id: 2, first_frame: 12, last_frame: 640, ppe: { helmet: true, vest: false, gloves: true, goggles: null }, missing: ["vest"], status: "tidak_patuh", vlm_status: "tidak_patuh", vlm_rule_ids: ["#31"] },
      { worker_id: 3, first_frame: 300, last_frame: 304, ppe: { helmet: false, vest: true, gloves: null, goggles: null }, missing: [], status: "tidak_pasti", vlm_status: "tidak_pasti", vlm_rule_ids: [] },
    ],
    timeline: video
      ? [{ frame: 120, t: 4.8, worker_id: 2, event: "vest_missing" }, { frame: 160, t: 6.4, worker_id: 2, event: "#31", source: "vlm", evidence: "No harness while working at height" },
         { frame: 410, t: 16.4, worker_id: 1, event: "helmet_missing" }]
      : [],
    vlm: {
      status: "tidak_patuh", scenes: ["S1", "S2"], send_to_supervisor: true, error: null, model: "Qwen2.5-VL-7B", min_worker_px: 70,
      rules: { "#31": "Workers at height must wear a safety harness connected to an anchor point." },
      windows: [
        { frame: 160, t: 6.4, status: "tidak_patuh", scenes: ["S1", "S2"], send_to_supervisor: false, rule_ids: ["#31"], frame_violations: [],
          violations: [{ rule_id: "#31", worker_id: 2, source: "harness", evidence: "No harness while working at height" }],
          workers: [
            { worker_id: 1, status: "patuh", missing: [], rule_ids: [], scenes: ["S1"] },
            { worker_id: 2, status: "tidak_patuh", missing: [], rule_ids: ["#31"], scenes: ["S1", "S2"] },
          ] },
        { frame: 235, t: 9.4, status: "tidak_pasti", scenes: ["S1", "S2"], send_to_supervisor: true, rule_ids: [], frame_violations: [], violations: [],
          workers: [{ worker_id: 3, status: "tidak_pasti", missing: [], rule_ids: [], scenes: ["S1"] }] },
      ],
    },
    model: { detector: "rfdetr-medium", tracker: "bytetrack" },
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
