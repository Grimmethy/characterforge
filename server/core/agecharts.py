"""Age chart loader and stage lookup.

Loads per-species JSON age charts from ``data/age-charts/``, validates them, and exposes a
stage lookup keyed by species + age.

Design:
  - The chart schema is strict: top-level keys ``species``, ``species_norm_lifespan``, ``stages``;
    each stage has ``id``, ``age_years``, ``prompt`` (with ``body``, ``face``, ``wear``);
    stage ages must follow 0-20 then step 5 to the max.
  - Validation runs at load time. A malformed file raises :class:`ValidationError` with the
    offending file path in the message so the sim can fail loudly rather than silently
    returning wrong stages.
  - Stage lookup is O(1) after loading: the loader builds a dict keyed by
    ``(species, age_years)`` for fast retrieval.
  - Mannequin reference paths are optional and not checked at load -- they are pointers, not
    required assets.

Usage::

    from server.core import agecharts

    agecharts.load_all()            # raises ValidationError on bad data
    stage = agecharts.get_stage("human", 25)
    assert stage["age_years"] == 25
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CHARTS_DIR = os.path.join(ROOT, "data", "age-charts")


class ValidationError(Exception):
    """Raised when an age chart file fails schema or pattern validation."""


_REQUIRED_TOP_KEYS = ("species", "species_norm_lifespan", "stages")
_REQUIRED_STAGE_KEYS = ("id", "age_years", "prompt")
_REQUIRED_PROMPT_KEYS = ("body", "face", "wear")


def _expected_stage_ages(max_lifespan: int) -> List[int]:
    """Return the sequence of ages a valid chart must contain.

    Pattern: every year 0..20, then every 5 years up to *max_lifespan* (inclusive).
    If *max_lifespan* <= 20 the chart only needs the 0..max_lifespan yearly stages.
    """
    if max_lifespan <= 20:
        return list(range(0, max_lifespan + 1))
    young = list(range(0, 21))
    old = list(range(21, max_lifespan + 1, 5))
    return young + old


def _validate_chart(raw: Dict[str, Any], path: str) -> Dict[str, Any]:
    """Validate a single parsed chart dict. Raises ValidationError on failure."""
    for key in _REQUIRED_TOP_KEYS:
        if key not in raw:
            raise ValidationError(f"{path}: missing required top-level key '{key}'")

    if not isinstance(raw["species"], str) or not raw["species"]:
        raise ValidationError(f"{path}: 'species' must be a non-empty string")

    lifespan = raw["species_norm_lifespan"]
    if not isinstance(lifespan, (int, float)) or lifespan <= 0:
        raise ValidationError(f"{path}: 'species_norm_lifespan' must be a positive number, got {lifespan!r}")
    lifespan = int(lifespan)

    stages = raw["stages"]
    if not isinstance(stages, list) or not stages:
        raise ValidationError(f"{path}: 'stages' must be a non-empty list")

    expected = _expected_stage_ages(lifespan)
    if len(stages) != len(expected):
        raise ValidationError(
            f"{path}: expected {len(expected)} stages (ages {expected[0]}..{expected[-1]}), "
            f"got {len(stages)}"
        )

    seen_ages: set = set()
    for i, stage in enumerate(stages):
        for key in _REQUIRED_STAGE_KEYS:
            if key not in stage:
                raise ValidationError(f"{path}: stage {i} missing required key '{key}'")

        if not isinstance(stage["id"], str) or not stage["id"]:
            raise ValidationError(f"{path}: stage {i} 'id' must be a non-empty string")
        if not isinstance(stage["age_years"], int) or stage["age_years"] < 0:
            raise ValidationError(f"{path}: stage {i} 'age_years' must be a non-negative int, got {stage['age_years']!r}")
        if stage["age_years"] in seen_ages:
            raise ValidationError(f"{path}: stage {i} duplicate age_years {stage['age_years']}")
        seen_ages.add(stage["age_years"])

        prompt = stage["prompt"]
        if not isinstance(prompt, dict):
            raise ValidationError(f"{path}: stage {i} 'prompt' must be an object")
        for pkey in _REQUIRED_PROMPT_KEYS:
            if pkey not in prompt or not isinstance(prompt[pkey], str):
                raise ValidationError(f"{path}: stage {i} 'prompt.{pkey}' must be a string")

    # Confirm exact age sequence.
    actual_ages = [s["age_years"] for s in stages]
    if actual_ages != expected:
        raise ValidationError(
            f"{path}: stage ages {actual_ages} do not match expected pattern "
            f"{expected} (0..20 then step 5 to {lifespan})"
        )

    # species field must match the file's implied species (basename without .json).
    implied = os.path.splitext(os.path.basename(path))[0]
    if raw["species"] != implied:
        raise ValidationError(
            f"{path}: 'species' ({raw['species']!r}) does not match filename ({implied!r})"
        )

    return raw


@dataclass(frozen=True)
class AgeChart:
    """A validated, loaded age chart for one species."""
    species: str
    species_norm_lifespan: int
    stages: List[Dict[str, Any]]
    by_age: Dict[int, Dict[str, Any]]

    def get_stage(self, age_years: int) -> Optional[Dict[str, Any]]:
        """Return the stage for *age_years* or None if out of range."""
        if not isinstance(age_years, int) or age_years < 0 or age_years > self.species_norm_lifespan:
            return None
        return self.by_age.get(age_years)


_charts: Dict[str, AgeChart] = {}
_loaded: bool = False


def _load_one(path: str) -> AgeChart:
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"{path}: failed to parse JSON: {exc}") from exc
    validated = _validate_chart(raw, path)
    stages = validated["stages"]
    by_age = {s["age_years"]: s for s in stages}
    return AgeChart(
        species=validated["species"],
        species_norm_lifespan=validated["species_norm_lifespan"],
        stages=stages,
        by_age=by_age,
    )


def load_all() -> Dict[str, AgeChart]:
    """Load every JSON chart in ``data/age-charts/``. Raises ValidationError on bad data."""
    global _charts, _loaded
    _charts = {}
    if not os.path.isdir(CHARTS_DIR):
        raise ValidationError(f"age chart directory not found: {CHARTS_DIR}")
    for fname in sorted(os.listdir(CHARTS_DIR)):
        if not fname.endswith(".json"):
            continue
        path = os.path.join(CHARTS_DIR, fname)
        chart = _load_one(path)
        _charts[chart.species] = chart
    _loaded = True
    return _charts


def get_stage(species: str, age_years: int) -> Optional[Dict[str, Any]]:
    """Return the stage for *species* at *age_years*, or None.

    Raises :class:`RuntimeError` if :func:`load_all` has not been called yet.
    """
    if not _loaded:
        raise RuntimeError("agecharts.load_all() must be called before get_stage()")
    chart = _charts.get(species)
    if chart is None:
        return None
    return chart.get_stage(age_years)


def list_species() -> List[str]:
    """Return the list of loaded species names."""
    if not _loaded:
        raise RuntimeError("agecharts.load_all() must be called before list_species()")
    return sorted(_charts.keys())


def get_chart(species: str) -> Optional[AgeChart]:
    """Return the full AgeChart for *species*, or None if not loaded."""
    if not _loaded:
        raise RuntimeError("agecharts.load_all() must be called before get_chart()")
    return _charts.get(species)
