# SafeFirst

PPE compliance monitoring for construction sites. Upload a CCTV photo or video, choose which personal protective equipment is required, and get a report for every worker: who is compliant, what is missing, and a cropped photo as evidence.

![Workers on a construction site, each labeled compliant or missing a vest](frontend/public/photos/result-site.jpg)

Final Project, Computer Vision (PCVK), Institut Teknologi Sepuluh Nopember, Group 6.

## Features

- **Image and video input.** Videos are tracked with ByteTrack so each worker keeps an ID across frames.
- **Two detectors, selectable per analysis.** RF-DETR Medium or YOLO26 Medium.
- **Configurable rules.** Require any combination of helmet, vest, gloves and goggles.
- **Per-worker report.** Status, missing items and a crop of the worker. For videos, also the moment of each violation, clickable to jump there.
- **Annotated output.** Download-ready image or H.264 video with boxes and status labels.

## How it works

```mermaid
flowchart LR
    A[Photo or video] --> B[FastAPI on Modal]
    B --> C{Detector}
    C -->|rfdetr| D[RF-DETR Medium]
    C -->|yolo| E[YOLO26 Medium]
    D --> F[Person NMS]
    E --> F
    F --> G[ByteTrack<br/>video only]
    G --> H[PPE to worker<br/>association]
    H --> I[Temporal smoothing]
    I --> J[Per-worker report<br/>+ annotated media]
    J --> K[Next.js UI]
```

1. **Detection.** The detector predicts five classes: `person`, `helmet`, `vest`, `gloves`, `goggles`.
2. **Person NMS.** Near-identical person boxes (IoU > 0.7) are merged so one worker is not counted twice.
3. **Tracking.** For videos, sampled at about 12 fps, ByteTrack assigns an ID to each person.
4. **Association.** Each PPE box is matched to a worker by box overlap and body region (a helmet must be near the head, a vest on the torso).
5. **Smoothing.** In videos, PPE state is a majority vote over the last 9 processed frames.
6. **Verdict.** `patuh` (compliant), `tidak_patuh` (non-compliant) or `tidak_pasti` (uncertain: the worker is too small or tracked too briefly).

## Tech stack

| Part | Stack |
|---|---|
| Frontend | Next.js 16, React 19, Tailwind CSS 4, shadcn/ui |
| API | FastAPI on [Modal](https://modal.com) |
| Inference | PyTorch on NVIDIA L4, `rfdetr`, `ultralytics`, `supervision`, `trackers` |
| Video | OpenCV, FFmpeg |

## Project structure

```
.
├── frontend/            Next.js web app
│   ├── app/             pages: home, analyse, jobs/[id], docs
│   ├── components/
│   └── lib/             API client and types
├── backend/
│   ├── modal_app.py     Modal app: API + one GPU worker per detector
│   └── ppe/
│       ├── config.py    environment-driven settings
│       └── pipeline.py  detection, NMS, tracking, association, rendering
└── models/              weights, stored with Git LFS
    ├── rfdetr.pt        RF-DETR Medium
    ├── yolom26.pt       YOLO26 Medium
    └── dfine.pt         D-FINE (not wired into the app yet)
```

## Getting started

### Prerequisites

- Node.js 20+
- Python 3.11+
- A [Modal](https://modal.com) account
- [Git LFS](https://git-lfs.com) to download the weights

### 1. Clone

```bash
git lfs install
git clone https://github.com/febryannnn/safefirst-app.git
cd safefirst-app
```

### 2. Deploy the backend

```bash
pip install modal fastapi
modal setup

modal volume create ppe-weights
modal volume put ppe-weights models/rfdetr.pt /rfdetr.pt
modal volume put ppe-weights models/yolom26.pt /yolom26.pt

cd backend
DETECTOR_WEIGHTS=/weights/rfdetr.pt YOLO_WEIGHTS=/weights/yolom26.pt \
ALLOWED_ORIGINS=http://localhost:3000 \
modal deploy modal_app.py
```

Modal prints the API URL at the end of the deploy.

### 3. Run the frontend

```bash
cd frontend
npm install
cp .env.local.example .env.local   # set NEXT_PUBLIC_API_BASE_URL to the Modal URL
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

Both `POST` endpoints take `multipart/form-data`:

- `file`: the image or video
- `required_ppe` (optional): comma-separated, any of `helmet,vest,gloves,goggles`
- `model` (optional): `rfdetr` (default) or `yolo`

```bash
curl -F file=@site.jpg -F required_ppe=helmet,vest -F model=yolo \
  "$API_URL/api/detect/image"
```

## Configuration

Backend settings are read from environment variables at deploy time.

| Variable | Default | Description |
|---|---|---|
| `DETECTOR_WEIGHTS` | `/weights/rfdetr_medium_ep14.ckpt` | RF-DETR weights path in the volume |
| `YOLO_WEIGHTS` | `/weights/yolo26m_1280.pt` | YOLO weights path in the volume |
| `CONF` | `0.25` | Detection confidence threshold |
| `REQUIRED_PPE` | `helmet,vest` | PPE required when a request does not specify any |
| `PROCESS_FPS` | `12` | Frames per second analyzed in videos |
| `MAX_UPLOAD_MB` | `100` | Upload size limit |
| `MAX_DURATION_S` | `60` | Video length limit |
| `ALLOWED_ORIGINS` | localhost:3000 | CORS origins, comma-separated |
| `PPE_GPU` | `L4` | Modal GPU type |

## Limitations

- This is an academic prototype. Do not use it as the only basis for safety decisions.
- Accuracy has not been measured end to end on real CCTV footage.
- ByteTrack uses motion and box position only, without re-identification. A worker who leaves the frame or is occluded for long can come back with a new ID.
- Very small or distant workers are hard to detect.
- Person NMS can merge two people who overlap almost completely in crowded scenes.
- Uploaded results are temporary and deleted after about 24 hours.
