"""Backend PPE Compliance Monitoring di Modal.

  CPU  : FastAPI (`api`) -> upload, status job, sajian media
  GPU  : `Worker` (RF-DETR Medium) dan `YoloWorker` (YOLO26m), keduanya + ByteTrack; dimuat sekali per container

Deploy (dari folder backend/):
    modal volume put ppe-weights ../models/rfdetr.pt /rfdetr_medium_ep14.ckpt
    modal volume put ppe-weights ../models/yolom26.pt /yolo26m_1280.pt
    modal deploy modal_app.py
"""

import os
import re
import time
import uuid

import modal
from fastapi import FastAPI, File, Form, HTTPException, UploadFile  # noqa: E402 (dipakai di api(); fastapi ada di kedua image)

APP_NAME = "ppe-monitor"
GPU = os.environ.get("PPE_GPU", "L4")  # L4 ~ USD 0,80/jam; T4 lebih murah tapi lebih lambat

app = modal.App(APP_NAME)
weights_vol = modal.Volume.from_name("ppe-weights", create_if_missing=True)
jobs_vol = modal.Volume.from_name("ppe-jobs", create_if_missing=True)
jobs_state = modal.Dict.from_name("ppe-jobs-state", create_if_missing=True)

# Env diteruskan dari mesin deploy ke container.
_ENV_KEYS = ["CONF", "REQUIRED_PPE", "MAX_UPLOAD_MB", "MAX_DURATION_S", "ALLOWED_ORIGINS", "PROCESS_FPS",
             "DETECTOR_WEIGHTS", "YOLO_WEIGHTS", "YOLO_IMGSZ"]
cfg = modal.Secret.from_dict({k: os.environ[k] for k in _ENV_KEYS if k in os.environ} or {"_": "1"})

api_image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("fastapi[standard]", "httpx", "opencv-python-headless", "numpy")
    .add_local_python_source("ppe")
)
gpu_image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("ffmpeg", "libgl1", "libglib2.0-0")
    .pip_install("rfdetr==1.13.2", "supervision==0.33.4", "trackers==2.7.1", "opencv-python-headless", "httpx", "fastapi")
    .add_local_python_source("ppe")
)

yolo_image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("ffmpeg", "libgl1", "libglib2.0-0")
    .pip_install("ultralytics==8.4.239", "supervision==0.33.4", "trackers==2.7.1", "opencv-python-headless", "httpx", "fastapi")
    .add_local_python_source("ppe")
)

JOBS = "/jobs"
MODELS = {"rfdetr": ("RF-DETR Medium", "rfdetr-medium"), "yolo": ("YOLO26 Medium", "yolo26m")}
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VID_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm"}


def _set(job_id: str, **kw):
    cur = jobs_state.get(job_id, {})
    cur.update(kw, updated=time.time())
    jobs_state[job_id] = cur


# --------------------------------------------------------------------------- GPU workers
def _run_job(det, job_id: str, kind: str, ppe: list[str] | None):
    """Logika job yang sama untuk semua detektor."""
    import traceback

    from ppe import config as C
    from ppe import pipeline as P

    ppe = ppe or C.REQUIRED_PPE
    jobs_vol.reload()
    d = f"{JOBS}/{job_id}"
    _set(job_id, status="running", progress=0.02)
    try:
        src = next(f for f in os.listdir(d) if f.startswith("input"))
        if kind == "image":
            res = P.process_image(det, open(f"{d}/{src}", "rb").read(), d, job_id, ppe)
        else:
            res = P.process_video(det, f"{d}/{src}", d, job_id, lambda p: _set(job_id, progress=p), ppe)
        os.remove(f"{d}/{src}")
        jobs_vol.commit()
        _set(job_id, status="done", progress=1.0, result=res)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        _set(job_id, status="failed", error=str(e) or type(e).__name__)
        return None
    return res


_GPU_OPTS = dict(gpu=GPU, secrets=[cfg], volumes={"/weights": weights_vol, JOBS: jobs_vol},
                 scaledown_window=60, timeout=900, max_containers=2)


@app.cls(image=gpu_image, **_GPU_OPTS)
class Worker:
    """RF-DETR Medium."""

    @modal.enter()
    def load(self):
        from ppe import config as C
        from ppe.pipeline import Detector

        self.det = Detector(C.WEIGHTS_PATH, "cuda")

    @modal.method()
    def run(self, job_id: str, kind: str, ppe: list[str] | None = None):
        return _run_job(self.det, job_id, kind, ppe)


@app.cls(image=yolo_image, **_GPU_OPTS)
class YoloWorker:
    """YOLO26 Medium (ultralytics)."""

    @modal.enter()
    def load(self):
        from ppe import config as C
        from ppe.pipeline import YoloDetector

        self.det = YoloDetector(C.YOLO_WEIGHTS_PATH, "cuda")

    @modal.method()
    def run(self, job_id: str, kind: str, ppe: list[str] | None = None):
        return _run_job(self.det, job_id, kind, ppe)


# --------------------------------------------------------------------------- pembersihan
@app.function(image=api_image, volumes={JOBS: jobs_vol}, schedule=modal.Period(hours=6))
def cleanup():
    import shutil

    from ppe import config as C

    jobs_vol.reload()
    cutoff = time.time() - C.JOB_TTL_H * 3600
    for name in os.listdir(JOBS) if os.path.isdir(JOBS) else []:
        p = f"{JOBS}/{name}"
        if os.path.getmtime(p) < cutoff:
            shutil.rmtree(p, ignore_errors=True)
            try:
                jobs_state.pop(name)
            except KeyError:
                pass
    jobs_vol.commit()


