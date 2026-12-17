"""Rule Knowledge Base: 16 aturan, APD wajib per area, dan R_ppe(s).

Area bersifat multi-label: satu gambar bisa berisi beberapa area (mis. ["S1", "S2"]).
Semua fungsi yang menerima `scenes` menerima satu kode ("S2"), list kode, atau None
(area tidak diketahui), dan memakai GABUNGAN aturan/APD dari area-area itu.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Literal, Union

import yaml

SCENES = ("S1", "S2", "S3", "S4")
DEFAULT_KB_PATH = Path(__file__).resolve().parent.parent / "configs" / "rules_kb.yaml"

RuleMode = Literal["scene", "uniform"]
Scenes = Union[str, Iterable[str], None]
WORKER_CHECKS = ("at_height", "hot_work")


def as_scenes(scenes: Scenes) -> list[str] | None:
    """"S2" | ["S1","S2"] | None -> list urut S1..S4 tanpa duplikat (None tetap None)."""
    if scenes is None:
        return None
    if isinstance(scenes, str):
        scenes = [scenes]
    got = {str(s).strip().upper() for s in scenes}
    return [s for s in SCENES if s in got]


@dataclass(frozen=True)
class Rule:
    rule_id: str          # mis. "#22"
    text_id: str          # deskripsi Bahasa Indonesia
    text_en: str          # deskripsi untuk prompt
    scene: str            # area asal aturan
    level: str = "scene"  # "scene" (3 frame utuh) | "worker" (per crop pekerja)


@dataclass(frozen=True)
class SceneDef:
    code: str
    name_id: str
    name_en: str
    definition_en: str
    required_ppe: tuple[str, ...]
    rule_ids: tuple[str, ...]
    worker_check: str | None = None   # "at_height" | "hot_work" | None (berlaku untuk semua)


class RuleKB:
    def __init__(self, path: str | Path = DEFAULT_KB_PATH):
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        self.scenes: dict[str, SceneDef] = {}
        self.rules: dict[str, Rule] = {}
        worker_level = set(raw.get("worker_level_rules", []))
        for code, s in raw["scenes"].items():
            self.scenes[code] = SceneDef(
                code=code, name_id=s["name_id"], name_en=s["name_en"],
                definition_en=" ".join(s["definition_en"].split()),
                required_ppe=tuple(s["required_ppe"]), rule_ids=tuple(s["rules"]),
                worker_check=s.get("worker_check"),
            )
            for rid in s["rules"]:
                r = raw["rules"][rid]
                self.rules[rid] = Rule(rid, r["id"], r["en"], code,
                                       "worker" if rid in worker_level else "scene")
        self.base_scene: str | None = raw.get("base_scene")
        self.vlm_checked_ppe = frozenset(raw.get("vlm_checked_ppe", []))
        self.missing_ppe_rule: dict[str, str] = dict(raw.get("missing_ppe_rule", {}))
        self._validate()

    def _validate(self) -> None:
        assert set(self.scenes) == set(SCENES), f"scene harus {SCENES}"
        assert len(self.rules) == 16, f"KB harus 16 aturan, ada {len(self.rules)}"
        for sd in self.scenes.values():
            assert sd.worker_check in (None, *WORKER_CHECKS), sd.worker_check

    # ---- dipakai cabang VLM -------------------------------------------------
    def rules_for(self, scenes: Scenes, mode: RuleMode = "scene",
                  level: str | None = None) -> list[Rule]:
        """Aturan untuk Safety Judge.

        mode="scene"   : gabungan aturan area yang terdeteksi + area dasar (base_scene, S1)
                         yang selalu berlaku (metode usulan).
        mode="uniform" : ke-16 aturan (baseline RM #4).
        scenes=None (area tidak diketahui) -> semua aturan.
        level="scene"/"worker" menyaring tingkat aturan; None = semua.
        """
        sc = as_scenes(scenes)
        if mode == "uniform" or not sc:
            rules = list(self.rules.values())
        else:
            if self.base_scene and self.base_scene not in sc:
                sc = [s for s in SCENES if s in {*sc, self.base_scene}]
            rules = [self.rules[r] for s in sc for r in self.scenes[s].rule_ids]
        return [r for r in rules if level is None or r.level == level]

    def rule_ids_for(self, scenes: Scenes, mode: RuleMode = "scene",
                     level: str | None = None) -> list[str]:
        return [r.rule_id for r in self.rules_for(scenes, mode, level)]

    def worker_checks(self, scenes: Scenes) -> dict[str, str]:
        """{cek: area} untuk area terdeteksi yang hanya berlaku bagi sebagian pekerja,
        mis. {"at_height": "S2", "hot_work": "S4"}."""
        return {self.scenes[s].worker_check: s for s in as_scenes(scenes) or []
                if self.scenes[s].worker_check}

    def worker_scenes(self, scenes: Scenes, checks: dict[str, str] | None = None) -> list[str]:
        """Area yang berlaku untuk SATU pekerja.

        Area tanpa worker_check (S1, S3) berlaku untuk semua pekerja di gambar.
        Area dengan worker_check (S2, S4) hanya bila hasil cek crop pekerja = "yes".
        checks=None (tidak ada crop / tidak dicek) -> semua area berlaku (konservatif).
        """
        sc = as_scenes(scenes) or []
        if checks is None:
            return sc
        out = [s for s in sc if not self.scenes[s].worker_check
               or checks.get(self.scenes[s].worker_check) == "yes"]
        return out or ["S1"]

    # ---- dipakai cabang YOLO ------------------------------------------------
    def r_ppe(self, scenes: Scenes, detectable_only: bool = False) -> frozenset[str]:
        """R_ppe(s): APD wajib = gabungan APD area-area s.

        detectable_only=True membuang APD yang dicek VLM (harness), yaitu set
        yang dibandingkan dengan P_k hasil YOLO.
        """
        req = frozenset(p for s in as_scenes(scenes) or [] for p in self.scenes[s].required_ppe)
        return req - self.vlm_checked_ppe if detectable_only else req

    def needs_harness_check(self, scenes: Scenes) -> bool:
        return "harness" in self.r_ppe(scenes)
