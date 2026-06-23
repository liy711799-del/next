"""Unit tests for unified LLM profiles config (no network)."""
from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

import pytest

import app.settings as settings_mod
from app.settings import LLMProfile

_PROFILES = (
    '[{"id":"c","label":"C","base_url":"https://example.com/v1","api_key":"sk","model":"m1","temperature":0.1},'
    '{"id":"l","label":"L","base_url":"http://127.0.0.1:9999/v1","model":"m2","temperature":0.1}]'
)


def test_get_llm_profiles_from_unified_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json", None)
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json", _PROFILES)
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json_cloud", "[]")
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json_local", "[]")
    monkeypatch.setattr(settings_mod.settings, "llm_base_url", None)
    monkeypatch.setattr(settings_mod.settings, "llm_model", None)
    monkeypatch.setattr(settings_mod.settings, "dashscope_api_key", None)
    out = settings_mod.get_llm_profiles()
    assert set(out) == {"c", "l"}


def test_get_llm_profiles_allows_missing_max_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    local_without_max_tokens = (
        '[{"id":"l2","label":"L2","base_url":"http://127.0.0.1:9999/v1","api_key":"",'
        '"model":"m2","temperature":0.1}]'
    )
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json", None)
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json", local_without_max_tokens)
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json_cloud", "[]")
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json_local", "[]")
    monkeypatch.setattr(settings_mod.settings, "llm_base_url", None)
    monkeypatch.setattr(settings_mod.settings, "llm_model", None)
    monkeypatch.setattr(settings_mod.settings, "dashscope_api_key", None)
    out = settings_mod.get_llm_profiles()
    assert set(out) == {"l2"}
    assert out["l2"].max_tokens is None


def test_get_llm_profiles_split_jsons_compat_merge(monkeypatch: pytest.MonkeyPatch) -> None:
    cloud = (
        '[{"id":"c","label":"C","base_url":"https://example.com/v1","api_key":"sk","model":"m1","temperature":0.1}]'
    )
    local = (
        '[{"id":"l","label":"L","base_url":"http://127.0.0.1:9999/v1","model":"m2","temperature":0.1}]'
    )
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json", None)
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json_cloud", cloud)
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json_local", local)
    monkeypatch.setattr(settings_mod.settings, "llm_base_url", None)
    monkeypatch.setattr(settings_mod.settings, "llm_model", None)
    monkeypatch.setattr(settings_mod.settings, "dashscope_api_key", None)
    out = settings_mod.get_llm_profiles()
    assert set(out) == {"c", "l"}
    assert list(out.keys()) == ["c", "l"]


def test_get_llm_profiles_both_rejects_duplicate_id(monkeypatch: pytest.MonkeyPatch) -> None:
    cloud = (
        '[{"id":"c","label":"C","base_url":"https://example.com/v1","api_key":"sk","model":"m1","temperature":0.1}]'
    )
    dup_local = (
        '[{"id":"c","label":"Dup","base_url":"http://127.0.0.1:1/v1","api_key":"",'
        '"model":"m2","temperature":0.1,"max_tokens":100}]'
    )
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json", None)
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json_cloud", cloud)
    monkeypatch.setattr(settings_mod.settings, "llm_profiles_json_local", dup_local)
    monkeypatch.setattr(settings_mod.settings, "llm_base_url", None)
    monkeypatch.setattr(settings_mod.settings, "llm_model", None)
    monkeypatch.setattr(settings_mod.settings, "dashscope_api_key", None)
    with pytest.raises(ValueError, match="duplicate_id_across_cloud_local"):
        settings_mod.get_llm_profiles()


def test_llm_profile_keeps_provider_field_optional() -> None:
    p = LLMProfile(id="z", label="z", base_url="http://127.0.0.1:1/v1", model="m")
    assert p.provider is None
