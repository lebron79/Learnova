"""
Persisted Learnova Grading Model settings (admin dashboard).

Overrides env defaults in backend/var/grading_model.json while the API is running.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import settings as app_settings
from app.services.grader import DEFAULT_BORDERLINE_LOW, DEFAULT_CORRECT_THRESHOLD, GradingPolicy

log = logging.getLogger(__name__)

_STORE_PATH = Path(__file__).resolve().parents[2] / "var" / "grading_model.json"

_DEFAULTS: dict[str, Any] = {
    "model_version": "v1-hybrid",
    "borderline_low": DEFAULT_BORDERLINE_LOW,
    "full_credit": DEFAULT_CORRECT_THRESHOLD,
    "cross_encoder_enabled": False,
    "cross_encoder_weight": 0.5,
}


def _env_seed() -> dict[str, Any]:
    return {
        "model_version": str(getattr(app_settings, "GRADING_MODEL_VERSION", _DEFAULTS["model_version"])),
        "borderline_low": float(getattr(app_settings, "GRADING_BORDERLINE_LOW", _DEFAULTS["borderline_low"])),
        "full_credit": float(
            getattr(app_settings, "GRADING_FULL_CREDIT_THRESHOLD", _DEFAULTS["full_credit"])
        ),
        "cross_encoder_enabled": bool(
            getattr(app_settings, "GRADING_CROSS_ENCODER_ENABLED", _DEFAULTS["cross_encoder_enabled"])
        ),
        "cross_encoder_weight": float(
            getattr(app_settings, "GRADING_CROSS_ENCODER_WEIGHT", _DEFAULTS["cross_encoder_weight"])
        ),
    }


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


def load_config_dict() -> dict[str, Any]:
    base = {**_DEFAULTS, **_env_seed()}
    if not _STORE_PATH.exists():
        return base
    try:
        raw = json.loads(_STORE_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            base.update(raw)
    except Exception as exc:
        log.warning("Could not read %s: %s", _STORE_PATH, exc)
    base["cross_encoder_weight"] = _clamp01(base.get("cross_encoder_weight", 0.5))
    base["borderline_low"] = _clamp01(base.get("borderline_low", DEFAULT_BORDERLINE_LOW))
    base["full_credit"] = _clamp01(base.get("full_credit", DEFAULT_CORRECT_THRESHOLD))
    if base["full_credit"] <= base["borderline_low"]:
        base["full_credit"] = min(1.0, base["borderline_low"] + 0.05)
    return base


def get_active_policy() -> GradingPolicy:
    d = load_config_dict()
    return GradingPolicy(
        borderline_low=float(d["borderline_low"]),
        full_credit=float(d["full_credit"]),
        cross_encoder_enabled=bool(d["cross_encoder_enabled"]),
        cross_encoder_weight=_clamp01(d["cross_encoder_weight"]),
        model_version=str(d.get("model_version", "v1-hybrid")),
    )


def get_dashboard_config() -> dict[str, Any]:
    d = load_config_dict()
    return {
        "model_version": str(d.get("model_version", "v1-hybrid")),
        "borderline_low": float(d["borderline_low"]),
        "full_credit": float(d["full_credit"]),
        "cross_encoder_enabled": bool(d["cross_encoder_enabled"]),
        "cross_encoder_weight": float(d["cross_encoder_weight"]),
        "embedding_model": str(app_settings.EMBEDDING_MODEL),
        "reranker_model": str(app_settings.RERANKER_MODEL),
        "updated_at": d.get("updated_at"),
    }


def save_config(
    *,
    borderline_low: float | None = None,
    full_credit: float | None = None,
    cross_encoder_enabled: bool | None = None,
    cross_encoder_weight: float | None = None,
) -> dict[str, Any]:
    current = load_config_dict()
    if borderline_low is not None:
        current["borderline_low"] = _clamp01(borderline_low)
    if full_credit is not None:
        current["full_credit"] = _clamp01(full_credit)
    if cross_encoder_enabled is not None:
        current["cross_encoder_enabled"] = bool(cross_encoder_enabled)
    if cross_encoder_weight is not None:
        current["cross_encoder_weight"] = _clamp01(cross_encoder_weight)
    if current["full_credit"] <= current["borderline_low"]:
        raise ValueError("full_credit must be greater than borderline_low")

    current["updated_at"] = datetime.now(timezone.utc).isoformat()
    _STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _STORE_PATH.write_text(json.dumps(current, indent=2), encoding="utf-8")
    log.info("Grading model settings saved to %s", _STORE_PATH)
    return get_dashboard_config()
