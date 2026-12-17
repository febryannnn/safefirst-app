"""Pipeline inti: preprocessing -> RF-DETR -> (ByteTrack) -> asosiasi APD<->person -> kepatuhan.

Dijalankan di container GPU. Semua fungsi murni (tanpa Modal) supaya bisa diuji lokal.
"""
from __future__ import annotations

import collections
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field

import cv2
import numpy as np
import supervision as sv

from . import config as C

COLORS = {  # BGR
    "patuh": (80, 175, 40),
    "tidak_patuh": (60, 60, 230),
    "tidak_pasti": (30, 170, 240),
    "ppe": (200, 160, 40),
}


# --------------------------------------------------------------------------- preprocessing
def preprocess(img_bgr: np.ndarray) -> np.ndarray:
    """Resize ke sisi panjang <= 1280 px (sama dengan dataset).

    [ISI] preprocess_pipeline.py (denoise NLM / gamma / contrast_stretch adaptif) belum tersedia di
    folder ini. Tambahkan pemanggilannya di sini setelah file + preprocess_config.json diberikan.
    """
    h, w = img_bgr.shape[:2]
    s = C.MAX_LONG_SIDE / max(h, w)
    if s < 1:
        img_bgr = cv2.resize(img_bgr, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    return img_bgr


# --------------------------------------------------------------------------- detektor
class Detector:
    name = C.DETECTOR_NAME

    def __init__(self, weights: str, device: str = "cuda"):
        from rfdetr import RFDETRMedium

        self.model = RFDETRMedium(pretrain_weights=weights, num_classes=len(C.CLASS_NAMES), device=device)
        names = list(self.model.class_names)
        assert names == C.CLASS_NAMES, f"urutan kelas checkpoint {names} != {C.CLASS_NAMES}"

    def detect(self, frames_bgr: list[np.ndarray]) -> list[sv.Detections]:
        rgb = [cv2.cvtColor(f, cv2.COLOR_BGR2RGB) for f in frames_bgr]
        out = self.model.predict(rgb, threshold=C.CONF)
        return out if isinstance(out, list) else [out]


class YoloDetector:
    """YOLO26 (ultralytics). Antarmuka sama dengan Detector; urutan kelas sama (person, helmet, vest, gloves, goggles)."""

    name = C.YOLO_NAME

    def __init__(self, weights: str, device: str = "cuda"):
        from ultralytics import YOLO

        self.model = YOLO(weights)
        names = [self.model.names[i] for i in sorted(self.model.names)]
        assert names == C.CLASS_NAMES, f"urutan kelas checkpoint {names} != {C.CLASS_NAMES}"
        self.device = 0 if device == "cuda" else device

    def detect(self, frames_bgr: list[np.ndarray]) -> list[sv.Detections]:
        res = self.model.predict(frames_bgr, imgsz=C.YOLO_IMGSZ, conf=C.CONF, device=self.device, verbose=False)
        return [sv.Detections.from_ultralytics(r) for r in res]


# --------------------------------------------------------------------------- asosiasi APD <-> person
# batas wilayah tubuh (fraksi tinggi box person, dihitung dari atas)
REGION = {"helmet": (-0.15, 0.35), "goggles": (-0.05, 0.40), "vest": (0.12, 0.75), "gloves": (0.20, 1.05)}


def associate(persons: np.ndarray, ppe_boxes: np.ndarray, ppe_cls: np.ndarray) -> list[dict[str, bool]]:
    """Untuk tiap person kembalikan {kelas_apd: terdeteksi?}. Satu APD hanya ke person ber-IoA tertinggi."""
    obs = [{c: False for c in C.PPE_CLASSES} for _ in range(len(persons))]
    for box, cid in zip(ppe_boxes, ppe_cls):
        name = C.CLASS_NAMES[int(cid)]
        area = max((box[2] - box[0]) * (box[3] - box[1]), 1e-6)
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        best, best_ioa = -1, 0.0
        for i, p in enumerate(persons):
            iw = min(box[2], p[2]) - max(box[0], p[0])
            ih = min(box[3], p[3]) - max(box[1], p[1])
            if iw <= 0 or ih <= 0:
                continue
            ioa = iw * ih / area
            ph = max(p[3] - p[1], 1e-6)
            rel = (cy - p[1]) / ph
            lo, hi = REGION[name]
            if ioa >= C.IOA_MIN and p[0] <= cx <= p[2] and lo <= rel <= hi and ioa > best_ioa:
                best, best_ioa = i, ioa
        if best >= 0:
            obs[best][name] = True
    return obs


# --------------------------------------------------------------------------- state per pekerja
@dataclass
class Worker:
    wid: int
    first: int
    last: int
    hist: collections.deque = field(default_factory=lambda: collections.deque(maxlen=C.SMOOTH_WINDOW))
    n: int = 0
    heights: list = field(default_factory=list)
    series: list = field(default_factory=list)  # keadaan terhaluskan per frame terproses
    reported: set = field(default_factory=set)
    req: list = field(default_factory=list)  # APD yang dipilih pengguna (= dievaluasi)
    last_state: dict = field(default_factory=dict)
    best_area: float = 0.0  # luas crop terbaik yang sudah disimpan
    locked: bool = False  # crop dikunci pada saat pelanggaran pertama

    def update(self, frame: int, obs: dict[str, bool], height: float, events: list, t: float):
        self.last, self.n = frame, self.n + 1
        self.heights.append(height)
        self.hist.append(obs)
        sm = {c: sum(h[c] for h in self.hist) / len(self.hist) >= 0.5 for c in C.PPE_CLASSES}
        self.series.append(sm)
        if self.n >= C.MIN_TRACK_FRAMES:
            for c in self.req:
                if sm[c]:
                    self.reported.discard(c)
                elif c not in self.reported:
                    self.reported.add(c)
                    events.append({"frame": frame, "t": round(t, 2), "worker_id": self.wid, "event": f"{c}_missing"})
        self.last_state = sm

    def frame_status(self, video: bool) -> str:
        if (video and self.n < C.MIN_TRACK_FRAMES) or np.median(self.heights) < C.MIN_PERSON_H:
            return "tidak_pasti"
        return "tidak_patuh" if any(not self.last_state[c] for c in self.req) else "patuh"

    def summary(self, video: bool) -> dict:
        n = len(self.series)
        frac = {c: sum(s[c] for s in self.series) / n for c in C.PPE_CLASSES}
        ppe: dict = {}
        for c in C.PPE_CLASSES:
            ppe[c] = (frac[c] >= 0.5) if c in self.req else None  # null = tidak dipilih / tidak dievaluasi
        uncertain = (video and self.n < C.MIN_TRACK_FRAMES) or float(np.median(self.heights)) < C.MIN_PERSON_H
        missing = [] if uncertain else [c for c in self.req if not ppe[c]]
        status = "tidak_pasti" if uncertain else ("tidak_patuh" if missing else "patuh")
        return {
            "worker_id": self.wid, "first_frame": self.first, "last_frame": self.last,
            "ppe": ppe, "missing": missing, "status": status,
        }


# --------------------------------------------------------------------------- gambar beranotasi
def draw(frame: np.ndarray, persons, wids, statuses, ppe_boxes, ppe_cls, missing_by_w):
    img = frame.copy()
    for b, c in zip(ppe_boxes, ppe_cls):
        x1, y1, x2, y2 = map(int, b)
        cv2.rectangle(img, (x1, y1), (x2, y2), COLORS["ppe"], 1)
        cv2.putText(img, C.CLASS_NAMES[int(c)], (x1, max(y1 - 3, 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, COLORS["ppe"], 1, cv2.LINE_AA)
    for p, wid, st in zip(persons, wids, statuses):
        x1, y1, x2, y2 = map(int, p)
        col = COLORS[st]
        cv2.rectangle(img, (x1, y1), (x2, y2), col, 2)
        miss = missing_by_w.get(wid, [])
        label = f"P{wid} " + {"patuh": "OK", "tidak_pasti": "?", "tidak_patuh": "NO " + "/".join(miss)}[st]
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(img, (x1, max(y1 - th - 8, 0)), (x1 + tw + 6, max(y1, th + 8)), col, -1)
        cv2.putText(img, label, (x1 + 3, max(y1 - 4, th + 3)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return img


def nms_boxes(xyxy: np.ndarray, conf: np.ndarray, iou_thr: float) -> np.ndarray:
    """Indeks kotak yang dipertahankan: yang paling yakin dulu, buang kotak lain dengan IoU > iou_thr."""
    order = np.argsort(-conf)
    kept: list[int] = []
    area = (xyxy[:, 2] - xyxy[:, 0]) * (xyxy[:, 3] - xyxy[:, 1])
    while len(order):
        i = order[0]
        kept.append(int(i))
        rest = order[1:]
        if not len(rest):
            break
        iw = np.clip(np.minimum(xyxy[i, 2], xyxy[rest, 2]) - np.maximum(xyxy[i, 0], xyxy[rest, 0]), 0, None)
        ih = np.clip(np.minimum(xyxy[i, 3], xyxy[rest, 3]) - np.maximum(xyxy[i, 1], xyxy[rest, 1]), 0, None)
        inter = iw * ih
        iou = inter / np.maximum(area[i] + area[rest] - inter, 1e-9)
        order = rest[iou <= iou_thr]
    return np.array(kept, dtype=int)


def _split(d: sv.Detections, ppe: list[str]):
    """person vs APD terpilih (APD yang tidak dipilih dibuang: tidak digambar, tidak dievaluasi).

    Kotak person kembar (IoU > PERSON_NMS_IOU) dibuang; detektor bergaya DETR kadang mengeluarkan dua kotak
    untuk satu orang. Hanya kelas person; kotak APD tidak disentuh.
    """
    pm = d.class_id == 0
    keep = np.isin(d.class_id, [C.CLASS_NAMES.index(c) for c in ppe])
    persons, pconf = d.xyxy[pm], d.confidence[pm]
    if len(persons) > 1 and C.PERSON_NMS_IOU < 1.0:
        k = nms_boxes(persons, pconf, C.PERSON_NMS_IOU)
        persons, pconf = persons[k], pconf[k]
    return persons, pconf, d.xyxy[keep], d.class_id[keep]


def _all_ppe(d: sv.Detections):
    """Semua kelas APD (bukan hanya yang dipilih user): cabang VLM mewajibkan APD per area."""
    keep = np.isin(d.class_id, [C.CLASS_NAMES.index(c) for c in C.PPE_CLASSES])
    return d.xyxy[keep], d.class_id[keep]


def crop_person(img: np.ndarray, box, pad: float = 0.12) -> np.ndarray:
    """Potong gambar ke satu orang (dengan sedikit margin)."""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = [float(v) for v in box]
    px, py = (x2 - x1) * pad, (y2 - y1) * pad
    a, b, c, d = max(0, int(x1 - px)), max(0, int(y1 - py)), min(w, int(x2 + px)), min(h, int(y2 + py))
    return img[b:max(d, b + 1), a:max(c, a + 1)]


def _save_crop(out_dir: str, name: str, img: np.ndarray, box):
    os.makedirs(os.path.join(out_dir, "crops"), exist_ok=True)
    c = crop_person(img, box)
    if c.shape[0] > 480:  # batasi ukuran
        c = cv2.resize(c, (max(1, round(c.shape[1] * 480 / c.shape[0])), 480), interpolation=cv2.INTER_AREA)
    cv2.imwrite(os.path.join(out_dir, "crops", f"{name}.jpg"), c, [cv2.IMWRITE_JPEG_QUALITY, 88])


def _attach_crops(out_dir: str, job_id: str, workers: list[dict]):
    for w in workers:
        if os.path.exists(os.path.join(out_dir, "crops", f"w{w['worker_id']}.jpg")):
            w["crop_url"] = f"/api/jobs/{job_id}/crops/w{w['worker_id']}"


def _model_info(name: str = C.DETECTOR_NAME) -> dict:
    return {"detector": name, "tracker": "bytetrack"}


# --------------------------------------------------------------------------- gambar
def process_image(det: Detector, data: bytes, out_dir: str, job_id: str, ppe: list[str], vlm: bool = False) -> dict:
    t0 = time.time()
    arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if arr is None:
        raise ValueError("Gambar tidak dapat dibaca")
    img = preprocess(arr)
    d = det.detect([img])[0]
    persons, _, pb, pc = _split(d, ppe)
    order = np.argsort(persons[:, 0]) if len(persons) else []
    persons = persons[order] if len(persons) else persons
    pb_all, pc_all = _all_ppe(d)  # asosiasi per kotak APD independen: hasil kelas terpilih tidak berubah
    obs = associate(persons, pb_all, pc_all)
    workers, wids, statuses, miss = [], [], [], {}
    for i, (p, o) in enumerate(zip(persons, obs)):
        w = Worker(i + 1, 0, 0, req=ppe)
        w.update(0, o, float(p[3] - p[1]), [], 0.0)
        s = w.summary(video=False)
        workers.append(s), wids.append(w.wid), statuses.append(s["status"]), miss.update({w.wid: s["missing"]})
        _save_crop(out_dir, f"w{w.wid}", img, p)
    _attach_crops(out_dir, job_id, workers)
    if vlm:
        from .vlm_samples import VlmSampler

        sp = VlmSampler(out_dir, "image", 0.0)
        sp.offer(0, 0.0, img, wids, persons, dict(zip(wids, obs)))
        sp.save()
    cv2.imwrite(os.path.join(out_dir, "annotated.jpg"), draw(img, persons, wids, statuses, pb, pc, miss), [cv2.IMWRITE_JPEG_QUALITY, 90])
    return {
        "job_id": job_id,
        "media": {"type": "image", "width": img.shape[1], "height": img.shape[0], "annotated_url": f"/api/jobs/{job_id}/image"},
        "workers": workers, "timeline": [],
        "model": _model_info(det.name), "required_ppe": ppe, "processing_s": round(time.time() - t0, 2),
    }


# --------------------------------------------------------------------------- video
def process_video(det: Detector, path: str, out_dir: str, job_id: str, on_progress, ppe: list[str], vlm: bool = False) -> dict:
    t0 = time.time()
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    if total / fps > C.MAX_DURATION_S + 1:
        raise ValueError(f"Video terlalu panjang (maks {C.MAX_DURATION_S} detik)")
    stride = max(1, round(fps / C.PROCESS_FPS))
    eff_fps = fps / stride
    from trackers import ByteTrackTracker  # ByteTrack dipindah dari supervision>=0.28 ke paket `trackers`

    tracker = ByteTrackTracker(frame_rate=eff_fps, lost_track_buffer=int(eff_fps * 2), track_activation_threshold=0.4,
                               high_conf_det_threshold=0.5, minimum_consecutive_frames=1)
    workers: dict[int, Worker] = {}
    events: list = []
    sampler = None
    if vlm:
        from .vlm_samples import VlmSampler

        sampler = VlmSampler(out_dir, "video", fps)
    writer, raw_path, size = None, os.path.join(out_dir, "raw.mp4"), None
    batch: list[tuple[int, np.ndarray]] = []
    done_frames = 0

    def flush():
        nonlocal writer, size, done_frames
        if not batch:
            return
        dets = det.detect([f for _, f in batch])
        for (idx, frame), d in zip(batch, dets):
            t = idx / fps
            persons, pconf, pb, pc = _split(d, ppe)
            pd = sv.Detections(xyxy=persons, confidence=pconf, class_id=np.zeros(len(persons), dtype=int))
            pd = tracker.update(pd)
            pd = pd[pd.tracker_id >= 0] if len(pd) else pd
            wids, statuses, boxes, miss = [], [], [], {}
            if len(pd):
                pb_all, pc_all = _all_ppe(d)
                obs = associate(pd.xyxy, pb_all, pc_all)
                for box, tid, o in zip(pd.xyxy, pd.tracker_id, obs):
                    tid = int(tid) + 1  # worker_id mulai dari 1 (sama dengan gambar)
                    w = workers.setdefault(tid, Worker(tid, idx, idx, req=ppe))
                    n0 = len(events)
                    w.update(idx, o, float(box[3] - box[1]), events, t)
                    area = float((box[2] - box[0]) * (box[3] - box[1]))
                    if len(events) > n0:  # pelanggaran baru: simpan bukti di momen itu
                        for k in range(n0, len(events)):
                            _save_crop(out_dir, f"e{k}", frame, box)
                            events[k]["crop"] = f"e{k}"
                        if not w.locked:
                            _save_crop(out_dir, f"w{tid}", frame, box)
                            w.locked = True
                    elif not w.locked and area > w.best_area * 1.15 and (w.n >= C.MIN_TRACK_FRAMES or w.best_area == 0):
                        _save_crop(out_dir, f"w{tid}", frame, box)
                        w.best_area = area
                    st = w.frame_status(True)
                    wids.append(tid), statuses.append(st), boxes.append(box)
                    miss[tid] = [c for c in ppe if not w.last_state[c]] if st == "tidak_patuh" else []
            if sampler is not None:  # keadaan APD terhaluskan (semua 4 kelas) untuk jendela VLM
                sampler.offer(idx, t, frame, wids, boxes, {i: workers[i].last_state for i in wids})
            ann = draw(frame, np.array(boxes).reshape(-1, 4), wids, statuses, pb, pc, miss)
            if writer is None:
                size = (ann.shape[1] // 2 * 2, ann.shape[0] // 2 * 2)
                writer = cv2.VideoWriter(raw_path, cv2.VideoWriter_fourcc(*"mp4v"), eff_fps, size)
            writer.write(cv2.resize(ann, size) if ann.shape[1::-1] != size else ann)
        done_frames += len(batch)
        batch.clear()
        on_progress(min(0.95, done_frames * stride / total))

    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if i % stride == 0:
            batch.append((i, preprocess(frame)))
            if len(batch) >= 8:
                flush()
        i += 1
    flush()
    cap.release()
    if writer is None:
        raise ValueError("Video tidak berisi frame yang dapat dibaca")
    writer.release()
    if sampler is not None:
        sampler.save()
    # H.264 supaya bisa diputar di browser
    out_mp4 = os.path.join(out_dir, "annotated.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw_path, "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-preset", "veryfast", out_mp4], check=True)
    os.remove(raw_path)
    summaries = [w.summary(True) for w in sorted(workers.values(), key=lambda w: w.wid)]
    _attach_crops(out_dir, job_id, summaries)
    for e in events:
        if "crop" in e:
            e["crop_url"] = f"/api/jobs/{job_id}/crops/{e.pop('crop')}"
    result = {
        "job_id": job_id,
        "media": {"type": "video", "fps": round(fps, 2), "frames": i, "processed_every": stride, "width": size[0], "height": size[1],
                  "duration_s": round(i / fps, 2), "annotated_url": f"/api/jobs/{job_id}/video"},
        "workers": summaries, "timeline": sorted(events, key=lambda e: e["frame"]),
        "model": _model_info(det.name), "required_ppe": ppe,
        "processing_s": round(time.time() - t0, 2),
    }
    return result


def cleanup_dir(path: str):
    shutil.rmtree(path, ignore_errors=True)
