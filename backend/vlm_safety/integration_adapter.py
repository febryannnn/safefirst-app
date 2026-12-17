"""Penghubung modul VLM <-> safefirst-app (backend/ppe/pipeline.py). Fungsi murni, tanpa Modal/numpy/torch.

Dipanggil dari dalam `process_video` / `process_image` milik app (worker GPU), karena JSON hasil app
tidak memuat box pekerja. Lihat contoh di bawah.

Ketentuan:
  * Id pekerja = id app (`tid + 1` untuk video, 1..n untuk gambar), dipakai apa adanya di mana-mana.
  * APD yang diteruskan ke VLM harus SEMUA 4 kelas (helmet, vest, gloves, goggles), jangan hanya
    yang dipilih user: APD wajib turun dari area (KB), bukan dari checkbox.
  * Status app: patuh / tidak_patuh / tidak_pasti. Status modul VLM: Patuh / Melanggar / Tidak pasti.
  * Tidak semua frame dipakai: detektor+ByteTrack jalan di ~12 fps, VLM hanya ~1,7 fps
    (`VlmFrameSelector`), 3 frame per jendela keputusan (`CameraPipeline(..., judge_every=3)`).

Contoh (di `process_video`, dalam loop `flush()` yang sudah ada):

    from vlm_safety import CameraPipeline
    from vlm_safety.backends import make_backend
    from vlm_safety.integration_adapter import (
        VlmFrameSelector, ViolationTimeline, build_worker_inputs, decision_to_block, attach_vlm)

    pipe = CameraPipeline(make_backend("hf4"), judge_every=3)
    sel, tl, windows = VlmFrameSelector(fps), ViolationTimeline(), []
    ...
    # per frame terproses, setelah `associate(...)` dan update Worker:
    if sel.offer(idx):
        ids   = [int(t) + 1 for t in pd.tracker_id]
        obs   = {tid: w.last_state for tid, w in ((i, workers[i]) for i in ids)}   # sudah dihaluskan
        wppe, boxes = build_worker_inputs(ids, pd.xyxy, obs)                      # obs: semua 4 APD
        dec = pipe.step(job_id, PIL.Image.fromarray(frame[:, :, ::-1]), wppe, boxes)
        if dec is not None:                                                       # 1 keputusan / 3 frame
            blk = decision_to_block(dec, idx, t, ids)
            windows.append(blk); events += tl.update(dec, idx, t)
    ...
    result = attach_vlm(result, windows, events)    # tambah result["vlm"], workers[].vlm_status, timeline
"""
from __future__ import annotations

from collections import Counter
from typing import Iterable, Mapping, Sequence

from .decision import FinalDecision, Status, WorkerPPE

APP_PPE = ("helmet", "vest", "gloves", "goggles")

# status modul VLM -> status app
STATUS_TO_APP = {
    Status.PATUH.value: "patuh",
    Status.MELANGGAR.value: "tidak_patuh",
    Status.TIDAK_PASTI.value: "tidak_pasti",
}
_SEVERITY = {"patuh": 0, "tidak_pasti": 1, "tidak_patuh": 2}


def to_app_status(status: Status | str) -> str:
    return STATUS_TO_APP[status.value if isinstance(status, Status) else status]


def combine_status(*statuses: str | None) -> str:
    """Terburuk menang: tidak_patuh > tidak_pasti > patuh (None diabaikan)."""
    got = [s for s in statuses if s]
    return max(got, key=_SEVERITY.__getitem__) if got else "patuh"


