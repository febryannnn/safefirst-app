"""Menyimpan sampel frame + keadaan APD per pekerja untuk cabang VLM (dibaca `vlm_safety.replay`).

Berjalan di worker detektor. VLM sendiri berjalan di container GPU terpisah (modal_app.VlmWorker) dan
membaca sampel ini dari volume job. Frame yang disimpan = frame hasil preprocess (koordinat box sama).
"""
from __future__ import annotations

import json
import os

import cv2

from . import config as C


class VlmSampler:
    """Video: ambil ~VLM_SAMPLE_FPS frame/detik (bukan semua frame). Gambar: satu frame."""

    def __init__(self, out_dir: str, kind: str, fps: float):
        from vlm_safety.integration_adapter import VlmFrameSelector

        self.kind, self.fps = kind, fps
        self.dir = os.path.join(out_dir, "vlm")
        os.makedirs(self.dir, exist_ok=True)
        self.selector = VlmFrameSelector(fps, C.VLM_SAMPLE_FPS) if kind == "video" else None
        self.samples: list[dict] = []

    def offer(self, idx: int, t: float, frame, worker_ids, boxes, ppe_by_id) -> bool:
        """Panggil untuk setiap frame terproses, berurutan. True bila frame ini disimpan."""
        if self.selector is not None and not self.selector.offer(idx):
            return False
        name = f"f{idx:06d}.jpg"
        cv2.imwrite(os.path.join(self.dir, name), frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
        self.samples.append({
            "frame": int(idx), "t": round(float(t), 2), "image": name,
            "workers": [{"worker_id": int(w), "box": [float(v) for v in b],
                         "ppe": {c: bool(ppe_by_id[w].get(c)) for c in C.PPE_CLASSES}}
                        for w, b in zip(worker_ids, boxes)],
        })
        return True

    def save(self) -> None:
        with open(os.path.join(self.dir, "samples.json"), "w") as f:
            json.dump({"kind": self.kind, "fps": self.fps, "samples": self.samples}, f)
