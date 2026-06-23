from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


_REPO_ROOT = Path(__file__).resolve().parents[2]


def _maybe_env_file() -> str | None:
    """
    Locate the .env file to load, in priority order:
    1. ${ATOMS_DATA_ROOT}/.env  — user data dir (desktop/packaged mode)
    2. repo_root/.env           — developer checkout default
    Falls back to process env only if neither file is readable.
    """
    import os as _os
    candidates: list[Path] = []
    data_root = _os.environ.get("ATOMS_DATA_ROOT")
    if data_root:
        candidates.append(Path(data_root) / ".env")
    candidates.append(_REPO_ROOT / ".env")
    for p in candidates:
        try:
            if p.exists() and p.is_file():
                _ = p.open("r", encoding="utf-8").read(1)
                return str(p)
        except Exception:
            continue
    return None


class Settings(BaseSettings):
    """
    Phase 0 settings:
    - 使用 dotenv 作为本地开发的配置来源
    - 仅包含计划里要求的最小变量集
    """

    # 说明：Cursor 环境可能禁止写入 `.env.example`；因此样例文件放在 `backend/env.example`。
    # 实际运行仍从仓库根目录的 `.env` 加载（由开发者自行创建，不提交）。
    # IMPORTANT: env_file 需要与进程 cwd 无关，否则从不同目录启动会“读不到 .env”。
    model_config = SettingsConfigDict(env_file=_maybe_env_file(), env_file_encoding="utf-8", extra="ignore")

    app_env: str = Field(default="dev", alias="APP_ENV")

    # Project isolation: when set, Backend only serves this project
    project_id: str | None = Field(default=None, alias="PROJECT_ID")

    atoms_data_root: str = Field(default=str(_REPO_ROOT / ".atoms_data"), alias="ATOMS_DATA_ROOT")

    # Legacy single-model config (kept for backward compatibility)
    llm_base_url: str | None = Field(default=None, alias="LLM_BASE_URL")
    llm_model: str | None = Field(default=None, alias="LLM_MODEL")
    dashscope_api_key: str | None = Field(default=None, alias="DASHSCOPE_API_KEY")

    vision_base_url: str | None = Field(default=None, alias="VISION_BASE_URL")
    vision_model: str | None = Field(default=None, alias="VISION_MODEL")
    vision_api_key: str | None = Field(default=None, alias="VISION_API_KEY")
    vision_temperature: float = Field(default=0.2, alias="VISION_TEMPERATURE")

    # Web search (search-augmented LLM, via the official dashscope SDK / native protocol,
    # which returns traceable sources). SEARCH_BASE_URL is an OPTIONAL region override for the
    # SDK base url (e.g. https://dashscope.aliyuncs.com/api/v1 or the -intl host); leave unset
    # for the SDK default. Model must be available on your account & support web search
    # (e.g. qwen-flash / qwen-plus; note qwen3.5-flash naming may be unavailable -> "url error").
    search_base_url: str | None = Field(default=None, alias="SEARCH_BASE_URL")
    search_model: str | None = Field(default=None, alias="SEARCH_MODEL")
    search_api_key: str | None = Field(default=None, alias="SEARCH_API_KEY")
    search_temperature: float = Field(default=0.2, alias="SEARCH_TEMPERATURE")

    # Text-to-image / image edit (GenerateImage / Wan 2.7 via DashScope multimodal-generation API)
    image_gen_base_url: str | None = Field(
        default="https://dashscope.aliyuncs.com/api/v1",
        alias="IMAGE_GEN_BASE_URL",
    )
    image_gen_model: str | None = Field(default="wan2.7-image", alias="IMAGE_GEN_MODEL")
    image_gen_api_key: str | None = Field(default=None, alias="IMAGE_GEN_API_KEY")
    image_gen_default_size: str = Field(default="2K", alias="IMAGE_GEN_DEFAULT_SIZE")
    image_gen_timeout_s: float = Field(default=300.0, alias="IMAGE_GEN_TIMEOUT_S")

    # LaunchPad integration
    launchpad_base_url: str = Field(default="http://localhost:8001", alias="LAUNCHPAD_BASE_URL")
    launchpad_service_token: str | None = Field(default=None, alias="LAUNCHPAD_SERVICE_TOKEN")

    # Auth (JWT)
    jwt_secret: str = Field(default="dev-insecure-change-me", alias="JWT_SECRET")
    jwt_expire_minutes: int = Field(default=24 * 60, alias="JWT_EXPIRE_MINUTES")

    # Bash tool: hard upper bound when the model omits timeout_s (prevents hung runs).
    bash_default_timeout_s: float = Field(default=300.0, alias="BASH_DEFAULT_TIMEOUT_S")

    # LLM runtime knobs (tunable via .env)
    llm_timeout_s: float = Field(default=60.0, alias="LLM_TIMEOUT_S")
    # Transient-failure retries (429 / 5xx / timeout / connection). 0 disables.
    llm_max_retries: int = Field(default=2, alias="LLM_MAX_RETRIES")
    llm_retry_base_delay_s: float = Field(default=0.5, alias="LLM_RETRY_BASE_DELAY_S")
    # NOTE: When using LLM profiles, max_tokens/temperature are profile-level defaults.
    # These remain for backward compatibility (single-model mode).
    llm_max_tokens: int = Field(default=512, alias="LLM_MAX_TOKENS")
    llm_temperature: float = Field(default=0.2, alias="LLM_TEMPERATURE")
    llm_temperature_structured: float = Field(default=0.0, alias="LLM_TEMPERATURE_STRUCTURED")

    # Tool parallelism: let the model emit multiple tool_calls per turn; the runner runs
    # parallel-safe calls concurrently (capped by agent_max_parallel_tools). Set
    # AGENT_PARALLEL_TOOL_CALLS=false to fall back to one-call-per-turn if a provider rejects it.
    agent_parallel_tool_calls: bool = Field(default=True, alias="AGENT_PARALLEL_TOOL_CALLS")
    agent_max_parallel_tools: int = Field(default=8, alias="AGENT_MAX_PARALLEL_TOOLS")

    # Grep/Glob safety bounds (prevent ReDoS / memory / time blowups).
    grep_max_file_bytes: int = Field(default=2_097_152, alias="GREP_MAX_FILE_BYTES")  # 2 MiB
    grep_max_line_chars: int = Field(default=5000, alias="GREP_MAX_LINE_CHARS")
    grep_max_files: int = Field(default=5000, alias="GREP_MAX_FILES")
    grep_total_timeout_s: float = Field(default=10.0, alias="GREP_TOTAL_TIMEOUT_S")
    grep_match_timeout_s: float = Field(default=2.0, alias="GREP_MATCH_TIMEOUT_S")
    glob_max_results: int = Field(default=1000, alias="GLOB_MAX_RESULTS")
    glob_max_entries: int = Field(default=50000, alias="GLOB_MAX_ENTRIES")

    # LLM profiles (single source of truth).
    llm_profiles_json: str | None = Field(default=None, alias="LLM_PROFILES_JSON")
    # Backward compatibility: split configs are merged when LLM_PROFILES_JSON is empty.
    llm_profiles_json_cloud: str | None = Field(default=None, alias="LLM_PROFILES_JSON_CLOUD")
    llm_profiles_json_local: str | None = Field(default=None, alias="LLM_PROFILES_JSON_LOCAL")
    llm_default_profile_id_cloud: str | None = Field(default=None, alias="LLM_DEFAULT_PROFILE_ID_CLOUD")
    llm_default_profile_id_local: str | None = Field(default=None, alias="LLM_DEFAULT_PROFILE_ID_LOCAL")
    llm_default_profile_id: str | None = Field(default=None, alias="LLM_DEFAULT_PROFILE_ID")

    # Context assembly
    context_history_limit: int = Field(default=500, alias="CONTEXT_HISTORY_LIMIT")

    # Auto-compact (token-based trigger; LLM-driven summarization is the only length governance)
    # Defaults are tuned for modern long-context models (>= 128K tokens).
    compact_trigger_tokens: int = Field(default=128_000, alias="COMPACT_TRIGGER_TOKENS")
    compact_target_tokens: int = Field(default=25_000, alias="COMPACT_TARGET_TOKENS")
    compact_keep_max_tokens: int = Field(default=30_000, alias="COMPACT_KEEP_MAX_TOKENS")

    compact_keep_turns: int = Field(default=20, alias="COMPACT_KEEP_TURNS")
    compact_max_per_turn: int = Field(default=1, alias="COMPACT_MAX_PER_TURN")

    # Budgeter (char-based heuristic, Phase 2.5)
    budget_max_chars: int = Field(default=24000, alias="BUDGET_MAX_CHARS")
    budget_pinned_ratio: float = Field(default=0.15, alias="BUDGET_PINNED_RATIO")
    budget_state_ratio: float = Field(default=0.15, alias="BUDGET_STATE_RATIO")
    budget_history_ratio: float = Field(default=0.40, alias="BUDGET_HISTORY_RATIO")
    budget_summary_ratio: float = Field(default=0.20, alias="BUDGET_SUMMARY_RATIO")
    budget_user_ratio: float = Field(default=0.10, alias="BUDGET_USER_RATIO")

    # LLM Trace (Debug interactions)
    llm_trace_enabled: bool = Field(default=True, alias="LLM_TRACE_ENABLED")
    llm_trace_max_events: int = Field(default=200, alias="LLM_TRACE_MAX_EVENTS")
    llm_trace_max_payload_bytes: int = Field(default=1_000_000, alias="LLM_TRACE_MAX_PAYLOAD_BYTES")

