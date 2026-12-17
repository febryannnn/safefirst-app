"""Template prompt. Prompt berbahasa Inggris karena Qwen2.5-VL paling stabil
mengikuti format JSON dalam Bahasa Inggris; deskripsi Indonesia ada di KB untuk laporan.
"""
from __future__ import annotations

from .kb import Rule, RuleKB, as_scenes


def scene_prompt(kb: RuleKB, version: str = "v1") -> str:
    """DEFAULT v1 (prompt asli; dikembalikan 16-12-2026). v4 = pembanding lebih ketat. v2/v3 = versi lebih ketat (analisis
    error 2026-12-16): v2 aturan ketat per area; v3 = v2 + deskripsi singkat dulu."""
    if version == "v4":
        return _scene_prompt_v4(kb)
    if version in ("v2", "v3"):
        return _scene_prompt_strict(kb, describe=(version == "v3"))
    defs = "\n".join(f"- {s.code} ({s.name_en}): {s.definition_en}" for s in kb.scenes.values())
    return (
        "You are a construction-site safety inspector. Identify ALL work-area types visible "
        "in this CCTV image. One image can contain several areas, e.g. workers on a scaffold "
        "(S2) next to a ground-level walkway (S1). Area types:\n"
        f"{defs}\n\n"
        "Rules:\n"
        "- List every area type that clearly applies to some part of the image where workers "
        "are or could be working.\n"
        "- Include S1 only if part of the image is an ordinary ground-level work area.\n"
        "- S3 needs heavy equipment that is actually present in the image.\n"
        "- S4 needs active cutting, grinding, welding or hot work (or a set-up cutting/welding "
        "station). Materials merely stored or being placed (a pile of rebar, bricks, timber, "
        "workers tying rebar) are NOT S4.\n"
        "Answer with JSON only, no other text. \"scenes\" is a list of one or more area "
        "codes, for example [\"S1\"] or [\"S1\", \"S3\"]:\n"
        '{"scenes": ["S1"], "evidence": "<max 20 words>"}'
    )


def _scene_prompt_v4(kb: RuleKB) -> str:
    """v1 + tiga perbaikan terarah: buang contoh S2+S1 yang memancing, S2 butuh pekerja di
    struktur tinggi (bukan perancah saja), S1 jangan ditambah otomatis."""
    defs = "\n".join(f"- {s.code} ({s.name_en}): {s.definition_en}" for s in kb.scenes.values())
    return (
        "You are a construction-site safety inspector. Identify ALL work-area types visible "
        "in this CCTV image. One image can contain several areas. Area types:\n"
        f"{defs}\n\n"
        "Rules:\n"
        "- List an area only when its own evidence is visible; do not add areas by default.\n"
        "- S1: an ordinary ground-level work area is a real part of the image. Do not add S1 "
        "when the image shows only heavy equipment, only an elevated structure or only cutting "
        "work.\n"
        "- S2: at least one worker is on an elevated structure (scaffold, roof, slab edge, "
        "ladder, high-rise frame, platform), even if small or far away. Scaffolding with nobody "
        "on it, or workers only at ground level, is NOT S2.\n"
        "- S3 needs heavy equipment that is actually present in the image.\n"
        "- S4 needs active cutting, grinding, welding or hot work (or a set-up cutting/welding "
        "station). Materials merely stored or being placed (a pile of rebar, bricks, timber, "
        "workers tying rebar) are NOT S4.\n"
        "Answer with JSON only, no other text. \"scenes\" is a list of one or more area "
        "codes, for example [\"S3\"] or [\"S1\", \"S3\"]:\n"
        '{"scenes": ["S1"], "evidence": "<max 20 words>"}'
    )


def _scene_prompt_strict(kb: RuleKB, describe: bool) -> str:
    defs = "\n".join(f"- {s.code} ({s.name_en}): {s.definition_en}" for s in kb.scenes.values())
    first = ("First write \"observations\": list what you actually see: workers and what they do, "
             "whether any worker is on an elevated platform, whether heavy equipment is present, "
             "whether there is cutting/welding/grinding with sparks (max 40 words). Then decide.\n"
             if describe else "")
    fmt = ('{"observations": "<max 40 words>", "scenes": ["S1"], "evidence": "<max 20 words>"}'
           if describe else '{"scenes": ["S1"], "evidence": "<max 20 words>"}')
    return (
        "You are a construction-site safety inspector. Decide which work-area types are visible "
        "in this CCTV image. Area types:\n"
        f"{defs}\n\n"
        + first +
        "Be strict. Add an area ONLY when its specific evidence is clearly visible:\n"
        "- S2: a worker is actually standing or working on a scaffold, roof, slab edge, ladder or "
        "elevated platform. An empty scaffold, formwork, or a scaffold only in the far background "
        "is NOT S2. Ground-level rebar tying or concrete work is NOT S2.\n"
        "- S3: heavy equipment (crane, excavator, loader, truck, concrete pump, crane hook or "
        "suspended load) is itself visible in the image. Not S3 if only imagined or implied.\n"
        "- S4: active cutting, grinding, welding or hot work is visible (worker with grinder, "
        "cutter, saw or torch; sparks, flame or a cutting/welding station). Stored material, "
        "rebar tying or plain tool use is NOT S4.\n"
        "- S1: an ordinary ground-level work area (walkway, yard, formwork, rebar, concrete, "
        "material storage) is visible as a real part of the scene. If the image only shows "
        "heavy equipment, only an elevated platform or only cutting work, do NOT add S1.\n"
        "Prefer the fewest areas that explain the image; use two or more only when each one has "
        "its own clear evidence. Never list an area just because it could be nearby.\n"
        "Answer with JSON only, no other text. \"scenes\" is a list of area codes, for example "
        "[\"S3\"] or [\"S1\", \"S4\"]:\n"
        + fmt
    )


