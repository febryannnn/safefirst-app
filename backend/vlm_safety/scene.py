"""VLM Scene Recognizer (multi-label S1–S4) dengan cache per kamera statis.

Satu gambar bisa berisi beberapa area (mis. ["S1", "S2"]). Voting antar frame:
sebuah area dipakai bila muncul di setidaknya separuh jawaban yang valid.
"""
from __future__ import annotations

import json
import math
import re
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Sequence

from PIL import Image

from .backends import VLMBackend
from .kb import SCENES, RuleKB
from .parsing import extract_json
from .prompts import scene_prompt


RISK_ORDER = ("S2", "S3", "S4", "S1")   # area utama = risiko tertinggi


@dataclass
class SceneResult:
    scenes: list[str] = field(default_factory=list)   # [] bila semua jawaban gagal di-parse
    votes: dict[str, int] = field(default_factory=dict)   # area -> jumlah frame yang menyebutnya
    n_valid: int = 0
    evidence: str = ""
    raw: list[str] = field(default_factory=list)
    from_cache: bool = False
    timestamp: float = field(default_factory=time.time)

    @property
    def scene(self) -> str | None:
        """Area utama (risiko tertinggi), untuk tampilan/kompatibilitas."""
        return next((s for s in RISK_ORDER if s in self.scenes), None)

    @property
    def confidence(self) -> dict[str, float]:
        return {s: self.votes.get(s, 0) / self.n_valid for s in self.scenes} if self.n_valid else {}


_CODE = re.compile(r"\bS\s*([1-4])\b", re.I)


def _codes(text: str) -> list[str]:
    return [s for s in SCENES if s in {f"S{m}" for m in _CODE.findall(str(text))}]


def parse_scenes(text: str) -> tuple[list[str], str]:
    """-> (daftar area urut S1..S4, evidence). [] bila tidak bisa di-parse.

    Menerima {"scenes": ["S1", "S3"]}, {"scenes": "S1, S2"}, ["S1: General area"],
    format lama {"scene": "S2"}, atau teks bebas. Salinan template ("S1|S2|S3|S4")
    dianggap tidak valid.
    """
    obj = extract_json(text)
    if obj:
        val = obj.get("scenes", obj.get("scene", obj.get("areas")))
        if isinstance(val, str):
            val = re.split(r"[,;]", val)
        if isinstance(val, list):
            items = [str(v.get("scene", v.get("code", "")) if isinstance(v, dict) else v)
                     for v in val]
            items = [i for i in items if "|" not in i]       # template ikut tersalin
            sc = [s for s in SCENES if s in {c for i in items for c in _codes(i)}]
            if sc:
                return sc, str(obj.get("evidence", ""))
        if val is not None:
            return [], ""
    if "|" in text:
        return [], ""
    return _codes(text), ""


def parse_scene(text: str) -> tuple[str | None, str]:
    """Kompatibilitas lama: area utama saja."""
    sc, ev = parse_scenes(text)
    return next((s for s in RISK_ORDER if s in sc), None), ev


class SceneRecognizer:
    """Klasifikasi area kerja.

    - classify(image): satu gambar (dipakai untuk evaluasi area).
    - for_camera(camera_id, frames): voting mayoritas atas beberapa frame, lalu
      disimpan di cache supaya VLM tidak dipanggil tiap frame. Cache kedaluwarsa
      setelah ttl_s detik (None = tidak pernah) atau bisa direset manual.
    """

    def __init__(self, backend: VLMBackend, kb: RuleKB | None = None,
                 cache_path: str | Path | None = None, ttl_s: float | None = None,
                 prompt_version: str = "v1"):
        self.backend = backend
        self.kb = kb or RuleKB()
        self.prompt = scene_prompt(self.kb, prompt_version)
        self.cache_path = Path(cache_path) if cache_path else None
        self.ttl_s = ttl_s
        self._cache: dict[str, SceneResult] = {}
        if self.cache_path and self.cache_path.exists():
            for cam, d in json.loads(self.cache_path.read_text()).items():
                if "scene" in d and "scenes" not in d:          # cache format lama
                    d = {**d, "scenes": [d.pop("scene")] if d.get("scene") else []}
                d.pop("scene", None)
                self._cache[cam] = SceneResult(**{**d, "from_cache": True})

    def classify(self, image: Image.Image) -> SceneResult:
        return self.classify_many([image])

    def classify_many(self, images: Sequence[Image.Image]) -> SceneResult:
        raws = self.backend.generate_batch([([im], self.prompt) for im in images])
        votes: Counter[str] = Counter()
        evidence, n_valid = "", 0
        for raw in raws:
            sc, ev = parse_scenes(raw)
            if sc:
                n_valid += 1
                votes.update(sc)
                evidence = evidence or ev
        need = math.ceil(n_valid / 2)   # muncul di >= separuh frame (seri ikut dihitung)
        scenes = [s for s in SCENES if n_valid and votes[s] >= need]
        return SceneResult(scenes=scenes, votes=dict(votes), n_valid=n_valid,
                           evidence=evidence, raw=list(raws))

    def for_camera(self, camera_id: str, frames: Sequence[Image.Image],
                   refresh: bool = False) -> SceneResult:
        cached = self._cache.get(camera_id)
        fresh = cached and (self.ttl_s is None or time.time() - cached.timestamp < self.ttl_s)
        if cached and fresh and not refresh and cached.scenes:
            cached.from_cache = True
            return cached
        res = self.classify_many(frames)
        if res.scenes:
            self._cache[camera_id] = res
            self._save()
        return res

    def invalidate(self, camera_id: str | None = None) -> None:
        if camera_id is None:
            self._cache.clear()
        else:
            self._cache.pop(camera_id, None)
        self._save()

    def _save(self) -> None:
        if not self.cache_path:
            return
        data = {cam: {k: v for k, v in asdict(r).items() if k != "from_cache"}
                for cam, r in self._cache.items()}
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(data, indent=2))