# ------------------------------------------------------------------ masukan: app -> modul VLM
def build_worker_inputs(worker_ids: Sequence[int], boxes: Iterable[Sequence[float]],
                        obs: Mapping[int, Mapping[str, bool]] | Sequence[Mapping[str, bool]],
                        truncated: Mapping[int, bool] | None = None):
    """Hasil asosiasi app -> (list[WorkerPPE], {id: (x1,y1,x2,y2)}).

    worker_ids : id app per pekerja (video: tracker_id + 1).
    boxes      : xyxy piksel pada frame yang SAMA dengan yang dikirim ke VLM (frame hasil preprocess).
    obs        : per pekerja {kelas_apd: bool}, boleh dict id->dict atau list sejajar `worker_ids`.
                 Bisa `associate()` mentah atau `Worker.last_state` (sudah dihaluskan).
    """
    ids = [int(i) for i in worker_ids]
    boxes = [tuple(float(v) for v in b) for b in boxes]
    if len(ids) != len(boxes):
        raise ValueError("worker_ids dan boxes harus sama panjang")
    per = obs if isinstance(obs, Mapping) else dict(zip(ids, obs))
    workers, box_by_id = [], {}
    for wid, box in zip(ids, boxes):
        o = per.get(wid, {})
        workers.append(WorkerPPE(wid, {c for c in APP_PPE if o.get(c)}, bool((truncated or {}).get(wid, False))))
        box_by_id[wid] = box
    return workers, box_by_id


class VlmFrameSelector:
    """Memilih frame (dari frame yang sudah diproses app) yang dikirim ke VLM: ~target_fps per detik.

    App memproses ~12 fps; VLM hanya perlu ~1,7 fps (3 frame ≈ 1,8 detik per keputusan). Berbasis waktu
    video, jadi tidak tergantung stride app. `offer(frame_idx)` -> True bila frame itu dipakai.
    """

    def __init__(self, video_fps: float, target_fps: float = 1.7):
        if video_fps <= 0 or target_fps <= 0:
            raise ValueError("fps harus > 0")
        self.video_fps, self.period, self._next = float(video_fps), 1.0 / target_fps, 0.0

    def offer(self, frame_idx: int) -> bool:
        t = frame_idx / self.video_fps
        if t + 1e-9 < self._next:
            return False
        # jadwal bebas drift: maju satu periode dari jadwal sebelumnya (frame terproses berjarak diskret)
        self._next = self._next + self.period if t < self._next + self.period else t + self.period
        return True

    def reset(self) -> None:
        self._next = 0.0


def select_frames(frame_indices: Iterable[int], video_fps: float, target_fps: float = 1.7) -> list[int]:
    """Versi sekali jalan dari VlmFrameSelector (untuk tes / perencanaan)."""
    s = VlmFrameSelector(video_fps, target_fps)
    return [i for i in frame_indices if s.offer(i)]


# ------------------------------------------------------------------ keluaran: modul VLM -> JSON app
def _missing_by_worker(dec: FinalDecision) -> dict:
    out: dict = {}
    for f in dec.violations:
        if f.source == "ppe_yolo" and f.worker_id is not None and f.evidence.startswith("missing "):
            item = f.evidence[len("missing "):].strip()
            if item not in out.setdefault(f.worker_id, []):
                out[f.worker_id].append(item)
    return out


def worker_status_from_decision(dec: FinalDecision, worker_id) -> str:
    """Status app untuk satu pekerja pada satu jendela. Pelanggaran tingkat frame (worker_id None)
    tidak dibebankan ke pekerja tertentu."""
    if any(f.worker_id == worker_id for f in dec.violations):
        return "tidak_patuh"
    if worker_id in dec.uncertain_workers:
        return "tidak_pasti"
    return "patuh"


