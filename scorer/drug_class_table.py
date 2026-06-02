#!/usr/bin/env python3
"""Runtime drug-class helper for the SMTB deterministic scorer."""

from __future__ import annotations

import json
import re
from pathlib import Path

_DATA = json.loads((Path(__file__).with_name("crc_drug_classes.json")).read_text(encoding="utf-8"))
DRUG_CLASS_TABLE: dict[str, set[str]] = {
    class_name: set(names) for class_name, names in _DATA["drug_class_table"].items()
}
DRUG_NAME_ALIASES: dict[str, str] = dict(_DATA.get("drug_name_aliases", {}))


def _norm(value: object) -> str:
    text = str(value or "").lower().replace("_", " ")
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff+/-]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return DRUG_NAME_ALIASES.get(text, text)


def _build_inverse() -> dict[str, str | list[str]]:
    inverse: dict[str, list[str]] = {}
    for class_name, names in DRUG_CLASS_TABLE.items():
        for name in names:
            inverse.setdefault(_norm(name), []).append(class_name)
    for alias, target in DRUG_NAME_ALIASES.items():
        target_classes = inverse.get(_norm(target))
        if target_classes:
            inverse.setdefault(alias, [])
            inverse[alias].extend(target_classes)
    out: dict[str, str | list[str]] = {}
    for name, classes in sorted(inverse.items()):
        unique = sorted(set(classes))
        out[name] = unique[0] if len(unique) == 1 else unique
    return out


INVERSE_DRUG_CLASS_MAP = _build_inverse()


def get_drug_class(drug_name: str) -> str | list[str] | None:
    return INVERSE_DRUG_CLASS_MAP.get(_norm(drug_name))


def classes_for_text(text: object) -> set[str]:
    normalized = _norm(text)
    if not normalized:
        return set()
    hits: set[str] = set()
    for class_name, names in DRUG_CLASS_TABLE.items():
        for name in names:
            needle = _norm(name)
            if not needle:
                continue
            pattern = r"(?<![a-z0-9])" + re.escape(needle).replace(r"\ ", r"[\s\-/]+") + r"(?![a-z0-9])"
            if re.search(pattern, normalized, flags=re.I):
                hits.add(class_name)
                break
    return hits


def contains_class_member(text: object, class_name: str) -> bool:
    return class_name in classes_for_text(text)
