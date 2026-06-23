"""
DockerPodManager - Docker-based Pod management.

Manages Agent Pods as Docker containers using the Docker SDK.
"""

import asyncio
import logging
import os
from typing import Optional

import aiohttp
import docker
from docker.errors import NotFound, APIError

from app.pod_manager.base import PodManager, PodInfo, PodState

logger = logging.getLogger(__name__)


class DockerPodManagerError(Exception):
    """Base exception for DockerPodManager errors."""
    pass


class PortMappingError(DockerPodManagerError):
    """Raised when port mapping cannot be retrieved."""
    pass


class DockerPodManager(PodManager):
    """
    Docker-based Pod manager.

    Creates and manages Docker containers as Agent Pods.
    Each container runs the Backend image with PROJECT_ID environment variable.
    """

    # Constants for configuration
    CONTAINER_PORT = 8000
    CONTAINER_PORT_KEY = "8000/tcp"
    LOCALHOST = "127.0.0.1"
    HEALTH_CHECK_PATH = "/health"
    HEALTH_CHECK_INTERVAL = 2  # seconds
    
    # Container creation retry configuration
    MAX_CREATE_RETRIES = 2
    CLEANUP_WAIT_SECONDS = 0.5
    CONFLICT_RETRY_WAIT_SECONDS = 1.0

    def _is_running_in_container(self) -> bool:
        """
        Check if Gateway is running inside a Docker container.
        
        Returns:
            True if running in container, False otherwise.
        """
        import os
        # Check for common container indicators
        return os.path.exists("/.dockerenv") or os.environ.get("DOCKER_CONTAINER") == "true"

    def __init__(
        self,
        agent_image: str = "atoms-backend:latest",
        docker_network: str = "atoms-network",
        docker_volume: str = "atoms-data",
        data_root: str = "/app/data",
        pod_memory_limit: str = "4g",
        pod_cpu_limit: float = 2.0,
        llm_profiles_json: str = "[]",
        llm_default_profile_id: str = "",
        llm_provider: str = "cloud",
        llm_profiles_json_cloud: str = "[]",
        llm_profiles_json_local: str = "[]",
        llm_default_profile_id_cloud: str = "",
        llm_default_profile_id_local: str = "",
        agent_log_root: str = "",
    ) -> None:
        """
        Initialize DockerPodManager.

        Args:
            agent_image: Docker image for Agent Pods.
            docker_network: Docker network name for container communication.
            docker_volume: Docker volume name for data persistence.
            data_root: Host path for data volume.
            pod_memory_limit: Memory limit for containers (e.g., "4g").
            pod_cpu_limit: CPU limit for containers (e.g., 2.0).
            llm_profiles_json: Legacy unified LLM profiles JSON string.
            llm_default_profile_id: Legacy default LLM profile ID.
            llm_provider: Active provider (cloud | local | both).
            llm_profiles_json_cloud: Cloud LLM profiles JSON string.
            llm_profiles_json_local: Local LLM profiles JSON string.
            llm_default_profile_id_cloud: Default cloud LLM profile ID.
            llm_default_profile_id_local: Default local LLM profile ID.
            agent_log_root: Host-side log directory to mount into the container.
        """
        self._client = docker.from_env()
        self._agent_image = agent_image
        self._network = docker_network
        self._volume = docker_volume
        self._data_root = data_root
        self._memory_limit = pod_memory_limit
        self._cpu_limit = pod_cpu_limit
        self._llm_profiles_json = llm_profiles_json
        self._llm_default_profile_id = llm_default_profile_id
        self._llm_provider = llm_provider
        self._llm_profiles_json_cloud = llm_profiles_json_cloud
        self._llm_profiles_json_local = llm_profiles_json_local
        self._llm_default_profile_id_cloud = llm_default_profile_id_cloud
        self._llm_default_profile_id_local = llm_default_profile_id_local
        self._agent_log_root = agent_log_root  # host-side log dir, mounted as /app/logs

        # In-memory state tracking (synced with Docker state)
        self._pods: dict[str, PodInfo] = {}

    def _container_name(self, project_id: str) -> str:
        """
        Generate container name from project ID.

        Args:
            project_id: The project identifier.

        Returns:
            Sanitized container name.
        """
        safe_id = project_id.replace("/", "-").replace(":", "-")
        return f"atoms-agent-{safe_id}"

    def _extract_host_port(self, container) -> str:
        """
        Extract host port from container port mapping.

        Args:
            container: Docker container object.

        Returns:
            Host port number as string.

        Raises:
            PortMappingError: If port mapping cannot be retrieved.
        """
        ports = container.ports
        if not ports:
            raise PortMappingError(
                f"Container {container.name} has no port mappings"
            )

        port_info = ports.get(self.CONTAINER_PORT_KEY)
        if not port_info or not isinstance(port_info, list) or len(port_info) == 0:
            raise PortMappingError(
                f"Container {container.name} port {self.CONTAINER_PORT_KEY} "
                f"not mapped. Port info: {ports}"
            )

        host_port = port_info[0].get("HostPort")
        if not host_port:
            raise PortMappingError(
                f"Container {container.name} has no HostPort. "
                f"Port info: {port_info[0]}"
            )

        return host_port

    def _build_endpoint(self, container) -> str:
        """
        Build endpoint URL from container.

        Args:
            container: Docker container object.

        Returns:
            Endpoint URL:
            - If Gateway is in container: http://CONTAINER_NAME:8000 (Docker DNS)
            - If Gateway is on host: http://127.0.0.1:HOST_PORT (port mapping)

        Raises:
            PortMappingError: If port mapping cannot be retrieved (host mode).
        """
        # If Gateway is running in a container, use container name with Docker DNS
        if self._is_running_in_container():
            # Docker DNS automatically resolves container names within the same network
            container_name = container.name
            logger.info(
                f"Gateway in container mode: using Docker DNS for {container_name} "
                f"on network {self._network}"
            )
            return f"http://{container_name}:{self.CONTAINER_PORT}"
        
        # If Gateway is running on host, use localhost with mapped port
        host_port = self._extract_host_port(container)
        logger.debug(f"Gateway in host mode: using localhost:{host_port}")
        return f"http://{self.LOCALHOST}:{host_port}"

    def _container_to_pod_info(
        self,
        container,
        project_id: str,
        state: PodState,
    ) -> PodInfo:
        """
        Convert Docker container to PodInfo.

        Args:
            container: Docker container object.
            project_id: The project identifier.
            state: Pod state.

        Returns:
            PodInfo object.

        Raises:
            PortMappingError: If endpoint cannot be determined.
        """
        import time
        from dateutil import parser as date_parser
        
        endpoint = self._build_endpoint(container)
        
        # Extract created_at timestamp from container
        # Docker returns ISO 8601 format like "2026-01-29T03:44:17.194447204Z"
        created_at = time.time()  # Default to now
        try:
            created_str = container.attrs.get("Created", "")
            if created_str:
                created_dt = date_parser.parse(created_str)
                created_at = created_dt.timestamp()
        except Exception as e:
            logger.warning(
                f"Failed to parse container created time for {project_id}: {e}, "
                f"using current time"
            )
        
        return PodInfo(
            project_id=project_id,
            state=state,
            endpoint=endpoint,
            created_at=created_at,
            container_id=container.id,
        )

    def _is_conflict_error(self, error: APIError) -> bool:
        """
        Check if APIError is a container name conflict (409).
        
        Args:
            error: Docker APIError to check.
            
        Returns:
            True if error is a 409 Conflict, False otherwise.
        """
        return (
            hasattr(error, "response") and
            hasattr(error.response, "status_code") and
            error.response.status_code == 409
        )

    def _build_container_config(
        self,
        project_id: str,
        container_name: str,
        extra_labels: Optional[dict[str, str]] = None,
    ) -> dict:
        """
        Build container configuration dictionary.
        
        Args:
            project_id: The project identifier.
            container_name: Name for the container.
            extra_labels: Additional labels for the container.
            
        Returns:
            Dictionary of container configuration parameters.
        """
        labels = {
            "atoms.project_id": project_id,
            "atoms.managed": "true",
        }
        if extra_labels:
            labels.update(extra_labels)

        # Build volumes: always mount data volume; mount log dir if configured.
        volumes: dict = {
            self._volume: {
                "bind": "/app/data",
                "mode": "rw"
            }
        }
        if self._agent_log_root:
            import pathlib
            pathlib.Path(self._agent_log_root).mkdir(parents=True, exist_ok=True)
            volumes[self._agent_log_root] = {
                "bind": "/app/logs",
                "mode": "rw"
            }

        environment: dict = {
            "PROJECT_ID": project_id,
            "ATOMS_DATA_ROOT": "/app/data",
            "LLM_PROVIDER": self._llm_provider,
            "LLM_PROFILES_JSON": self._llm_profiles_json,
            "LLM_DEFAULT_PROFILE_ID": self._llm_default_profile_id,
            "LAUNCHPAD_BASE_URL": os.environ.get("LAUNCHPAD_BASE_URL", "http://api-service:8000"),
        }
        if self._agent_log_root:
            environment["LOG_DIR"] = "/app/logs"

        return {
            "image": self._agent_image,
            "name": container_name,
            "detach": True,
            "network": self._network,
            "ports": {self.CONTAINER_PORT_KEY: None},
            "volumes": volumes,
            "environment": environment,
            "mem_limit": self._memory_limit,
            "nano_cpus": int(self._cpu_limit * 1e9),
            "labels": labels,
        }

    async def _cleanup_existing_container(
        self,
        container_name: str,
        project_id: str,
    ) -> None:
        """
        Remove existing non-running container.
        
        Args:
            container_name: Name of container to remove.
            project_id: Project ID for state cleanup.
        """
        try:
            existing = self._client.containers.get(container_name)
            logger.info(
                f"Removing container {container_name} (status: {existing.status})"
            )
            existing.remove(force=True)
            self._pods.pop(project_id, None)
            await asyncio.sleep(self.CLEANUP_WAIT_SECONDS)
        except NotFound:
            logger.debug(f"Container {container_name} not found during cleanup")
        except APIError as e:
            logger.warning(f"Failed to remove container {container_name}: {e}")

    async def _create_container_with_retry(
        self,
        container_name: str,
        project_id: str,
        extra_labels: Optional[dict[str, str]] = None,
    ):
        """
        Create container with retry on name conflict.
        
        Args:
            container_name: Name for the new container.
            project_id: The project identifier.
            extra_labels: Additional labels for the container.
            
        Returns:
            Created Docker container object.
            
        Raises:
            APIError: If container creation fails after all retries.
        """
        config = self._build_container_config(project_id, container_name, extra_labels)
        
        for attempt in range(self.MAX_CREATE_RETRIES + 1):
            try:
                container = self._client.containers.run(**config)
                logger.info(f"Container {container_name} created successfully")
                return container
                
            except APIError as e:
                if self._is_conflict_error(e) and attempt < self.MAX_CREATE_RETRIES:
                    logger.warning(
                        f"Container name conflict for {container_name}, "
                        f"retry {attempt + 1}/{self.MAX_CREATE_RETRIES}"
                    )
                    await self._cleanup_existing_container(container_name, project_id)
                    await asyncio.sleep(self.CONFLICT_RETRY_WAIT_SECONDS)
                    continue
                
                logger.error(
                    f"Failed to create container {container_name}: {e} "
                    f"(attempt {attempt + 1}/{self.MAX_CREATE_RETRIES + 1})"
                )
                raise
        
        raise DockerPodManagerError(
            f"Failed to create container {container_name} "
            f"after {self.MAX_CREATE_RETRIES + 1} attempts"
        )

    async def create_pod(self, project_id: str) -> PodInfo:
        """
        Create a new Pod for a project.
        
        If a container already exists:
        - Running: Return existing Pod info.
        - Non-running: Remove and recreate with latest configuration.
        
        Implements retry mechanism for handling container name conflicts.
        
        Args:
            project_id: The project identifier.
            
        Returns:
            PodInfo for the created or existing Pod.
            
        Raises:
            DockerPodManagerError: If Pod creation fails after retries.
            PortMappingError: If port mapping cannot be determined.
        """
        container_name = self._container_name(project_id)

        # Check if container already exists and is running
        try:
            existing = self._client.containers.get(container_name)
            if existing.status == "running":
                logger.info(f"Container {container_name} already running")
                pod_info = self._container_to_pod_info(
                    existing, project_id, PodState.ACTIVE
                )
                self._pods[project_id] = pod_info
                return pod_info
            
            # Remove non-running container to recreate with latest config
            logger.info(
                f"Container {container_name} exists with status '{existing.status}', "
                f"removing for recreation"
            )
            existing.remove(force=True)
            self._pods.pop(project_id, None)
            await asyncio.sleep(self.CLEANUP_WAIT_SECONDS)
            
        except NotFound:
            logger.debug(f"No existing container found for {container_name}")

        # Create new container with retry on conflict
        logger.info(f"Creating container {container_name}")
        
        # Fetch project metadata for labels
        extra_labels = {}
        try:
            # Import here to avoid circular dependency / load order issues
            # backend_app is injected into sys.modules by main.py
            from backend_app.db.store import db_store as backend_db_store
            
            project = backend_db_store.get_project(project_id=project_id)
            owner_id = str(project.get("owner_id", "unknown"))
            project_name = str(project.get("name", "unknown"))
            
            extra_labels["atoms.project_name"] = project_name
            extra_labels["atoms.owner_id"] = owner_id
            
            # Try to get username from user_store
            try:
                # Import user_store from the correct location
                from app.db.user_store import user_store
                user = user_store.get_user_by_id(user_id=owner_id)
                if user:
                    extra_labels["atoms.owner_name"] = user.username
                else:
                    # Fallback to owner_id if user not found
                    extra_labels["atoms.owner_name"] = owner_id
            except Exception as e:
                logger.warning(f"Failed to fetch username for labels: {e}")
                # Fallback to owner_id on error
                extra_labels["atoms.owner_name"] = owner_id
                
        except Exception as e:
            logger.warning(f"Failed to fetch project metadata for labels: {e}")
        
        try:
            container = await self._create_container_with_retry(
                container_name, project_id, extra_labels
            )
            
            # Reload container to get port mapping
            container.reload()
            pod_info = self._container_to_pod_info(
                container, project_id, PodState.STARTING
            )
            self._pods[project_id] = pod_info
            
            logger.info(
                f"Container {container_name} ready, endpoint: {pod_info.endpoint}"
            )
            return pod_info
            
        except PortMappingError as e:
            logger.error(f"Failed to get port mapping for {container_name}: {e}")
            # Clean up container on port mapping failure
            try:
                container.remove(force=True)
            except Exception:
                pass
            raise

    async def destroy_pod(self, project_id: str) -> None:
        """Destroy a Pod for a project."""
        container_name = self._container_name(project_id)

        try:
            container = self._client.containers.get(container_name)
            logger.info(f"Stopping container {container_name}")
            container.stop(timeout=30)
            container.remove()
            logger.info(f"Removed container {container_name}")
        except NotFound:
            logger.debug(f"Container {container_name} not found")
        except APIError as e:
            logger.error(f"Failed to destroy container: {e}")

        self._pods.pop(project_id, None)

    async def get_pod(self, project_id: str) -> Optional[PodInfo]:
        """
        Get information about a project's Pod.
        
        Returns None if container is exited or not found, allowing
        ensure_pod_ready to recreate it.
        """
        container_name = self._container_name(project_id)

        try:
            container = self._client.containers.get(container_name)
            # Refresh container state to get latest status from Docker daemon
            container.reload()

            # If container has exited or is exiting, inspect exit reason before clearing.
            # This is the only place that can capture SIGKILL/OOM — backend.log won't have it.
            if container.status in ("exited", "exiting"):
                state_info = container.attrs.get("State", {})
                exit_code = state_info.get("ExitCode", "?")
                oom_killed = state_info.get("OOMKilled", False)
                error_msg = state_info.get("Error", "")
                if oom_killed:
                    logger.error(
                        f"Container {container_name} OOM-killed (ExitCode={exit_code}). "
                        f"Increase POD_MEMORY_LIMIT (currently {self._memory_limit})."
                    )
                elif exit_code == 0:
                    logger.info(
                        f"Container {container_name} exited cleanly (ExitCode=0) — "
                        f"stopped by gateway or docker stop."
                    )
                elif exit_code == 137:
                    logger.warning(
                        f"Container {container_name} killed by SIGKILL (ExitCode=137). "
                        f"Possible OOM or force-kill. Error='{error_msg}'"
                    )
                elif exit_code == 143:
                    logger.info(
                        f"Container {container_name} exited via SIGTERM (ExitCode=143)."
                    )
                else:
                    logger.warning(
                        f"Container {container_name} exited unexpectedly "
                        f"(ExitCode={exit_code}, OOMKilled={oom_killed}, Error='{error_msg}'). "
                        f"Check backend.log for Python traceback."
                    )
                self._pods.pop(project_id, None)
                return None

            # Determine state
            if container.status == "running":
                state = PodState.ACTIVE
            else:
                # Other states (created, restarting, etc.) are treated as starting
                state = PodState.STARTING

            # Preserve STARTING and COOLING states from previous tracking.
            # A container can be in Docker "running" status before uvicorn is actually
            # listening. Only wait_ready (health check) should promote STARTING → ACTIVE.
            if project_id in self._pods:
                prev_state = self._pods[project_id].state
                if prev_state in (PodState.STARTING, PodState.COOLING):
                    state = prev_state

            pod_info = self._container_to_pod_info(container, project_id, state)
            self._pods[project_id] = pod_info
            return pod_info

        except NotFound:
            self._pods.pop(project_id, None)
            return None
        except PortMappingError as e:
            logger.warning(f"Failed to get pod info: {e}")
            return None

    async def list_pods(self) -> list[PodInfo]:
        """List all managed Pods."""
        try:
            containers = self._client.containers.list(
                filters={"label": "atoms.managed=true"}
            )
        except APIError as e:
            logger.error(f"Failed to list containers: {e}")
            return []

        pods = []
        for container in containers:
            project_id = container.labels.get("atoms.project_id")
            if not project_id:
                continue

            # Preserve state from tracking
            state = PodState.ACTIVE if container.status == "running" else PodState.STARTING
            if project_id in self._pods:
                state = self._pods[project_id].state

            try:
                pod_info = self._container_to_pod_info(container, project_id, state)
                self._pods[project_id] = pod_info
                pods.append(pod_info)
            except PortMappingError as e:
                logger.warning(f"Skip container {container.name}: {e}")
                continue

        return pods

    async def wait_ready(self, project_id: str, timeout: int) -> bool:
        """Wait for a Pod to become ready (healthy)."""
        pod = self._pods.get(project_id)
        if not pod:
            logger.error(f"Pod {project_id} not found in manager state")
            return False

        logger.info(f"Waiting for pod {project_id} at {pod.endpoint}")
        start_time = asyncio.get_event_loop().time()
        attempt = 0

        while asyncio.get_event_loop().time() - start_time < timeout:
            attempt += 1
            elapsed = asyncio.get_event_loop().time() - start_time
            logger.debug(
                f"Health check attempt {attempt} for {project_id} "
                f"(elapsed: {elapsed:.1f}s)"
            )

            try:
                async with aiohttp.ClientSession() as session:
                    health_url = f"{pod.endpoint}{self.HEALTH_CHECK_PATH}"
                    async with session.get(
                        health_url,
                        timeout=aiohttp.ClientTimeout(total=5),
                    ) as resp:
                        if resp.status == 200:
                            logger.info(f"Pod {project_id} is ready")
                            pod.state = PodState.ACTIVE
                            return True
                        else:
                            logger.debug(
                                f"Health check returned status {resp.status}"
                            )
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                logger.debug(f"Health check failed: {type(e).__name__}")

            await asyncio.sleep(self.HEALTH_CHECK_INTERVAL)

        logger.warning(f"Pod {project_id} did not become ready within {timeout}s")
        return False

    async def signal_pod(self, project_id: str, signal: str) -> None:
        """Send a signal to a Pod's main process."""
        container_name = self._container_name(project_id)

        try:
            container = self._client.containers.get(container_name)
            container.kill(signal=signal)
            logger.info(f"Sent {signal} to {container_name}")
        except NotFound:
            logger.debug(f"Container {container_name} not found")
        except APIError as e:
            logger.warning(f"Failed to send signal: {e}")