def _rule_lines(rules: list[Rule]) -> str:
    return "\n".join(f"- {r.rule_id}: {r.text_en}" for r in rules)


def _area_text(kb: RuleKB, scenes) -> str:
    sc = as_scenes(scenes)
    if not sc:
        return ""
    names = ", ".join(f"{kb.scenes[s].name_en} ({s})" for s in sc)
    return (f"The camera views these work areas: {names}.\n" if len(sc) > 1
            else f"The camera views this work area: {names}.\n")


def judge_prompt(kb: RuleKB, scenes, rules: list[Rule], n_frames: int = 3,
                 style: str = "checklist") -> str:
    """style="checklist" (default): amati dulu, lalu jawab yes/no/unsure untuk SETIAP aturan.
    style="single": format lama, langsung satu rule ID (cenderung selalu menuduh, lihat RM #4
    2026-12-15: 299/299 gambar "violation")."""
    area = _area_text(kb, scenes)
    head = ("You are a construction-site safety inspector. "
            + (f"The {n_frames} images are consecutive CCTV frames in time order (oldest first, "
               "the last one is the current frame). " if n_frames > 1 else
               "The image is a single CCTV frame of a construction site. ")
            + area)
    if style == "single":
        return (
            head
            + ("Check ONLY the following safety rules, using the motion across frames to judge "
               "actions:\n" if n_frames > 1 else "Check ONLY the following safety rules:\n")
            + f"{_rule_lines(rules)}\n\n"
            "Report the single most severe violated rule, or none. "
            "Only report a violation that is clearly visible. If the relevant worker is occluded, "
            "cut off by the image border, too small or too blurry to decide, answer \"uncertain\".\n"
            "Answer with JSON only:\n"
            '{"decision": "violation|none|uncertain", "rule_id": "<rule id from the list or null>", '
            '"worker_visibility": "full|partial|occluded", "evidence": "<max 20 words>"}'
        )
    checks = ", ".join(f'"{r.rule_id}": "yes|no|unsure"' for r in rules)
    return (
        head
        + "First describe what you actually see: each visible worker, what they wear on the head "
        "(hard hat or not) and what they are doing. Then check each rule below.\n"
        f"{_rule_lines(rules)}\n\n"
        "For each rule answer \"yes\" ONLY if the image clearly shows that exact violation "
        "(name the worker in the observations). Answer \"no\" when the rule is not violated or "
        "the situation does not occur in the image (most construction images contain no "
        "violation). Answer \"unsure\" only if the relevant worker is too small, occluded or "
        "blurry to decide. A worker wearing a hard hat of any colour does NOT violate a helmet "
        "rule.\n"
        "Answer with JSON only, in this order:\n"
        '{"observations": "<max 40 words>", "worker_visibility": "full|partial|occluded", '
        f'"checks": {{{checks}}}}}'
    )


def crop_recheck_prompt(rules: list[Rule]) -> str:
    return (
        "This image is a close-up crop of one construction worker taken from a CCTV frame. "
        "Check ONLY these safety rules for this worker:\n"
        f"{_rule_lines(rules)}\n\n"
        "Report one violated rule or none. If you still cannot see enough to decide, "
        "answer \"uncertain\".\nAnswer with JSON only:\n"
        '{"decision": "violation|none|uncertain", "rule_id": "<rule id or null>", '
        '"evidence": "<max 20 words>"}'
    )


def worker_prompt(checks) -> str:
    """Satu pertanyaan per crop pekerja: di area mana pekerja ini (ketinggian / hot work)
    dan apakah memakai harness. checks = subset {"at_height", "hot_work"}."""
    q, fields = [], []
    if "at_height" in checks:
        q.append("at_height: is this worker standing or working at height (on a scaffold, "
                 "ladder, roof, slab edge, elevated platform; a fall of about 1.8 m or more is "
                 "possible)? A worker on the ground is \"no\".")
        q.append("harness: is the worker wearing a full-body safety harness (straps over both "
                 "shoulders and around the thighs, usually with a lanyard/hook)? Look at the "
                 "worker's torso and legs. Answer \"yes\" if harness straps or a lanyard are "
                 "visible. Answer \"no\" if you can see the worker's torso and are not able to "
                 "find any harness straps over the shoulders or chest (a plain waist belt or a "
                 "safety vest alone is NOT a harness). Answer \"unsure\" only if the body is "
                 "too small, blurry or hidden to tell.")
        fields += ['"at_height": "yes|no|unsure"', '"harness": "yes|no|unsure"']
    if "hot_work" in checks:
        q.append("hot_work: is this worker themself cutting, grinding, welding or doing other "
                 "hot work right now (tool in hand, sparks/flame at their work piece)?")
        fields.append('"hot_work": "yes|no|unsure"')
    lines = "\n".join(f"- {x}" for x in q)
    return (
        "This image is a close-up crop of one construction worker taken from a CCTV frame. "
        f"Answer for THIS worker only:\n{lines}\n"
        "Answer \"unsure\" if the image does not show enough to decide.\n"
        "Answer with JSON only:\n{" + ", ".join(fields) + ', "evidence": "<max 15 words>"}'
    )


# Kompatibilitas lama: prompt cek harness saja (area S2).
HARNESS_PROMPT = worker_prompt({"at_height"})
