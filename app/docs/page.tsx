import type { Metadata } from "next";
import { CodeBlock } from "@/components/code-block";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Info } from "lucide-react";

export const metadata: Metadata = { title: "Docs · SafeFirst" };

const TOC = [
  ["start", "Quick start"], ["status", "Compliance status"], ["how", "How it works"],
  ["api", "API"], ["results", "Result format"], ["vlm", "VLM integration"], ["limits", "Limitations"],
] as const;

const ENDPOINTS = [
  ["GET", "/api/health", "Detector status, upload limits, and VLM status."],
  ["POST", "/api/detect/image", "Upload an image (multipart). The result is returned directly."],
  ["POST", "/api/detect/video", "Upload a video (multipart). Returns a job_id."],
  ["GET", "/api/jobs/{job_id}", "Job status (queued, running, done, failed) with the result."],
  ["GET", "/api/jobs/{job_id}/video", "Annotated video (H.264 mp4, seekable)."],
  ["GET", "/api/jobs/{job_id}/image", "Annotated image (JPEG)."],
];

function H2({ id, children }: { id: string; children: React.ReactNode }) {
  return <h2 id={id} className="mb-4 mt-16 text-3xl font-semibold tracking-tight first:mt-0">{children}</h2>;
}
const P = ({ children }: { children: React.ReactNode }) => <p className="mb-4 text-[17px] leading-relaxed text-muted-foreground">{children}</p>;

