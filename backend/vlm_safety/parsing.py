"""Ekstraksi JSON yang toleran dari keluaran VLM."""
from __future__ import annotations

import json
import re
from typing import Any

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S | re.I)


def extract_json(text: str) -> dict[str, Any] | None:
    """Ambil objek JSON pertama dari teks (boleh di dalam ```json``` atau ada teks lain)."""
    if not text:
        return None
    candidates = [m.group(1) for m in _FENCE.finditer(text)] + [text]
    for cand in candidates:
        start = cand.find("{")
        while start != -1:
            depth, in_str, esc = 0, False, False
            for i in range(start, len(cand)):
                ch = cand[i]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                elif ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        chunk = cand[start:i + 1]
                        for s in (chunk, chunk.replace("'", '"')):
                            try:
                                obj = json.loads(s)
                                if isinstance(obj, dict):
                                    return obj
                            except json.JSONDecodeError:
                                pass
                        break
            start = cand.find("{", start + 1)
    return None


def normalize_rule_id(value: Any) -> str | None:
    """'22', '#22', 'R22', 'rule #22' -> '#22'; 'none'/null -> None. Kode SMKK dibiarkan."""
    if value is None:
        return None
    s = str(value).strip()
    if s.lower() in {"", "none", "null", "no", "n/a"}:
        return None
    if s.upper().startswith("SMKK"):
        return s.upper()
    m = re.search(r"(\d+)", s)
    return f"#{int(m.group(1))}" if m else s
