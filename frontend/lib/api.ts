import type { Health, Job, ModelId, PPEName } from "./types";
import { mockHealth, mockJob } from "./mock";

export const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK === "true";
const API = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/$/, "");
// Upload straight from the browser to the backend (not through a Vercel route handler, ~4.5 MB limit).
const UPLOAD = (process.env.NEXT_PUBLIC_UPLOAD_URL || API).replace(/\/$/, "");

export const mediaUrl = (path: string) => (path.startsWith("http") ? path : `${API}${path}`);

export class ApiError extends Error {}

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try { msg = (await res.json()).detail ?? msg; } catch {}
    throw new ApiError(msg);
  }
  return res.json();
}

export async function getHealth(): Promise<Health> {
  if (USE_MOCK) return mockHealth;
  return json<Health>(await fetch(`${API}/api/health`, { cache: "no-store" }));
}

export async function getJob(id: string): Promise<Job> {
  if (USE_MOCK) return mockJob(id);
  return json<Job>(await fetch(`${API}/api/jobs/${id}`, { cache: "no-store" }));
}

/** Upload a file; resolves with the job_id. Upload progress via XHR. */
export function uploadMedia(file: File, kind: "image" | "video", ppe: PPEName[], model: ModelId, useVlm: boolean, onProgress: (p: number) => void): Promise<string> {
  if (USE_MOCK) {
    return new Promise((res) => {
      let p = 0;
      const iv = setInterval(() => {
        onProgress((p += 0.25));
        if (p >= 1) { clearInterval(iv); res(`mock-${kind}-${Date.now()}`); }
      }, 150);
    });
  }
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${UPLOAD}/api/detect/${kind}`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onerror = () => reject(new ApiError("Could not reach the server"));
    xhr.onload = () => {
      let body: { job_id?: string; detail?: string } = {};
      try { body = JSON.parse(xhr.responseText); } catch {}
      if (xhr.status >= 200 && xhr.status < 300 && body.job_id) resolve(body.job_id);
      else reject(new ApiError(body.detail ?? `Upload failed (${xhr.status})`));
    };
    const fd = new FormData();
    fd.append("file", file);
    fd.append("required_ppe", ppe.join(","));
    fd.append("model", model);
    if (useVlm) fd.append("use_vlm", "true");
    xhr.send(fd);
  });
}