settings = Settings()


class LLMProfile(BaseModel):
    id: str
    label: str | None = None
    base_url: str
    api_key: str = ""
    model: str
    temperature: float = 0.2
    # None means "do not send max_tokens", letting provider/vLLM decide.
    max_tokens: int | None = None
    temperature_structured: float = 0.0
    provider: str | None = None
    # Per-profile extra_body, sent as-is to provider/vLLM.
    extra_body: dict[str, Any] | None = None


def _profiles_from_json(raw: str) -> list[LLMProfile]:
    try:
        obj = json.loads(raw)
    except Exception as e:
        raise ValueError(f"invalid_LLM_PROFILES_JSON_PROVIDER:{e}") from e
    if not isinstance(obj, list):
        raise ValueError("invalid_LLM_PROFILES_JSON_PROVIDER:expected_list")
    out: list[LLMProfile] = []
    for i, item in enumerate(obj):
        if not isinstance(item, dict):
            raise ValueError(f"invalid_LLM_PROFILES_JSON_PROVIDER:item_{i}_not_object")
        out.append(LLMProfile.model_validate(item))
    # ensure unique ids
    seen: set[str] = set()
    for p in out:
        if p.id in seen:
            raise ValueError(f"invalid_LLM_PROFILES_JSON_PROVIDER:duplicate_id:{p.id}")
        seen.add(p.id)
    return out


