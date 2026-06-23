"""
Pod Manager factory and exports.

Creates appropriate PodManager based on deployment mode.
"""

from typing import Literal

from app.pod_manager.base import PodManager, PodInfo, PodState
from app.pod_manager.docker import DockerPodManager
from app.pod_manager.k8s import K8sPodManager


def create_pod_manager(mode: Literal["docker", "kubernetes"] = "docker") -> PodManager:
    """
    Create PodManager based on deployment mode.

    Args:
        mode: Deployment mode ("docker" or "kubernetes")

    Returns:
        PodManager instance configured from settings

    Raises:
        ValueError: If mode is invalid
    """
    # Import settings here to avoid circular import
    from app.config import settings

    if mode == "docker":
        return DockerPodManager(
            agent_image=settings.agent_image,
            docker_network=settings.docker_network,
            data_root=settings.data_root,
            pod_memory_limit=settings.pod_memory_limit,
            pod_cpu_limit=settings.pod_cpu_limit,
            llm_profiles_json=settings.llm_profiles_json,
            llm_default_profile_id=settings.llm_default_profile_id,
            llm_profiles_json_cloud=settings.llm_profiles_json_cloud,
            llm_profiles_json_local=settings.llm_profiles_json_local,
            llm_default_profile_id_cloud=settings.llm_default_profile_id_cloud,
            llm_default_profile_id_local=settings.llm_default_profile_id_local,
        )
    elif mode == "kubernetes":
        return K8sPodManager(
            namespace=settings.k8s_namespace,
            agent_image=settings.agent_image,
            k8s_pvc_name=settings.k8s_pvc_name,
            pod_memory_request=settings.pod_memory_request,
            pod_cpu_request=settings.pod_cpu_request,
            pod_memory_limit=settings.pod_memory_limit,
            pod_cpu_limit=str(settings.pod_cpu_limit),
            llm_profiles_json=settings.llm_profiles_json,
            llm_default_profile_id=settings.llm_default_profile_id,
            llm_profiles_json_cloud=settings.llm_profiles_json_cloud,
            llm_profiles_json_local=settings.llm_profiles_json_local,
            llm_default_profile_id_cloud=settings.llm_default_profile_id_cloud,
            llm_default_profile_id_local=settings.llm_default_profile_id_local,
        )
    else:
        raise ValueError(f"Invalid deployment mode: {mode}")


__all__ = [
    "PodManager",
    "PodInfo",
    "PodState",
    "DockerPodManager",
    "K8sPodManager",
    "create_pod_manager",
]
