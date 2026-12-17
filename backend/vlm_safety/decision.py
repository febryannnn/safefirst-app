"""Keputusan akhir: gabungan cek APD deterministik (YOLO) + Safety Judge (VLM).

Antarmuka ke cabang YOLO:
    kb.r_ppe(scenes, detectable_only=True) -> APD wajib yang dicek YOLO

Area multi-label: APD wajib dihitung PER PEKERJA. Area tanpa worker_check (S1, S3)
berlaku untuk semua pekerja; S2/S4 hanya untuk pekerja yang menurut cek crop VLM
memang di ketinggian / sedang hot work. Tanpa hasil cek crop -> semua area berlaku.
    WorkerPPE(worker_id, detected={...})   -> P_k per pekerja dari asosiasi APD-pekerja
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum

from .judge import Finding, JudgeResult
from .kb import RuleKB, Scenes, as_scenes


class Status(str, Enum):
    PATUH = "Patuh"
    MELANGGAR = "Melanggar"
    TIDAK_PASTI = "Tidak pasti"


@dataclass
class WorkerPPE:
    worker_id: int | str
    detected: set[str]                # P_k, mis. {"helmet", "vest"}
    truncated: bool = False           # box pekerja terpotong tepi / terhalang


@dataclass
class FinalDecision:
    status: Status
    scenes: list[str]
    violations: list[Finding] = field(default_factory=list)
    missing_ppe: dict = field(default_factory=dict)          # worker_id -> [item]
    uncertain_workers: list = field(default_factory=list)
    send_to_supervisor: bool = False
    worker_scenes: dict = field(default_factory=dict)        # worker_id -> area yang berlaku

    @property
    def scene(self) -> str | None:
        """Area utama (risiko tertinggi)."""
        return next((s for s in ("S2", "S3", "S4", "S1") if s in self.scenes), None)

    @property
    def rule_ids(self) -> list[str]:
        out: list[str] = []
        for f in self.violations:
            if f.rule_id not in out:
                out.append(f.rule_id)
        return out

    def to_dict(self) -> dict:
        d = asdict(self)
        d["status"] = self.status.value
        d["rule_ids"] = self.rule_ids
        return d


def ppe_check(kb: RuleKB, scenes: Scenes, workers: list[WorkerPPE],
              worker_checks: dict | None = None):
    """Cek R_ppe(s_k) ⊆ P_k untuk setiap pekerja k, dengan s_k = area yang berlaku baginya.

    APD yang hanya wajib bila hasil cek crop "unsure" -> pekerja tidak pasti, bukan melanggar.
    """
    violations, missing, uncertain, per_worker = [], {}, [], {}
    for w in workers:
        chk = None if worker_checks is None else worker_checks.get(w.worker_id)
        sure = kb.worker_scenes(scenes, chk)
        maybe = kb.worker_scenes(scenes, None if chk is None else
                                 {k: "yes" if v == "unsure" else v for k, v in chk.items()})
        per_worker[w.worker_id] = sure
        need_sure = kb.r_ppe(sure, detectable_only=True)
        need_maybe = kb.r_ppe(maybe, detectable_only=True)
        miss = sorted(need_maybe - set(w.detected))
        if not miss:
            continue
        missing[w.worker_id] = miss
        hard = [m for m in miss if m in need_sure]
        if w.truncated or not hard:
            # APD bisa ada di bagian tubuh yang terpotong, atau belum pasti wajib -> jangan menuduh
            _add(uncertain, w.worker_id)
            if w.truncated:
                continue
        for item in hard:
            rid = kb.missing_ppe_rule.get(item, f"PPE-{item.upper()}")
            violations.append(Finding(rid, w.worker_id, "ppe_yolo", f"missing {item}"))
    return violations, missing, uncertain, per_worker


def _add(lst: list, item) -> None:
    if item not in lst:
        lst.append(item)


def decide(kb: RuleKB, scenes: Scenes, workers: list[WorkerPPE],
           judge: JudgeResult | None) -> FinalDecision:
    sc = as_scenes(scenes)
    if not sc:
        return FinalDecision(Status.TIDAK_PASTI, [], send_to_supervisor=True)
    checks = judge.worker_checks if judge is not None and judge.worker_checks else None
    violations, missing, uncertain, per_worker = ppe_check(kb, sc, workers, checks)
    if judge is not None:
        violations += judge.violations
        uncertain += [w for w in judge.uncertain_workers if w not in uncertain]
    judge_uncertain = judge is not None and judge.status == "uncertain"
    if violations:
        status = Status.MELANGGAR
    elif uncertain or judge_uncertain:
        status = Status.TIDAK_PASTI
    else:
        status = Status.PATUH
    return FinalDecision(
        status=status, scenes=sc, violations=violations, missing_ppe=missing,
        uncertain_workers=uncertain,
        send_to_supervisor=status == Status.TIDAK_PASTI or bool(judge and judge.send_to_supervisor),
        worker_scenes=per_worker,
    )
