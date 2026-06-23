"""
Gateway configuration management.

Loads configuration from environment variables with sensible defaults.
"""

import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from app.lifecycle import LifecycleConfig


@dataclass
class Settings:
    """Gateway configuration settings."""

    # Deployment mode
    deployment_mode: Literal["docker", "kubernetes"] = field(
        default_factory=lambda: os.getenv("DEPLOYMENT_MODE", "docker")
    )

    # Docker settings
    docker_network: str = field(
        default_factory=lambda: os.getenv("DOCKER_NETWORK", "atoms-network")
    )
    docker_volume: str = field(
        default_factory=lambda: os.getenv("DOCKER_VOLUME", "atoms-data")
    )
    agent_image: str = field(
        default_factory=lambda: os.getenv("AGENT_IMAGE", "atoms-backend:latest")
    )

    # Data settings
    data_root: str = field(
        default_factory=lambda: os.getenv("DATA_ROOT", "/app/data")
    )

    # Host-side log directory mounted into each agent backend container as /app/logs
    agent_log_root: str = field(
        default_factory=lambda: os.getenv("AGENT_LOG_ROOT", "")
    )

    # Pod resource limits
    pod_memory_limit: str = field(
        default_factory=lambda: os.getenv("POD_MEMORY_LIMIT", "4g")
    )
    pod_cpu_limit: float = field(
        default_factory=lambda: float(os.getenv("POD_CPU_LIMIT", "2"))
    )

    # K8s settings
    k8s_namespace: str = field(
        default_factory=lambda: os.getenv("K8S_NAMESPACE", "default")
    )
    k8s_pvc_name: str = field(
        default_factory=lambda: os.getenv("K8S_PVC_NAME", "atoms-data-pvc")
    )
    pod_memory_request: str = field(
        default_factory=lambda: os.getenv("POD_MEMORY_REQUEST", "2Gi")
    )
    pod_cpu_request: str = field(
        default_factory=lambda: os.getenv("POD_CPU_REQUEST", "1")
    )

    # LLM configuration (single profile list, passed to Agent Pods)
    llm_profiles_json: str = field(
        default_factory=lambda: os.getenv("LLM_PROFILES_JSON", "[]")
    )
    llm_default_profile_id: str = field(
        default_factory=lambda: os.getenv("LLM_DEFAULT_PROFILE_ID", "")
    )
    # Backward compatibility split configs (merged when LLM_PROFILES_JSON is empty)
    llm_profiles_json_cloud: str = field(
        default_factory=lambda: os.getenv("LLM_PROFILES_JSON_CLOUD", "[]")
    )
    llm_profiles_json_local: str = field(
        default_factory=lambda: os.getenv("LLM_PROFILES_JSON_LOCAL", "[]")
    )
    llm_default_profile_id_cloud: str = field(
        default_factory=lambda: os.getenv("LLM_DEFAULT_PROFILE_ID_CLOUD", "")
    )
    llm_default_profile_id_local: str = field(
        default_factory=lambda: os.getenv("LLM_DEFAULT_PROFILE_ID_LOCAL", "")
    )

    # Lifecycle configuration
    lifecycle: "LifecycleConfig" = field(default_factory=lambda: _create_lifecycle_config())

    # Shutdown configuration
    graceful_shutdown_timeout: float = field(
        default_factory=lambda: float(os.getenv("GRACEFUL_SHUTDOWN_TIMEOUT", "10.0"))
    )

    # Default backend pod for global API requests (without project_id)
    default_backend_project_id: str = field(
        default_factory=lambda: os.getenv("DEFAULT_BACKEND_PROJECT_ID", "default")
    )

    # Proxy request timeout (seconds)
    proxy_timeout: float = field(
        default_factory=lambda: float(os.getenv("PROXY_TIMEOUT", "300.0"))
    )

    # App environment: dev skips auth, prod enables IAM JWT verification
    app_env: str = field(
        default_factory=lambda: os.getenv("APP_ENV", "dev")
    )

    # IAM integration (see iam-server/.env)
    iam_base_url: str = field(
        default_factory=lambda: os.getenv("IAM_BASE_URL", "http://localhost:8000")
    )
    iam_jwt_secret_key: str = field(
        default_factory=lambda: os.getenv("JWT_SECRET_KEY", "").strip()
    )
    iam_jwt_algorithm: str = field(
        default_factory=lambda: os.getenv("IAM_JWT_ALGORITHM", "HS256")
    )

    # Dev mode synthetic user (when auth_enabled is False)
    dev_tenant_id: str = field(
        default_factory=lambda: os.getenv("DEV_TENANT_ID", "dev-tenant")
    )
    dev_member_id: str = field(
        default_factory=lambda: os.getenv("DEV_MEMBER_ID", "dev-member-1")
    )

    @property
    def auth_enabled(self) -> bool:
        override = os.getenv("AUTH_ENABLED", "").strip().lower()
        if override in ("1", "true", "yes", "on"):
            return True
        if override in ("0", "false", "no", "off"):
            return False
        return self.app_env == "prod"


def _create_lifecycle_config() -> "LifecycleConfig":
    """Create LifecycleConfig instance (delayed import to avoid circular dependency)."""
    from app.lifecycle import LifecycleConfig
    return LifecycleConfig(
        idle_timeout=int(os.getenv("IDLE_TIMEOUT", "600")),
        cooling_period=int(os.getenv("COOLING_PERIOD", "30")),
        gc_interval=int(os.getenv("GC_INTERVAL", "60")),
        max_pods=int(os.getenv("MAX_PODS", "100")),
    )


# Global settings instance
settings = Settings()
