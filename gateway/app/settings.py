"""Gateway configuration settings."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _maybe_env_file() -> Optional[str]:
    p = _REPO_ROOT / ".env"
    try:
        if p.exists() and p.is_file():
            _ = p.open("r", encoding="utf-8").read(1)
            return str(p)
    except Exception:
        return None
    return None


class LifecycleConfig:
    """Configuration for Pod lifecycle management."""
    
    idle_timeout: int = 600       # Seconds before idle pod enters COOLING (10 min)
    cooling_period: int = 30      # Seconds in COOLING before destruction (30 sec)
    gc_interval: int = 60         # Seconds between GC cycles (1 min)
    max_pods: int = 100           # Maximum number of concurrent pods


class GatewaySettings(BaseSettings):
    """Gateway settings - reuses backend settings for compatibility."""

    model_config = SettingsConfigDict(
        env_file=_maybe_env_file(),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    app_env: str = Field(default="dev", alias="APP_ENV")
    atoms_data_root: str = Field(default=str(_REPO_ROOT / ".atoms_data"), alias="ATOMS_DATA_ROOT")
    
    # JWT (must match backend)
    jwt_secret: str = Field(default="dev-insecure-change-me", alias="JWT_SECRET")
    jwt_expire_minutes: int = Field(default=24 * 60, alias="JWT_EXPIRE_MINUTES")

    # Backend proxy
    backend_base_url: str = Field(default="http://localhost:8000", alias="BACKEND_BASE_URL")
    
    # Gateway server
    gateway_host: str = Field(default="0.0.0.0", alias="GATEWAY_HOST")
    gateway_port: int = Field(default=8080, alias="GATEWAY_PORT")

    # CORS
    cors_origins: str = Field(default="http://localhost:3000", alias="CORS_ORIGINS")

    # Internal security (optional)
    internal_secret: Optional[str] = Field(default=None, alias="INTERNAL_SECRET")

    # Proxy timeout
    proxy_timeout_seconds: float = Field(default=300.0, alias="PROXY_TIMEOUT_SECONDS")
    
    # Deployment mode
    deployment_mode: str = Field(default="docker", alias="DEPLOYMENT_MODE")
    
    # Docker-specific settings
    docker_network: str = Field(default="atoms-network", alias="DOCKER_NETWORK")
    docker_volume: str = Field(default="./data", alias="DOCKER_VOLUME")
    data_root: str = Field(default="./data", alias="DATA_ROOT")
    # Host-side log directory mounted into each agent backend container as /app/logs.
    agent_log_root: str = Field(default="", alias="AGENT_LOG_ROOT")
    
    # Agent Pod settings
    agent_image: str = Field(default="atoms-backend:latest", alias="AGENT_IMAGE")
    pod_memory_limit: str = Field(default="512m", alias="POD_MEMORY_LIMIT")
    pod_cpu_limit: float = Field(default=1.0, alias="POD_CPU_LIMIT")
    
    # LLM settings (single profile list)
    llm_profiles_json: str = Field(default="[]", alias="LLM_PROFILES_JSON")
    llm_default_profile_id: str = Field(default="", alias="LLM_DEFAULT_PROFILE_ID")
    # Backward compatibility split configs
    llm_profiles_json_cloud: str = Field(default="[]", alias="LLM_PROFILES_JSON_CLOUD")
    llm_profiles_json_local: str = Field(default="[]", alias="LLM_PROFILES_JSON_LOCAL")
    llm_default_profile_id_cloud: str = Field(default="", alias="LLM_DEFAULT_PROFILE_ID_CLOUD")
    llm_default_profile_id_local: str = Field(default="", alias="LLM_DEFAULT_PROFILE_ID_LOCAL")
    
    # Pod lifecycle
    lifecycle: LifecycleConfig = Field(default_factory=LifecycleConfig)

settings = GatewaySettings()
