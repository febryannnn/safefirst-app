<div align="center">

# SafeFirst

**PPE compliance monitoring for construction sites, from CCTV photos and video.**

Upload footage, choose the required protective equipment, and get a report for every worker on camera.

![Next.js](https://img.shields.io/badge/Next.js_16-000000?logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React_19-20232A?logo=react&logoColor=61DAFB)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS_4-06B6D4?logo=tailwindcss&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?logo=pytorch&logoColor=white)
![Modal](https://img.shields.io/badge/Modal-7FEE64?logo=modal&logoColor=black)

<img src="docs/screenshots/home.png" alt="SafeFirst home page" width="100%">

</div>

---

## Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Pipeline](#pipeline)
- [Models](#models)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Getting started](#getting-started)
- [API](#api)
- [VLM branch (optional)](#vlm-branch-optional)
- [Configuration](#configuration)
- [Limitations](#limitations)

## Features

- **Photo and video input.** In videos, each worker is tracked across frames with ByteTrack.
- **Selectable detector.** Run the analysis with RF-DETR Medium or YOLO26 Medium.
- **Selectable rules.** Require any combination of helmet, vest, gloves and goggles.
- **Per-worker report.** Click a worker to see what was checked, what is missing and a cropped photo of that person.
- **Violation timeline.** For videos, jump straight to the second a violation was detected.

## Screenshots

### Upload and configure

Choose a photo or video, a detection model and the PPE that is required.

<img src="docs/screenshots/analyze.png" alt="Analyze page with a construction photo selected, model picker and PPE checkboxes" width="100%">

### Analysis result

Annotated footage, a compliance summary and the status of every detected worker.

<img src="docs/screenshots/result.png" alt="Result page showing four workers, two compliant and two missing a vest" width="100%">

### Per-worker report

Each worker opens into a report with the violations and a crop from the original frame.

<img src="docs/screenshots/worker-report.png" alt="Report for Worker 2: helmet present, vest not detected, with a cropped photo" width="100%">

## Pipeline

<img src="docs/pipeline.webp" alt="SafeFirst pipeline: a PPE detection branch and a scene-aware VLM rule branch feeding a compliance decision" width="100%">

The system is designed as two branches that meet in a decision stage:

1. **PPE detection branch.** A fine-tuned detector finds workers and PPE, then each PPE box is assigned to one worker by body region (head, eyes, torso, hands). The output is a PPE set per worker.
2. **Scene-aware rule branch.** A frozen VLM (Qwen2.5-VL-7B) recognizes the scene, retrieves the safety rules relevant to it from a knowledge base, and judges the footage against them.
3. **Decision.** A deterministic check compares the required PPE with each worker's detected PPE. Uncertain cases are escalated.

### Implementation status

| Component | Status |
|---|---|
| PPE detector (RF-DETR Medium, YOLO26 Medium) | ✅ In this repository |
| PPE to worker association | ✅ In this repository |
| Person NMS, ByteTrack tracking, temporal smoothing (video) | ✅ In this repository |
| Deterministic PPE check | ✅ In this repository, with required PPE selected by the user |
| Web app and per-worker report | ✅ In this repository |
| VLM scene recognizer and rule knowledge base | 🧪 In this repository, opt-in (`VLM_ENABLED=1`), see [VLM branch](#vlm-branch-optional) |
| VLM safety judge and uncertain-case re-check | 🧪 In this repository, opt-in, see [VLM branch](#vlm-branch-optional) |

> The diagram shows YOLO11 as the reference detector. The current app runs RF-DETR Medium and YOLO26 Medium, which fill the same role.

## Models

Weights are in [`models/`](models) and stored with Git LFS. All three predict the same five classes: `person`, `helmet`, `vest`, `gloves`, `goggles`.

| Model | File | Size | Training resolution | Used in the app |
|---|---|---:|---:|---|
| RF-DETR Medium | [`models/rfdetr.pt`](models/rfdetr.pt) | 135 MB | 704 px | ✅ `model=rfdetr` (default) |
| YOLO26 Medium | [`models/yolom26.pt`](models/yolom26.pt) | 44 MB | 1280 px | ✅ `model=yolo` |
| D-FINE | [`models/dfine.pt`](models/dfine.pt) | 78 MB | 640 px | ⏳ Weights available, not integrated yet |

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, shadcn/ui |
| Backend API | Python 3.11, FastAPI |
| Infrastructure | Modal (serverless, NVIDIA L4 GPU) |
| Detection | PyTorch, `rfdetr`, `ultralytics` |
| Tracking | ByteTrack via `trackers`, `supervision` |
| Image and video processing | OpenCV, FFmpeg |

## Project structure

```
.
├── frontend/            Next.js web app
│   ├── app/             pages: home, analyse, jobs/[id], docs
│   ├── components/      UI components
│   └── lib/             API client and types
├── backend/
│   ├── modal_app.py     Modal app: API + one GPU worker per detector (+ optional VLM worker)
│   ├── ppe/
│   │   ├── config.py    environment-driven settings
│   │   ├── pipeline.py  detection, NMS, tracking, association, rendering
│   │   └── vlm_samples.py  frame sampling for the VLM branch
│   ├── vlm_safety/      scene recognizer, rule KB, safety judge, decision, adapter
│   ├── configs/         rules_kb.yaml (16 rules, PPE per work area)
│   └── tests/           backend tests (fake detector + mock VLM, no GPU)
├── models/              model weights (Git LFS)
└── docs/                diagram and screenshots
```

## Getting started

### Prerequisites

- Node.js 20+
- Python 3.11+
- [Git LFS](https://git-lfs.com)
- A [Modal](https://modal.com) account

### 1. Clone the repository

```bash
git lfs install
git clone https://github.com/febryannnn/safefirst-app.git
cd safefirst-app
```

### 2. Upload the weights to Modal

```bash
pip install modal fastapi
modal setup
modal volume create ppe-weights
modal volume put ppe-weights models/rfdetr.pt /rfdetr.pt
modal volume put ppe-weights models/yolom26.pt /yolom26.pt
```

### 3. Deploy the backend

```bash
cd backend
DETECTOR_WEIGHTS=/weights/rfdetr.pt \
YOLO_WEIGHTS=/weights/yolom26.pt \
ALLOWED_ORIGINS=http://localhost:3000 \
modal deploy modal_app.py
```

Modal prints the API URL when the deploy finishes.

### 4. Run the frontend

```bash
cd frontend
npm install
cp .env.local.example .env.local
# set NEXT_PUBLIC_API_BASE_URL in .env.local to your Modal API URL
npm run dev
```

Open http://localhost:3000. To try the UI without a backend, set `NEXT_PUBLIC_USE_MOCK=true`.

## API

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Status, available models, upload limits |
| `POST` | `/api/detect/image` | Analyze an image, returns the result directly |
| `POST` | `/api/detect/video` | Analyze a video, returns a `job_id` |
| `GET` | `/api/jobs/{job_id}` | Job status, progress and result |
| `GET` | `/api/jobs/{job_id}/image` | Annotated image |
| `GET` | `/api/jobs/{job_id}/video` | Annotated video |
| `GET` | `/api/jobs/{job_id}/crops/{name}` | Cropped worker or violation photo |

Both `POST` endpoints accept `multipart/form-data`:

| Field | Required | Value |
|---|---|---|
| `file` | yes | Image or video file |
| `required_ppe` | no | Comma-separated: `helmet`, `vest`, `gloves`, `goggles` |
| `model` | no | `rfdetr` (default) or `yolo` |
| `use_vlm` | no | `true` adds the scene-aware VLM check (needs a server deployed with `VLM_ENABLED=1`) |

```bash
curl -F file=@site.jpg -F required_ppe=helmet,vest -F model=yolo \
  "$API_URL/api/detect/image"
```

## VLM branch (optional)

When enabled, a frozen Qwen2.5-VL-7B (prompt-only, no fine-tuning) recognizes the work area (S1 general, S2 height, S3 lifting, S4 hot work), selects the matching rules from the knowledge base and judges the footage. It runs in its own Modal GPU class (`VlmWorker`), after the detector finishes, so the detector containers stay light.

```bash
cd backend
VLM_ENABLED=1 modal run modal_app.py::download_vlm   # once: download the weights (~16 GB) to a Volume
VLM_ENABLED=1 modal deploy modal_app.py
curl -F file=@site.mp4 -F model=yolo -F use_vlm=true "$API_URL/api/detect/video"
```

How it uses the video:

- Not every frame goes to the VLM. The detector and ByteTrack run at `PROCESS_FPS` (12), the VLM only receives about `VLM_SAMPLE_FPS` (1.7) frames per second, and every 3 sampled frames make one decision (a window of about 1.8 s).
- All four PPE classes are associated to workers for the VLM, whatever PPE the user selected, because the required PPE follows the work area. The per-worker PPE result of the app itself is unchanged.
- Worker ids are the app ids (ByteTrack id + 1).
- A worker shorter than `VLM_MIN_WORKER_PX` (70 px) is marked uncertain by the VLM. The app keeps its own `MIN_PERSON_H` (40 px) for its status.
- A VLM failure does not fail the job: the detector result is returned with `vlm.error` set.

The result gets an optional `vlm` field and extra worker fields (the existing fields do not change):

```jsonc
"vlm": {
  "status": "tidak_patuh",            // patuh | tidak_patuh | tidak_pasti | null (no window decided)
  "scenes": ["S1", "S2"], "send_to_supervisor": false, "error": null,
  "rules": { "#16": "…" },            // rule id -> text
  "windows": [{ "frame": 40, "t": 1.6, "status": "patuh", "scenes": ["S1"], "rule_ids": [],
                "violations": [{ "rule_id": "#19", "worker_id": 2, "source": "frames", "evidence": "…" }],
                "workers": [{ "worker_id": 2, "status": "tidak_patuh", "missing": [], "rule_ids": ["#19"], "scenes": ["S1"] }] }]
},
"workers": [{ "worker_id": 2, "vlm_status": "tidak_patuh", "vlm_rule_ids": ["#19"] }],
"timeline": [{ "frame": 40, "t": 1.6, "worker_id": 2, "event": "#19", "source": "vlm", "evidence": "…" }]
```

Run the backend tests (no GPU, uses a fake detector and a mock VLM): `cd backend && python -m pytest tests -q`.

## Configuration

Backend settings are environment variables, read at deploy time.

| Variable | Default | Description |
|---|---|---|
| `DETECTOR_WEIGHTS` | `/weights/rfdetr_medium_ep14.ckpt` | RF-DETR weights path in the Modal volume |
| `YOLO_WEIGHTS` | `/weights/yolo26m_1280.pt` | YOLO weights path in the Modal volume |
| `CONF` | `0.25` | Detection confidence threshold |
| `PERSON_NMS_IOU` | `0.7` | IoU above which two person boxes are treated as one |
| `REQUIRED_PPE` | `helmet,vest` | PPE required when a request does not specify any |
| `PROCESS_FPS` | `12` | Frames per second analyzed in videos |
| `MAX_UPLOAD_MB` | `100` | Upload size limit |
| `MAX_DURATION_S` | `60` | Video length limit |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | CORS origins, comma-separated |
| `PPE_GPU` | `L4` | Modal GPU type |
| `VLM_ENABLED` | `0` | Set `1` at deploy to add the VLM worker and accept `use_vlm=true` |
| `VLM_GPU` | `L4` | Modal GPU type of the VLM worker (bf16 7B needs about 17 GB) |
| `VLM_BACKEND` | `hf` | `hf` (bf16), `hf4` (4-bit, less memory, slower) or `mock` (dry run) |
| `VLM_SAMPLE_FPS` | `1.7` | Frames per second sent to the VLM |
| `VLM_MIN_WORKER_PX` | `70` | Workers shorter than this are uncertain for the VLM |

## Limitations

- This is an academic prototype. Do not use it as the only basis for safety decisions.
- Accuracy has not been measured end to end on real CCTV footage.
- The VLM branch has been tested with a fake detector and a mock backend here; the Qwen weights on a Modal GPU have not been run through this app yet.
- ByteTrack has no re-identification. A worker who leaves the frame or is occluded for long can return with a new ID.
- Very small or distant workers are hard to detect.
- Person NMS can merge two people who overlap almost completely in crowded scenes.

---

<div align="center">

Final Project, Computer Vision (PCVK) · Institut Teknologi Sepuluh Nopember · Group 6

</div>
