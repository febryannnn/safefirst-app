"""Pipeline per kamera: area multi-label (cache) -> Safety Judge -> keputusan akhir."""
from __future__ import annotations

from collections import deque
from typing import Sequence

from PIL import Image

from .backends import VLMBackend
from .decision import FinalDecision, Status, WorkerPPE, decide
from .judge import SafetyJudge, WorkerCrop
from .kb import RuleKB, RuleMode
from .scene import SceneRecognizer


def crop_worker(frame: Image.Image, box: Sequence[float], margin: float = 0.15,
                border_px: int = 2) -> WorkerCrop:
    """Crop pekerja dari box YOLO (x1,y1,x2,y2 piksel) + tandai bila terpotong tepi."""
    x1, y1, x2, y2 = box
    W, H = frame.size
    mw, mh = (x2 - x1) * margin, (y2 - y1) * margin
    crop = frame.crop((max(0, x1 - mw), max(0, y1 - mh), min(W, x2 + mw), min(H, y2 + mh)))
    # Qwen2.5-VL menolak gambar < 28 px per sisi; crop pekerja kecil/jauh di-upscale
    min_side = 56
    if min(crop.size) < min_side:
        k = min_side / max(1, min(crop.size))
        crop = crop.resize((max(min_side, round(crop.width * k)), max(min_side, round(crop.height * k))),
                           Image.BICUBIC)
    truncated = x1 <= border_px or y1 <= border_px or x2 >= W - border_px or y2 >= H - border_px
    return WorkerCrop(worker_id=-1, image=crop, truncated=truncated)


class CameraPipeline:
    """Menyimpan 3 frame terakhir per kamera dan menjalankan cabang VLM.

    Pemakaian:
        pipe = CameraPipeline(make_backend("hf4"), cache_path="cache/scene.json")
        dec = pipe.step("cam01", frame, workers=[WorkerPPE(0, {"helmet"})],
                        worker_boxes={0: (x1, y1, x2, y2)})
    """

    def __init__(self, backend: VLMBackend, kb: RuleKB | None = None,
                 mode: RuleMode = "scene", cache_path=None, scene_ttl_s: float | None = None,
                 judge_every: int = 1, min_worker_px: int = 70):
        self.kb = kb or RuleKB()
        self.scene = SceneRecognizer(backend, self.kb, cache_path, scene_ttl_s)
        self.judge = SafetyJudge(backend, self.kb, mode)
        self.buffers: dict[str, deque] = {}
        self.judge_every = judge_every
        self.min_worker_px = min_worker_px  # 2b: pekerja lebih pendek dari ini -> Tidak pasti
        self._count: dict[str, int] = {}
        self.last_judge = None  # JudgeResult terakhir (untuk diagnosis: worker_checks, raw)

    def step(self, camera_id: str, frame: Image.Image, workers: list[WorkerPPE],
             worker_boxes: dict | None = None) -> FinalDecision | None:
        buf = self.buffers.setdefault(camera_id, deque(maxlen=3))
        buf.append(frame)
        self._count[camera_id] = self._count.get(camera_id, 0) + 1
        if len(buf) < 3 or (self._count[camera_id] - 3) % self.judge_every:
            return None
        scenes = self.scene.for_camera(camera_id, list(buf)).scenes
        crops, tiny = [], []
        for wid, box in (worker_boxes or {}).items():
            if box[3] - box[1] < self.min_worker_px:
                tiny.append(wid)
                continue
            c = crop_worker(frame, box)
            c.worker_id = wid
            crops.append(c)
            if c.truncated:
                for w in workers:
                    if w.worker_id == wid:
                        w.truncated = True
        jr = self.judge.judge(list(buf), scenes, crops) if scenes else None
        self.last_judge = jr
        workers = [w for w in workers if w.worker_id not in tiny]
        dec = decide(self.kb, scenes, workers, jr)
        if tiny and scenes:
            # APD tidak bisa dinilai pada pekerja sekecil itu -> tidak pasti, bukan melanggar
            dec.uncertain_workers += [w for w in tiny if w not in dec.uncertain_workers]
            if dec.status == Status.PATUH:
                dec.status = Status.TIDAK_PASTI
            dec.send_to_supervisor = True
        return dec