export default function Docs() {
  return (
    <div className="wrap pb-24 pt-14">
      <header className="max-w-2xl">
        <p className="mb-2 text-sm font-medium text-primary">Docs</p>
        <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">Using SafeFirst</h1>
        <p className="mt-3 text-lg text-muted-foreground">How to use the interface, what each status means, and the API reference for integrations.</p>
      </header>

      <div className="mt-14 grid gap-12 lg:grid-cols-[200px_1fr]">
        <aside className="hidden lg:block">
          <nav className="sticky top-24 space-y-1 text-sm">
            {TOC.map(([id, label]) => <a key={id} href={`#${id}`} className="block border-l-2 border-transparent px-3 py-1.5 text-muted-foreground transition-colors hover:border-primary hover:text-foreground">{label}</a>)}
          </nav>
        </aside>

        <article className="min-w-0 max-w-3xl">
          <H2 id="start">Quick start</H2>
          <ol className="mb-4 list-decimal space-y-2 pl-5 text-[17px] text-muted-foreground">
            <li>Open the <b className="text-foreground">Analyze</b> page and choose an image (JPG, PNG, WebP) or a video (MP4, MOV, WebM).</li>
            <li>Check the preview, then tick the PPE to detect: helmet, vest, gloves, goggles. Workers are always detected.</li>
            <li>Click <b className="text-foreground">Analyze PPE compliance</b>. Videos are processed in the background and the result page updates itself.</li>
          </ol>
          <P>Default limits: 100 MB per file and 60 seconds per video. The GPU server sleeps when idle, so the first request after a long pause can take a few minutes.</P>

          <H2 id="status">Compliance status</H2>
          <div className="mb-4 divide-y rounded-[20px] bg-card ring-1 ring-foreground/10">
            {[["Compliant", "bg-emerald-50 text-emerald-700 border-emerald-200", "Every PPE item you selected is detected on the worker."],
              ["Non-compliant", "bg-red-50 text-red-700 border-red-200", "At least one selected PPE item is not detected. The missing items are listed."],
              ["Uncertain", "bg-amber-50 text-amber-700 border-amber-200", "The worker is too small in the frame, or tracked too briefly in a video, for a reliable verdict."]].map(([n, c, d]) => (
              <div key={n} className="flex items-start gap-4 p-4"><Badge variant="outline" className={`mt-0.5 shrink-0 ${c}`}>{n}</Badge><p className="text-muted-foreground">{d}</p></div>
            ))}
          </div>
          <P>A “—” in the table means that PPE item was not selected, so it is not evaluated. Status is never color alone: each one has an icon and a label.</P>

          <H2 id="how">How it works</H2>
          <CodeBlock label="Processing flow">{`
Browser ── direct upload ──► API (Modal, CPU)
                                  │  store file, create job
                                  ▼
                            Worker GPU
                            1. resize long side ≤ 1280 px
                            2. RF-DETR Medium (896 px) or YOLO26m (1280 px) → 5 classes
                            3. ByteTrack on person boxes (video)
                            4. PPE ↔ worker matching + smoothing over frames
                                  │
                                  ▼
                            detector result available
                                  │
                                  ▼
                            VLM service (optional, fails soft)
`}</CodeBlock>
          <div className="mt-4" />
          <P>PPE is matched to workers by box overlap and body region: helmet and goggles on the upper part, vest on the torso. One PPE item counts for one worker only. Status is smoothed with a majority vote over the last few frames so it does not flicker.</P>

          <H2 id="api">API</H2>
          <P>Every endpoint lives under the backend base URL (<code className="rounded bg-muted px-1.5 py-0.5 text-sm text-foreground">NEXT_PUBLIC_API_BASE_URL</code>).</P>
          <div className="mb-6 divide-y rounded-[20px] bg-card ring-1 ring-foreground/10 text-sm">
            {ENDPOINTS.map(([m, path, d]) => (
              <div key={path} className="flex flex-col gap-1 p-4 sm:flex-row sm:items-baseline sm:gap-4">
                <Badge variant={m === "GET" ? "secondary" : "default"} className="w-14 justify-center">{m}</Badge>
                <code className="font-medium sm:w-60">{path}</code><span className="text-muted-foreground">{d}</span>
              </div>
            ))}
          </div>
          <CodeBlock label="Upload a video, choose PPE">{`
curl -F file=@site.mp4 -F required_ppe=helmet,vest \\
  $API/api/detect/video
# → {"job_id": "1a4b33eeac7f"}

curl $API/api/jobs/1a4b33eeac7f
# → {"status": "running", "progress": 0.42, ...}
`}</CodeBlock>
          <div className="mt-4" />
          <P><code className="rounded bg-muted px-1.5 py-0.5 text-sm text-foreground">required_ppe</code> takes one or more of <code className="text-foreground">helmet, vest, gloves, goggles</code>. If omitted, the server default is used. An empty or unknown value is rejected with 400. The optional <code className="text-foreground">model</code> field picks the detector: <code className="text-foreground">rfdetr</code> (default) or <code className="text-foreground">yolo</code>.</P>

          <H2 id="results">Result format</H2>
          <CodeBlock label="result (abridged)">{`
{
  "job_id": "1a4b33eeac7f",
  "media": {"type": "video", "fps": 25, "duration_s": 30, "annotated_url": "/api/jobs/…/video"},
  "workers": [{
    "worker_id": 2, "first_frame": 12, "last_frame": 640,
    "ppe": {"helmet": true, "vest": false, "gloves": null, "goggles": null},
    "missing": ["vest"], "status": "tidak_patuh"
  }],
  "timeline": [{"frame": 120, "t": 4.8, "worker_id": 2, "event": "vest_missing"}],
  "scene_violations": [],
  "vlm_status": "ok",
  "required_ppe": ["helmet", "vest"]
}
`}</CodeBlock>
          <div className="mt-4" />
          <P><code className="text-foreground">null</code> inside <code className="text-foreground">ppe</code> means that PPE item was not selected. <code className="text-foreground">vlm_status</code> is one of <code className="text-foreground">pending</code>, <code className="text-foreground">ok</code>, <code className="text-foreground">unavailable</code>, atau <code className="text-foreground">timeout</code>.</P>

          <H2 id="vlm">VLM integration</H2>
          <P>Scene analysis is called over HTTP on a separate service. A dummy service is connected for now; the real one only has to follow the same contract, then the backend is redeployed with <code className="rounded bg-muted px-1.5 py-0.5 text-sm text-foreground">VLM_MODE=remote</code> and <code className="rounded bg-muted px-1.5 py-0.5 text-sm text-foreground">VLM_BASE_URL</code>.</P>
          <CodeBlock label="VLM service contract">{`
POST {VLM_BASE_URL}/analyze        (Authorization: Bearer <key>, optional)
{
  "video_id": "abc123",
  "frames": [{"index": 120, "timestamp_s": 4.8, "image_b64": "..."}],
  "tracks": [{"worker_id": 3, "frame_index": 120, "bbox": [x1,y1,x2,y2],
              "ppe": {"helmet": true, "vest": false, "gloves": false, "goggles": false}}]
}
→ 200 {"violations": [{"rule_id": "...", "description": "...", "confidence": 0.82,
                       "frame_index": 120, "worker_ids": [3]}],
       "model": "...", "latency_ms": 2300}

GET {VLM_BASE_URL}/health → {"status": "ok"}
`}</CodeBlock>
          <div className="mt-4" />
          <P>If the VLM fails or is slow, the detector result is still delivered and the interface shows a warning. The VLM never changes the per-worker compliance status.</P>

          <H2 id="limits">Limitations</H2>
          <Alert className="mb-4"><Info /><AlertTitle>Academic prototype</AlertTitle>
            <AlertDescription>Accuracy has not been measured on real CCTV footage. Do not use it as the only basis for safety decisions.</AlertDescription></Alert>
          <ul className="list-disc space-y-2 pl-5 text-[17px] text-muted-foreground">
            <li>Training data comes from many sources with incomplete labels per source, so recall for workers, gloves and goggles can be lower.</li>
            <li>Very small workers in the frame (distant CCTV) are hard to detect and are marked “uncertain”.</li>
            <li>The adaptive image preprocessing used in training is not wired into inference yet; only resizing is applied.</li>
            <li>Results are kept temporarily (about 24 hours) and then deleted.</li>
          </ul>
        </article>
      </div>
    </div>
  );
}
