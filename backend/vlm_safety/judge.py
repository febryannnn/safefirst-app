"""VLM Safety Judge: 3 frame berurutan + hanya aturan area yang terdeteksi.

Area multi-label: aturan = gabungan aturan semua area di gambar, dua tingkat (lihat KB):
 1. Aturan tingkat scene: prompt 3 frame (I_{t-2}, I_{t-1}, I_t) -> satu rule ID / none /
    uncertain.
 2. Bila uncertain, atau pekerja terhalang/terpotong -> re-check pada crop pekerja.
    Masih ragu -> status uncertain dan ditandai untuk supervisor.
 3. Cek per pekerja (crop) bila ada area yang hanya berlaku untuk sebagian pekerja:
    S2 -> "pekerja ini di ketinggian?" + "pakai harness?"  (aturan #31 hanya untuk yang di atas)
    S4 -> "pekerja ini sedang memotong/mengelas?"          (gloves/goggles dicek di decide())
    Jadi pekerja di tanah pada gambar S1+S2 tidak dituduh tanpa harness.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Sequence

from PIL import Image

from .backends import VLMBackend
from .kb import RuleKB, RuleMode, Scenes, as_scenes
from .parsing import extract_json, normalize_rule_id
from .prompts import crop_recheck_prompt, judge_prompt, worker_prompt

JudgeStatus = Literal["violation", "compliant", "uncertain"]


@dataclass
class WorkerCrop:
    worker_id: int | str
    image: Image.Image                # crop dari frame I_t (box YOLO + margin)
    truncated: bool = False           # box menyentuh tepi gambar / terhalang (dari cabang YOLO)


@dataclass
class Finding:
    rule_id: str
    worker_id: int | str | None       # None = keputusan tingkat frame
    source: str                       # "frames" | "crop_recheck" | "harness" | "ppe_yolo"
    evidence: str = ""


@dataclass
class JudgeResult:
    status: JudgeStatus
    violations: list[Finding] = field(default_factory=list)
    uncertain_workers: list[int | str] = field(default_factory=list)
    frame_uncertain: bool = False
    rechecked: bool = False
    send_to_supervisor: bool = False
    allowed_rules: list[str] = field(default_factory=list)
    # hasil cek per pekerja: worker_id -> {"at_height": "yes|no|unsure", "harness": ...,
    # "hot_work": ...}. Dipakai decide() untuk APD per pekerja.
    worker_checks: dict = field(default_factory=dict)
    raw: dict[str, str] = field(default_factory=dict)

    @property
    def rule_id(self) -> str | None:
        """Rule ID utama (pertama), sesuai format 'satu ID atau none'."""
        return self.violations[0].rule_id if self.violations else None


@dataclass
class _Parsed:
    decision: str                     # violation | none | uncertain
    rule_id: str | None
    visibility: str
    evidence: str


def parse_judge(text: str, allowed: set[str], order: list[str] | None = None) -> _Parsed:
    """Format checklist {"checks": {"#16": "yes|no|unsure", ...}} atau format lama
    {"decision": ..., "rule_id": ...}. Checklist: aturan pertama (urut daftar) yang "yes" ->
    violation; tidak ada "yes" tapi ada "unsure" dengan pekerja partial/occluded -> uncertain;
    selain itu none."""
    obj = extract_json(text) or {}
    checks = obj.get("checks")
    if isinstance(checks, dict):
        vis = str(obj.get("worker_visibility", "full")).strip().lower()
        ev = str(obj.get("observations", obj.get("evidence", "")))
        ans = {}
        for k, v in checks.items():
            rid = normalize_rule_id(k)
            if rid in allowed:
                ans[rid] = _yn(v)
        yes = [r for r in (order or sorted(allowed)) if ans.get(r) == "yes"]
        if yes:
            return _Parsed("violation", yes[0], vis, ev)
        if not ans:
            return _Parsed("uncertain", None, vis, ev)
        if "unsure" in ans.values() and vis in {"partial", "occluded"}:
            return _Parsed("uncertain", None, vis, ev)
        return _Parsed("none", None, vis, ev)
    decision = str(obj.get("decision", "")).strip().lower()
    rid = normalize_rule_id(obj.get("rule_id"))
    vis = str(obj.get("worker_visibility", "full")).strip().lower()
    ev = str(obj.get("evidence", ""))
    if decision not in {"violation", "none", "uncertain"}:
        # format rusak: kalau ada rule ID valid anggap violation, selain itu uncertain
        decision = "violation" if rid in allowed else "uncertain"
    if decision == "violation" and rid not in allowed:
        # ID di luar daftar aturan area (halusinasi) -> jangan dilaporkan
        decision, rid = "uncertain", None
    if decision != "violation":
        rid = None
    return _Parsed(decision, rid, vis, ev)


def _yn(v) -> str:
    v = str(v if v is not None else "").strip().lower()
    return {"true": "yes", "false": "no"}.get(v, v if v in {"yes", "no", "unsure"} else "unsure")


def parse_worker(text: str, checks) -> dict[str, str]:
    """-> {"at_height": .., "harness": .., "hot_work": .., "evidence": ..} (yang diminta saja)."""
    obj = extract_json(text) or {}
    keys = (["at_height", "harness"] if "at_height" in checks else []) + \
        (["hot_work"] if "hot_work" in checks else [])
    out = {k: _yn(obj.get(k)) for k in keys}
    out["evidence"] = str(obj.get("evidence", ""))
    return out


def parse_harness(text: str) -> tuple[str, str]:
    p = parse_worker(text, {"at_height"})
    return p["harness"], p["evidence"]


class SafetyJudge:
    def __init__(self, backend: VLMBackend, kb: RuleKB | None = None,
                 mode: RuleMode = "scene", recheck_on_partial: bool = True,
                 style: str = "checklist", check_height_always: bool = True):
        self.check_height_always = check_height_always
        self.backend = backend
        self.kb = kb or RuleKB()
        self.mode = mode
        self.style = style                # "checklist" | "single" (prompt frame lama)
        self.recheck_on_partial = recheck_on_partial

    def judge(self, frames: Sequence[Image.Image], scenes: Scenes,
              crops: Sequence[WorkerCrop] = ()) -> JudgeResult:
        """scenes: area terdeteksi, mis. ["S1", "S2"] (atau satu kode, atau None)."""
        if len(frames) not in (1, 3):
            raise ValueError("Safety Judge butuh 3 frame (I_{t-2}, I_{t-1}, I_t) "
                             "atau 1 gambar (evaluasi dataset foto, mis. RM #4 ConstructionSite)")
        scenes = as_scenes(scenes)
        # mode scene: aturan tingkat pekerja (#31) tidak masuk prompt frame, dicek per crop
        rules = self.kb.rules_for(scenes, self.mode,
                                  level="scene" if self.mode == "scene" else None)
        allowed = {r.rule_id for r in rules}
        res = JudgeResult(status="compliant", allowed_rules=sorted(allowed))

        # 1) keputusan tingkat frame
        order = [r.rule_id for r in rules]
        raw = self.backend.generate(frames, judge_prompt(self.kb, scenes, rules, len(frames),
                                                         self.style))
        res.raw["frames"] = raw
        p = parse_judge(raw, allowed, order)
        if p.decision == "violation":
            res.violations.append(Finding(p.rule_id, None, "frames", p.evidence))

        # 2) re-check crop bila ragu / pekerja terhalang atau terpotong
        need_recheck = p.decision == "uncertain" or (
            self.recheck_on_partial and p.decision == "none" and (
                p.visibility in {"partial", "occluded"} or any(c.truncated for c in crops)))
        requests, tags = [], []
        if need_recheck:
            res.rechecked = True
            targets = [c for c in crops if c.truncated] or list(crops)
            if p.decision == "uncertain":
                targets = list(crops)
            for c in targets:
                requests.append(([c.image], crop_recheck_prompt(rules)))
                tags.append(("recheck", c))
            if not targets:
                res.frame_uncertain = p.decision == "uncertain"

        # 3) cek per pekerja: di ketinggian? pakai harness? sedang hot work?
        checks = self.kb.worker_checks(scenes)
        height_extra = False
        if self.check_height_always and "at_height" not in checks:
            height_extra = True
            # 1b: ketinggian dicek untuk SEMUA pekerja, bukan hanya bila area S2 terdeteksi
            checks = {**checks, "at_height": "S2"}
        if checks:
            wp = worker_prompt(checks)
            for c in crops:
                requests.append(([c.image], wp))
                tags.append(("worker", c))

        outs = self.backend.generate_batch(requests) if requests else []
        recheck_states: list[str] = []
        harness_rule = self.kb.missing_ppe_rule.get("harness", "#31")
        for (kind, c), out in zip(tags, outs):
            res.raw[f"{kind}:{c.worker_id}"] = out
            if kind == "recheck":
                q = parse_judge(out, allowed)
                recheck_states.append(q.decision)
                if q.decision == "violation":
                    res.violations.append(Finding(q.rule_id, c.worker_id, "crop_recheck", q.evidence))
                elif q.decision == "uncertain":
                    _add(res.uncertain_workers, c.worker_id)
            else:
                w = parse_worker(out, checks)
                res.worker_checks[c.worker_id] = {k: v for k, v in w.items() if k != "evidence"}
                if "at_height" in checks:
                    ah, h = w["at_height"], w["harness"]
                    if ah == "yes" and h == "no":
                        res.violations.append(Finding(harness_rule, c.worker_id, "harness",
                                                      w["evidence"]))
                    elif (ah == "yes" and h == "unsure") or (
                            ah == "unsure" and h != "yes" and not height_extra):
                        # ah "unsure" hanya dihitung bila S2 memang terdeteksi; pada cek ekstra
                        # (1b) pekerja di tanah dengan crop buram tidak boleh jadi tidak pasti
                        _add(res.uncertain_workers, c.worker_id)

        # frame tetap uncertain bila re-check tidak menemukan apa pun yang pasti
        if p.decision == "uncertain" and recheck_states and all(s == "uncertain" for s in recheck_states):
            res.frame_uncertain = True

        if res.violations:
            res.status = "violation"
        elif res.frame_uncertain or res.uncertain_workers:
            res.status = "uncertain"
        res.send_to_supervisor = res.status == "uncertain" or bool(
            res.violations and (res.frame_uncertain or res.uncertain_workers))
        return res


def _add(lst: list, item) -> None:
    if item not in lst:
        lst.append(item)