def _merged_profiles_from_split_jsons() -> dict[str, LLMProfile]:
    """Merge CLOUD then LOCAL profile lists; duplicate ids across lists are invalid."""
    merged: list[LLMProfile] = []
    seen: set[str] = set()
    for raw in (settings.llm_profiles_json_cloud, settings.llm_profiles_json_local):
        if not (raw and str(raw).strip()):
            continue
        for p in _profiles_from_json(raw):
            if p.id in seen:
                raise ValueError(
                    f"invalid_LLM_PROFILES_MERGE:duplicate_id_across_cloud_local:{p.id}"
                )
            seen.add(p.id)
            merged.append(p)
    return {p.id: p for p in merged}


# Runtime override set by the settings API — takes priority over .env content.
# Allows profile changes to take effect immediately without restarting the process.
_runtime_profiles: dict[str, LLMProfile] | None = None


def set_runtime_profiles(profiles: list[LLMProfile]) -> None:
    global _runtime_profiles
    _runtime_profiles = {p.id: p for p in profiles}


def get_llm_profiles() -> dict[str, LLMProfile]:
    """
    Returns id -> profile.
    Priority:
    0) Runtime override (set via settings API, survives until process restart)
    1) LLM_PROFILES_JSON (single source)
    2) Backward compatibility: merged LLM_PROFILES_JSON_CLOUD + LLM_PROFILES_JSON_LOCAL
    3) Legacy single-model: LLM_BASE_URL / LLM_MODEL / DASHSCOPE_API_KEY
    """
    if _runtime_profiles is not None:
        return dict(_runtime_profiles)

    if settings.llm_profiles_json:
        profiles = _profiles_from_json(settings.llm_profiles_json)
        return {p.id: p for p in profiles}

    if not settings.llm_profiles_json:
        return _merged_profiles_from_split_jsons()

    if settings.llm_base_url and settings.llm_model and settings.dashscope_api_key:
        p = LLMProfile(
            id="default",
            label="Default",
            base_url=settings.llm_base_url,
            api_key=settings.dashscope_api_key,
            model=settings.llm_model,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            temperature_structured=settings.llm_temperature_structured,
        )
        return {p.id: p}

    return {}


def get_active_llm_profiles() -> dict[str, LLMProfile]:
    """Returns all configured profiles."""
    return get_llm_profiles()


def get_default_llm_profile_id() -> str | None:
    profiles = get_active_llm_profiles()
    if not profiles:
        return None
    preferred = settings.llm_default_profile_id or None
    if not preferred:
        for cand in (settings.llm_default_profile_id_cloud, settings.llm_default_profile_id_local):
            if cand:
                preferred = cand
                break
    if preferred and preferred in profiles:
        return preferred
    # first profile (stable order only guaranteed for JSON; dict keeps insertion)
    return next(iter(profiles.keys()))


def get_llm_profile(profile_id: str | None) -> LLMProfile | None:
    profiles = get_active_llm_profiles()
    if not profiles:
        return None
    if isinstance(profile_id, str) and profile_id.strip():
        p = profiles.get(profile_id)
        if p is not None:
            return p
    default_id = get_default_llm_profile_id()
    if default_id and default_id in profiles:
        return profiles[default_id]
    return next(iter(profiles.values()))


def public_llm_profiles() -> list[dict[str, Any]]:
    """
    Public view for frontend: exclude secrets.
    """
    out: list[dict[str, Any]] = []
    for p in get_active_llm_profiles().values():
        out.append(
            {
                "id": p.id,
                "label": p.label or p.id,
                "base_url": p.base_url,
                "model": p.model,
                "temperature": p.temperature,
                "max_tokens": p.max_tokens,
            }
        )
    return out
