"""Tes sambungan detektor -> sampel VLM -> replay -> JSON app, memakai detektor palsu + MockBackend (tanpa GPU).

Jalankan dari backend/:  pip install numpy opencv-python-headless supervision==0.33.4 trackers==2.7.1 pillow pyyaml pytest
                         python -m pytest tests -q
"""
import json
import shutil

import cv2
import numpy as np
import pytest
import supervision as sv

from ppe import config as C
from ppe import pipeline as P
from vlm_safety.backends import make_backend
from vlm_safety.integration_adapter import attach_vlm
from vlm_safety.replay import run_samples

CLS = {n: i for i, n in enumerate(C.CLASS_NAMES)}


class FakeDetector:
    """Satu pekerja (tinggi 200 px) berhelm + berompi + bersarung tangan; mengabaikan isi frame."""

    name = "fake"

    def __init__(self, with_vest=True):
        self.with_vest = with_vest

    def detect(self, frames):
        out = []
        for _ in frames:
            rows = [("person", 100, 50, 180, 250, 0.95), ("helmet", 120, 45, 160, 80, 0.9),
                    ("gloves", 100, 170, 125, 200, 0.8)]
            if self.with_vest:
                rows.append(("vest", 110, 100, 170, 180, 0.9))
            out.append(sv.Detections(xyxy=np.array([r[1:5] for r in rows], dtype=float),
                                     confidence=np.array([r[5] for r in rows]),
                                     class_id=np.array([CLS[r[0]] for r in rows])))
        return out


def _jpg(w=640, h=360):
    ok, buf = cv2.imencode(".jpg", np.full((h, w, 3), 90, np.uint8))
    return buf.tobytes()


def _video(path, seconds=8, fps=25, w=640, h=360):
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for i in range(seconds * fps):
        vw.write(np.full((h, w, 3), 60 + i % 50, np.uint8))
    vw.release()


@pytest.fixture(autouse=True)
def no_ffmpeg(monkeypatch):
    def fake_run(cmd, check=True):  # ffmpeg tidak ada di mesin tes: salin file mentah
        shutil.copy(cmd[cmd.index("-i") + 1], cmd[-1])
    monkeypatch.setattr(P.subprocess, "run", fake_run)


def test_image_without_vlm_writes_no_samples(tmp_path):
    res = P.process_image(FakeDetector(), _jpg(), str(tmp_path), "j1", ["helmet", "vest"])
    assert not (tmp_path / "vlm").exists()
    w = res["workers"][0]
    assert w["status"] == "patuh" and w["ppe"] == {"helmet": True, "vest": True, "gloves": None, "goggles": None}


def test_image_vlm_samples_carry_all_four_ppe_classes(tmp_path):
    res = P.process_image(FakeDetector(), _jpg(), str(tmp_path), "j1", ["helmet", "vest"], vlm=True)
    # hasil app tidak berubah: gloves tidak dipilih -> None
    assert res["workers"][0]["ppe"]["gloves"] is None
    data = json.loads((tmp_path / "vlm" / "samples.json").read_text())
    assert data["kind"] == "image" and len(data["samples"]) == 1
    wk = data["samples"][0]["workers"][0]
    assert wk["worker_id"] == 1 and wk["box"] == [100.0, 50.0, 180.0, 250.0]
    assert wk["ppe"] == {"helmet": True, "vest": True, "gloves": True, "goggles": False}   # gloves ikut walau tidak dipilih
    assert (tmp_path / "vlm" / data["samples"][0]["image"]).exists()


def test_image_end_to_end_with_mock_vlm(tmp_path):
    res = P.process_image(FakeDetector(with_vest=False), _jpg(), str(tmp_path), "j1", ["helmet", "vest"], vlm=True)
    out = run_samples(make_backend("mock"), tmp_path / "vlm")
    merged = attach_vlm(res, out["windows"], out["events"])
    assert merged["workers"][0]["status"] == "tidak_patuh"                    # keputusan app tidak diubah
    assert merged["workers"][0]["vlm_status"] == "tidak_patuh"                # VLM sepakat: rompi hilang (area S1)
    assert merged["vlm"]["scenes"] == ["S1"] and merged["vlm"]["status"] == "tidak_patuh"
    blk = merged["vlm"]["windows"][0]
    assert blk["workers"][0]["missing"] == ["vest"]
    json.dumps(merged)


def test_video_samples_are_subsampled_and_replayable(tmp_path):
    pytest.importorskip("trackers")
    vid = tmp_path / "in.mp4"
    _video(vid, seconds=8)
    out_dir = tmp_path / "job"
    out_dir.mkdir()
    res = P.process_video(FakeDetector(), str(vid), str(out_dir), "j2", lambda p: None, ["helmet", "vest"], vlm=True)
    data = json.loads((out_dir / "vlm" / "samples.json").read_text())
    n_proc = res["media"]["frames"] // res["media"]["processed_every"]
    assert data["kind"] == "video" and 10 <= len(data["samples"]) <= 15      # ~1,7 fps x 8 s, bukan ~100 frame terproses
    assert len(data["samples"]) < n_proc / 4
    ids = {w["worker_id"] for s in data["samples"] for w in s["workers"]}
    assert ids and min(ids) >= 1                                              # id app = tracker_id + 1
    assert all(set(w["ppe"]) == set(C.PPE_CLASSES) for s in data["samples"] for w in s["workers"])
    rep = run_samples(make_backend("mock"), out_dir / "vlm")
    assert len(rep["windows"]) == len(data["samples"]) // 3
    merged = attach_vlm(res, rep["windows"], rep["events"])
    assert merged["vlm"]["status"] == "patuh" and merged["workers"][0]["vlm_status"] == "patuh"
    assert [e["frame"] for e in merged["timeline"]] == sorted(e["frame"] for e in merged["timeline"])


def test_video_without_vlm_has_no_samples(tmp_path):
    vid = tmp_path / "in.mp4"
    _video(vid, seconds=3)
    out_dir = tmp_path / "job"
    out_dir.mkdir()
    P.process_video(FakeDetector(), str(vid), str(out_dir), "j3", lambda p: None, ["helmet", "vest"])
    assert not (out_dir / "vlm").exists()
