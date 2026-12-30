"""Rubric loading and validation.

The rubric is data: this module never knows criterion names or wording.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

LEVELS = ("1", "2", "3", "4", "5")
ID_RE = re.compile(r"^[a-z0-9_]{1,32}$")


class RubricError(ValueError):
    """The rubric file is missing, unreadable, or does not match the schema."""


def validate_rubric(data) -> dict:
    if not isinstance(data, dict):
        raise RubricError("rubric: top level must be a JSON object")
    if data.get("version") != 1:
        raise RubricError("rubric: version must be 1")
    criteria = data.get("criteria")
    if not isinstance(criteria, list):
        raise RubricError("rubric: criteria must be a list")
    if not 1 <= len(criteria) <= 8:
        raise RubricError(f"rubric: criteria must have 1 to 8 items (got {len(criteria)})")

    seen = set()
    for i, criterion in enumerate(criteria):
        if not isinstance(criterion, dict):
            raise RubricError(f"criterion {i}: must be an object")
        cid = criterion.get("id")
        if not isinstance(cid, str) or not ID_RE.match(cid):
            raise RubricError(
                f'criterion {i}: id must match ^[a-z0-9_]{{1,32}}$ (got {cid!r})'
            )
        label = f"criterion {i} ({cid})"
        if cid in seen:
            raise RubricError(f"{label}: duplicate id")
        seen.add(cid)

        name = criterion.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 40:
            raise RubricError(f"{label}: name must be a non-empty string of at most 40 characters")

        definitions = criterion.get("definitions")
        if not isinstance(definitions, dict):
            raise RubricError(f"{label}: definitions must be an object")
        extra = [k for k in definitions if k not in LEVELS]
        if extra:
            raise RubricError(f"{label}: definitions has unexpected key {extra[0]!r}")
        for level in LEVELS:
            if level not in definitions:
                raise RubricError(f'{label}: definitions["{level}"] is missing')
            text = definitions[level]
            if not isinstance(text, str) or not text.strip():
                raise RubricError(f'{label}: definitions["{level}"] is empty')
            if len(text.strip()) > 200:
                raise RubricError(f'{label}: definitions["{level}"] is longer than 200 characters')
    return data


def load_rubric(path) -> dict:
    p = Path(path)
    try:
        raw = p.read_text(encoding="utf-8")
    except OSError as exc:
        raise RubricError(f"cannot read rubric file {p}: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RubricError(f"rubric is not valid JSON: {exc}") from exc
    return validate_rubric(data)


def rubric_hash(criterion: dict) -> str:
    """Hash of one criterion's id, name and five definitions (trimmed)."""
    definitions = criterion.get("definitions") or {}
    parts = [str(criterion.get("id", "")).strip(), str(criterion.get("name", "")).strip()]
    for level in LEVELS:
        parts.append(str(definitions.get(level, "")).strip())
    return hashlib.sha256("\0".join(parts).encode("utf-8")).hexdigest()[:12]


def same_as_example(rubric: dict, example: dict) -> bool:
    """True when ids, names and all five definitions match after trimming."""
    if not isinstance(rubric, dict) or not isinstance(example, dict):
        return False
    rc = rubric.get("criteria")
    ec = example.get("criteria")
    if not isinstance(rc, list) or not isinstance(ec, list) or len(rc) != len(ec):
        return False
    for a, b in zip(rc, ec):
        if not isinstance(a, dict) or not isinstance(b, dict):
            return False
        if a.get("id") != b.get("id"):
            return False
        if str(a.get("name", "")).strip() != str(b.get("name", "")).strip():
            return False
        ad = a.get("definitions") or {}
        bd = b.get("definitions") or {}
        if not isinstance(ad, dict) or not isinstance(bd, dict):
            return False
        for level in LEVELS:
            if str(ad.get(level, "")).strip() != str(bd.get(level, "")).strip():
                return False
    return True
