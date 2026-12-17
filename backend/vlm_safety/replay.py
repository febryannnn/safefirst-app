"""Menjalankan cabang VLM atas sampel frame yang disimpan app (safefirst-app) di folder job.

Format `samples.json` (ditulis `ppe/vlm_samples.py` di sisi detektor):
    {"kind": "video"|"image", "fps": 25.0,
     "samples": [{"frame": 40, "t": 1.6, "image": "f000040.jpg",
                  "workers": [{"worker_id": 8, "box": [x1,y1,x2,y2], "ppe": {"helmet": true, ...}}]}]}
Gambar tunggal diulang 3x sebagai 3 frame statis (sama dengan scripts/integration_test.py).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from PIL import Image

from .integration_adapter import ViolationTimeline, build_worker_inputs, decision_to_block
from .kb import RuleKB
from .pipeline import CameraPipeline

MIN_WORKER_PX = 70  # ambang tinggi pekerja untuk VLM (app punya MIN_PERSON_H=40 sendiri)


def load_samples(vlm_dir) -> dict:
    return json.loads((Path(vlm_dir) / "samples.json").read_text())


def run_samples(backend, vlm_dir, camera_id: str = "cam", min_worker_px: int = MIN_WORKER_PX,
                on_progress: Callable[[float], None] | None = None, kb: RuleKB | None = None) -> dict:
    """Mengembalikan {"windows": [...], "events": [...], "rules": {id: teks}, "n_samples": n}."""
    data = load_samples(vlm_dir)
    kb = kb or RuleKB()
    image = data.get("kind") == "image"
    pipe = CameraPipeline(backend, kb, judge_every=1 if image else 3, min_worker_px=min_worker_px)
    tl, windows, events = ViolationTimeline(), [], []
    samples = data["samples"]
    for n, s in enumerate(samples):
        img = Image.open(Path(vlm_dir) / s["image"]).convert("RGB")
        ids = [w["worker_id"] for w in s["workers"]]
        dec = None
        for _ in range(3 if image else 1):
            wppe, boxes = build_worker_inputs(ids, [w["box"] for w in s["workers"]],
                                              {w["worker_id"]: w["ppe"] for w in s["workers"]})
            dec = pipe.step(camera_id, img, wppe, boxes) or dec
        if dec is not None:
            windows.append(decision_to_block(dec, s["frame"], s["t"], ids))
            events += tl.update(dec, s["frame"], s["t"])
        if on_progress:
            on_progress((n + 1) / len(samples))
    return {"windows": windows, "events": events, "n_samples": len(samples),
            "rules": {rid: r.text_en for rid, r in kb.rules.items()}}