def decision_to_block(dec: FinalDecision, frame: int, t: float, worker_ids: Sequence[int] = ()) -> dict:
    """FinalDecision -> satu blok JSON app (satu jendela). Semua id berupa int; pekerja berupa list
    (bukan dict berkunci id) supaya tidak berubah jadi string di JSON."""
    missing = _missing_by_worker(dec)
    ids = list(dict.fromkeys([*worker_ids, *dec.worker_scenes, *dec.uncertain_workers,
                              *(f.worker_id for f in dec.violations if f.worker_id is not None)]))
    return {
        "frame": int(frame), "t": round(float(t), 2),
        "status": to_app_status(dec.status),
        "scenes": list(dec.scenes),
        "send_to_supervisor": bool(dec.send_to_supervisor),
        "rule_ids": dec.rule_ids,
        "violations": [{"rule_id": f.rule_id, "worker_id": f.worker_id, "source": f.source,
                        "evidence": f.evidence} for f in dec.violations],
        "frame_violations": [f.rule_id for f in dec.violations if f.worker_id is None],
        "workers": [{
            "worker_id": wid,
            "status": worker_status_from_decision(dec, wid),
            "missing": missing.get(wid, []),
            "rule_ids": list(dict.fromkeys(f.rule_id for f in dec.violations if f.worker_id == wid)),
            "scenes": list(dec.worker_scenes.get(wid, dec.scenes)),
        } for wid in ids],
    }


class ViolationTimeline:
    """Mengubah pelanggaran VLM menjadi event timeline gaya app: {frame, t, worker_id, event}.

    Satu event per (pekerja, aturan) saat pertama muncul; baru muncul lagi bila sempat hilang di
    jendela berikutnya (sama seperti `reported` di app). Secara bawaan pelanggaran APD dari YOLO
    (source "ppe_yolo") dilewati karena app sudah membuat event `<apd>_missing` sendiri.
    """

    def __init__(self, include_ppe: bool = False):
        self.include_ppe, self._active = include_ppe, set()

    def update(self, dec: FinalDecision, frame: int, t: float) -> list[dict]:
        now, events = set(), []
        for f in dec.violations:
            if f.source == "ppe_yolo" and not self.include_ppe:
                continue
            key = (f.worker_id, f.rule_id)
            now.add(key)
            if key not in self._active:
                events.append({"frame": int(frame), "t": round(float(t), 2), "worker_id": f.worker_id,
                               "event": f.rule_id, "source": "vlm", "evidence": f.evidence})
        self._active = now
        return events


def attach_vlm(result: dict, windows: Sequence[dict], events: Sequence[dict] = (),
               merge_status: bool = False) -> dict:
    """Tambahkan hasil VLM ke `DetectionResult` app (salinan; field lama tidak diubah kecuali merge_status).

    result["vlm"]               : {"windows": [...], "scenes", "status", "send_to_supervisor"}
    result["workers"][i]        : + "vlm_status", "vlm_rule_ids" (terburuk / gabungan seluruh jendela)
    result["timeline"]          : + events, urut frame
    merge_status=True           : workers[i]["status"] = combine_status(status app, vlm_status)
    """
    out = dict(result)
    per: dict = {}
    for w in windows:
        for ws in w["workers"]:
            p = per.setdefault(ws["worker_id"], {"status": "patuh", "rule_ids": []})
            p["status"] = combine_status(p["status"], ws["status"])
            p["rule_ids"] += [r for r in ws["rule_ids"] if r not in p["rule_ids"]]
    new_workers = []
    for wk in result.get("workers", []):
        wk = dict(wk)
        p = per.get(wk["worker_id"])
        if p is not None:
            wk["vlm_status"], wk["vlm_rule_ids"] = p["status"], p["rule_ids"]
            if merge_status:
                wk["status"] = combine_status(wk.get("status"), p["status"])
        new_workers.append(wk)
    out["workers"] = new_workers
    out["timeline"] = sorted([*result.get("timeline", []), *events], key=lambda e: e["frame"])
    scenes = Counter(s for w in windows for s in w["scenes"])
    out["vlm"] = {
        "windows": list(windows),
        "scenes": [s for s, _ in sorted(scenes.items())],
        # tanpa jendela (mis. video < 3 frame terpilih) tidak ada keputusan: None, bukan "patuh"
        "status": combine_status(*(w["status"] for w in windows)) if windows else None,
        "send_to_supervisor": any(w["send_to_supervisor"] for w in windows),
    }
    return out