# --------------------------------------------------------------------------- API (CPU)
@app.function(image=api_image, secrets=[cfg], volumes={JOBS: jobs_vol}, timeout=600, scaledown_window=60)
@modal.concurrent(max_inputs=20)
@modal.asgi_app()
def api():
    import shutil

    import cv2
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import FileResponse

    from ppe import config as C

    web = FastAPI(title="PPE Compliance API")
    web.add_middleware(CORSMiddleware, allow_origins=C.ALLOWED_ORIGINS, allow_methods=["*"], allow_headers=["*"])

    def _save(file: UploadFile, allowed: set[str]) -> tuple[str, str]:
        ext = os.path.splitext(file.filename or "")[1].lower()
        if ext not in allowed:
            raise HTTPException(415, f"Format tidak didukung. Gunakan: {', '.join(sorted(allowed))}")
        job_id = uuid.uuid4().hex[:12]
        d = f"{JOBS}/{job_id}"
        os.makedirs(d)
        path = f"{d}/input{ext}"
        size, limit = 0, C.MAX_UPLOAD_MB * 1024 * 1024
        with open(path, "wb") as out:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    out.close()
                    shutil.rmtree(d, ignore_errors=True)
                    raise HTTPException(413, f"Ukuran file melebihi {C.MAX_UPLOAD_MB} MB")
                out.write(chunk)
        return job_id, path

    def _ppe(raw: str | None) -> list[str] | None:
        if raw is None:
            return None
        sel = [x for x in raw.split(",") if x]
        if not sel or any(x not in C.PPE_CLASSES for x in sel):
            raise HTTPException(400, f"required_ppe harus berisi minimal satu dari: {', '.join(C.PPE_CLASSES)}")
        return [c for c in C.PPE_CLASSES if c in sel]

    def _model(raw: str | None) -> str:
        m = raw or "rfdetr"
        if m not in MODELS:
            raise HTTPException(400, f"model harus salah satu dari: {', '.join(MODELS)}")
        return m

    def _worker(model: str):
        return (YoloWorker if model == "yolo" else Worker)()

    def _fail(job_id: str, code: int, msg: str):
        shutil.rmtree(f"{JOBS}/{job_id}", ignore_errors=True)
        raise HTTPException(code, msg)

    @web.get("/api/health")
    def health():
        return {"status": "ok", "detector": C.DETECTOR_NAME, "models": [{"id": k, "label": v[0]} for k, v in MODELS.items()], "classes": C.CLASS_NAMES, "conf": C.CONF,
                "required_ppe": C.REQUIRED_PPE, "limits": {"max_upload_mb": C.MAX_UPLOAD_MB, "max_duration_s": C.MAX_DURATION_S}}

    @web.post("/api/detect/image")
    def detect_image(file: UploadFile = File(...), required_ppe: str | None = Form(None), model: str | None = Form(None)):
        ppe, model = _ppe(required_ppe), _model(model)
        job_id, path = _save(file, IMG_EXT)
        if cv2.imread(path) is None:
            _fail(job_id, 400, "Gambar tidak dapat dibaca")
        jobs_vol.commit()
        _set(job_id, status="queued", progress=0.0, created=time.time(), kind="image")
        res = _worker(model).run.remote(job_id, "image", ppe)
        if res is None:
            raise HTTPException(500, jobs_state.get(job_id, {}).get("error", "Pemrosesan gagal"))
        return {"job_id": job_id, "status": "done", "result": res}

    @web.post("/api/detect/video")
    def detect_video(file: UploadFile = File(...), required_ppe: str | None = Form(None), model: str | None = Form(None)):
        ppe, model = _ppe(required_ppe), _model(model)
        job_id, path = _save(file, VID_EXT)
        cap = cv2.VideoCapture(path)
        fps, n = cap.get(cv2.CAP_PROP_FPS) or 0, cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        ok = cap.isOpened() and n > 0
        cap.release()
        if not ok:
            _fail(job_id, 400, "Video tidak dapat dibaca")
        if fps and n / fps > C.MAX_DURATION_S + 1:
            _fail(job_id, 413, f"Durasi video melebihi {C.MAX_DURATION_S} detik")
        jobs_vol.commit()
        _set(job_id, status="queued", progress=0.0, created=time.time(), kind="video")
        _worker(model).run.spawn(job_id, "video", ppe)
        return {"job_id": job_id}

    @web.get("/api/jobs/{job_id}")
    def job(job_id: str):
        st = jobs_state.get(job_id)
        if not st:
            raise HTTPException(404, "Job tidak ditemukan atau sudah kedaluwarsa")
        return {k: st.get(k) for k in ("status", "progress", "result", "error")} | {"job_id": job_id}

    def _media(job_id: str, name: str, mime: str):
        if not job_id.isalnum():
            raise HTTPException(404)
        p = f"{JOBS}/{job_id}/{name}"
        for attempt in range(3):  # container lain mungkin belum melihat file baru: reload lalu coba lagi
            if os.path.exists(p):
                break
            try:
                jobs_vol.reload()
            except Exception:  # noqa: BLE001
                time.sleep(0.4)
        if not os.path.exists(p):
            raise HTTPException(404, "Media tidak ditemukan")
        return FileResponse(p, media_type=mime, headers={"Cache-Control": "private, max-age=3600"})

    @web.get("/api/jobs/{job_id}/video")
    def video(job_id: str):
        return _media(job_id, "annotated.mp4", "video/mp4")

    @web.get("/api/jobs/{job_id}/crops/{name}")
    def crop(job_id: str, name: str):
        if not re.fullmatch(r"[we]\d{1,5}", name):
            raise HTTPException(404)
        return _media(job_id, f"crops/{name}.jpg", "image/jpeg")

    @web.get("/api/jobs/{job_id}/image")
    def image(job_id: str):
        return _media(job_id, "annotated.jpg", "image/jpeg")

    return web
