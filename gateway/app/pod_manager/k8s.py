"""
K8sPodManager - Kubernetes-based Pod management.

Manages Agent Pods as Kubernetes Pods using the K8s Python client.
"""

import asyncio
import logging
import time
from typing import Optional

import aiohttp
from kubernetes import client, config as k8s_config, stream
from kubernetes.client.rest import ApiException

from app.pod_manager.base import PodManager, PodInfo, PodState

logger = logging.getLogger(__name__)


class K8sPodManagerError(Exception):
    """Base exception for K8sPodManager errors."""
    pass


class PodCreationError(K8sPodManagerError):
    """Raised when pod creation fails."""
    pass


class PodNotReadyError(K8sPodManagerError):
    """Raised when pod fails to become ready within timeout."""
    pass


class K8sPodManager(PodManager):
    """
    Kubernetes-based Pod manager.

    Creates and manages Kubernetes Pods as Agent Pods.
    Each Pod runs the Backend image with PROJECT_ID environment variable.
    Also creates a Service for each Pod for stable network access.
    """

    # Constants
    CONTAINER_PORT = 8000
    HEALTH_CHECK_PATH = "/health"
    READINESS_INITIAL_DELAY = 5  # seconds
    READINESS_PERIOD = 10  # seconds
    LIVENESS_INITIAL_DELAY = 15  # seconds
    LIVENESS_PERIOD = 20  # seconds
    TERMINATION_GRACE_PERIOD = 30  # seconds
    POD_READY_CHECK_INTERVAL = 2  # seconds
    HTTP_HEALTH_TIMEOUT = 5  # seconds

    def __init__(
        self,
        namespace: str = "default",
        agent_image: str = "atoms-backend:latest",
        k8s_pvc_name: str = "atoms-data-pvc",
        pod_memory_request: str = "2Gi",
        pod_cpu_request: str = "1",
        pod_memory_limit: str = "4Gi",
        pod_cpu_limit: str = "2",
        llm_profiles_json: str = "[]",
        llm_default_profile_id: str = "",
        llm_provider: str = "cloud",
        llm_profiles_json_cloud: str = "[]",
        llm_profiles_json_local: str = "[]",
        llm_default_profile_id_cloud: str = "",
        llm_default_profile_id_local: str = "",
    ) -> None:
        """
        Initialize K8sPodManager.

        Args:
            namespace: Kubernetes namespace for pods.
            agent_image: Docker image for Agent Pods.
            k8s_pvc_name: PVC name for shared data storage.
            pod_memory_request: Memory request for pods.
            pod_cpu_request: CPU request for pods.
            pod_memory_limit: Memory limit for pods.
            pod_cpu_limit: CPU limit for pods.
            llm_profiles_json: Legacy unified LLM profiles JSON string.
            llm_default_profile_id: Legacy default LLM profile ID.
            llm_provider: Active provider (cloud | local | both).
            llm_profiles_json_cloud: Cloud LLM profiles JSON string.
            llm_profiles_json_local: Local LLM profiles JSON string.
            llm_default_profile_id_cloud: Default cloud LLM profile ID.
            llm_default_profile_id_local: Default local LLM profile ID.
        """
        # Load K8s config (in-cluster or from kubeconfig)
        try:
            k8s_config.load_incluster_config()
            logger.info("Loaded in-cluster Kubernetes configuration")
        except k8s_config.ConfigException:
            try:
                k8s_config.load_kube_config()
                logger.info("Loaded Kubernetes configuration from kubeconfig")
            except k8s_config.ConfigException as e:
                raise K8sPodManagerError(
                    "Failed to load Kubernetes configuration. "
                    "Ensure running in cluster or kubeconfig is available."
                ) from e

        self._core_api = client.CoreV1Api()
        self._namespace = namespace
        self._agent_image = agent_image
        self._pvc_name = k8s_pvc_name
        self._memory_request = pod_memory_request
        self._cpu_request = pod_cpu_request
        self._memory_limit = pod_memory_limit
        self._cpu_limit = pod_cpu_limit
        self._llm_profiles_json = llm_profiles_json
        self._llm_default_profile_id = llm_default_profile_id
        self._llm_provider = llm_provider
        self._llm_profiles_json_cloud = llm_profiles_json_cloud
        self._llm_profiles_json_local = llm_profiles_json_local
        self._llm_default_profile_id_cloud = llm_default_profile_id_cloud
        self._llm_default_profile_id_local = llm_default_profile_id_local

        # In-memory state tracking
        self._pods: dict[str, PodInfo] = {}

        logger.info(
            f"K8sPodManager initialized: namespace={namespace}, "
            f"image={agent_image}, pvc={k8s_pvc_name}"
        )

    def _pod_name(self, project_id: str) -> str:
        """Generate pod name from project ID."""
        safe_id = project_id.replace("/", "-").replace(":", "-").lower()
        return f"atoms-agent-{safe_id}"

    def _service_name(self, project_id: str) -> str:
        """Generate service name from project ID."""
        return self._pod_name(project_id)

    def _endpoint(self, project_id: str) -> str:
        """Generate service endpoint URL."""
        service_name = self._service_name(project_id)
        return f"http://{service_name}.{self._namespace}.svc.cluster.local:8000"

    async def create_pod(self, project_id: str) -> PodInfo:
        """
        Create a new Pod for a project with error handling and retry.

        Args:
            project_id: The project identifier.

        Returns:
            PodInfo with initial state.

        Raises:
            PodCreationError: If pod creation fails after retries.
        """
        pod_name = self._pod_name(project_id)

        # Check if pod already exists
        try:
            existing = self._core_api.read_namespaced_pod(pod_name, self._namespace)
            
            # Extract creation timestamp
            created_at = time.time()
            if existing.metadata.creation_timestamp:
                created_at = existing.metadata.creation_timestamp.timestamp()
            
            # Check pod status
            if existing.status.phase == "Running":
                logger.info(f"Pod {pod_name} already running")
                pod_info = PodInfo(
                    project_id=project_id,
                    state=PodState.ACTIVE,
                    endpoint=self._endpoint(project_id),
                    created_at=created_at,
                    pod_name=pod_name,
                )
                self._pods[project_id] = pod_info
                return pod_info
            
            elif existing.status.phase in ("Pending", "ContainerCreating"):
                logger.info(f"Pod {pod_name} is starting (phase={existing.status.phase})")
                pod_info = PodInfo(
                    project_id=project_id,
                    state=PodState.STARTING,
                    endpoint=self._endpoint(project_id),
                    created_at=created_at,
                    pod_name=pod_name,
                )
                self._pods[project_id] = pod_info
                return pod_info
            
            else:
                # Pod in failed/unknown state - delete and recreate
                logger.warning(
                    f"Pod {pod_name} in unexpected state {existing.status.phase}, "
                    f"deleting for recreation"
                )
                try:
                    self._core_api.delete_namespaced_pod(
                        pod_name,
                        self._namespace,
                        grace_period_seconds=0,  # Force immediate deletion
                    )
                    # Wait briefly for deletion to complete
                    await asyncio.sleep(2)
                except ApiException as e:
                    if e.status != 404:
                        logger.error(f"Failed to delete pod {pod_name}: {e}")
                        
        except ApiException as e:
            if e.status != 404:
                raise PodCreationError(f"Failed to check existing pod: {e}") from e

        # Create pod manifest
        pod_manifest = self._build_pod_manifest(project_id)

        # Create pod with retry
        max_retries = 3
        for attempt in range(max_retries):
            try:
                logger.info(f"Creating pod {pod_name} (attempt {attempt + 1}/{max_retries})")
                self._core_api.create_namespaced_pod(self._namespace, pod_manifest)
                break
            except ApiException as e:
                if e.status == 409:  # Conflict - pod already exists
                    logger.warning(f"Pod {pod_name} already exists (conflict)")
                    break
                
                if attempt == max_retries - 1:
                    raise PodCreationError(
                        f"Failed to create pod {pod_name} after {max_retries} attempts: {e}"
                    ) from e
                
                logger.warning(f"Pod creation attempt {attempt + 1} failed: {e}, retrying...")
                await asyncio.sleep(1)

        # Ensure service exists (with retry)
        try:
            await self._ensure_service(project_id)
        except Exception as e:
            # Don't fail pod creation if service creation fails
            # Service can be created later
            logger.error(f"Failed to create service for {project_id}: {e}")

        pod_info = PodInfo(
            project_id=project_id,
            state=PodState.STARTING,
            endpoint=self._endpoint(project_id),
            created_at=time.time(),
            pod_name=pod_name,
        )
        self._pods[project_id] = pod_info
        return pod_info

    def _build_pod_manifest(self, project_id: str) -> dict:
        """
        Build Kubernetes Pod manifest.

        Args:
            project_id: The project identifier.

        Returns:
            Pod manifest dictionary.
        """
        pod_name = self._pod_name(project_id)

        return {
            "apiVersion": "v1",
            "kind": "Pod",
            "metadata": {
                "name": pod_name,
                "labels": {
                    "app": "atoms-agent",
                    "atoms.project_id": project_id,
                    "atoms.managed": "true",
                },
            },
            "spec": {
                "containers": [{
                    "name": "agent",
                    "image": self._agent_image,
                    "ports": [{"containerPort": self.CONTAINER_PORT}],
                    "env": [
                        {"name": "PROJECT_ID", "value": project_id},
                        {"name": "ATOMS_DATA_ROOT", "value": "/app/data"},
                        {"name": "LLM_PROVIDER", "value": self._llm_provider},
                        {"name": "LLM_PROFILES_JSON_CLOUD", "value": self._llm_profiles_json_cloud},
                        {"name": "LLM_PROFILES_JSON_LOCAL", "value": self._llm_profiles_json_local},
                        {"name": "LLM_DEFAULT_PROFILE_ID_CLOUD", "value": self._llm_default_profile_id_cloud},
                        {"name": "LLM_DEFAULT_PROFILE_ID_LOCAL", "value": self._llm_default_profile_id_local},
                    ],
                    "resources": {
                        "requests": {
                            "memory": self._memory_request,
                            "cpu": self._cpu_request,
                        },
                        "limits": {
                            "memory": self._memory_limit,
                            "cpu": self._cpu_limit,
                        },
                    },
                    "volumeMounts": [{
                        "name": "project-data",
                        "mountPath": f"/app/data/projects/{project_id}",
                        "subPath": f"projects/{project_id}",
                    }],
                    "readinessProbe": {
                        "httpGet": {
                            "path": self.HEALTH_CHECK_PATH,
                            "port": self.CONTAINER_PORT,
                        },
                        "initialDelaySeconds": self.READINESS_INITIAL_DELAY,
                        "periodSeconds": self.READINESS_PERIOD,
                    },
                    "livenessProbe": {
                        "httpGet": {
                            "path": self.HEALTH_CHECK_PATH,
                            "port": self.CONTAINER_PORT,
                        },
                        "initialDelaySeconds": self.LIVENESS_INITIAL_DELAY,
                        "periodSeconds": self.LIVENESS_PERIOD,
                    },
                    "lifecycle": {
                        "preStop": {
                            "exec": {
                                "command": ["/bin/sh", "-c", "kill -SIGTERM 1; sleep 5"]
                            }
                        }
                    },
                }],
                "volumes": [{
                    "name": "project-data",
                    "persistentVolumeClaim": {
                        "claimName": self._pvc_name,
                    },
                }],
                "restartPolicy": "Always",
                "terminationGracePeriodSeconds": self.TERMINATION_GRACE_PERIOD,
            },
        }

    async def _ensure_service(self, project_id: str) -> None:
        """
        Ensure service exists for the pod with retry logic.

        Args:
            project_id: The project identifier.

        Raises:
            K8sPodManagerError: If service creation fails after retries.
        """
        service_name = self._service_name(project_id)

        # Check if service already exists
        try:
            self._core_api.read_namespaced_service(service_name, self._namespace)
            logger.debug(f"Service {service_name} already exists")
            return
        except ApiException as e:
            if e.status != 404:
                raise K8sPodManagerError(f"Failed to check service {service_name}: {e}") from e

        # Create service with retry
        service_manifest = self._build_service_manifest(project_id)
        max_retries = 3
        
        for attempt in range(max_retries):
            try:
                logger.info(
                    f"Creating service {service_name} "
                    f"(attempt {attempt + 1}/{max_retries})"
                )
                self._core_api.create_namespaced_service(
                    self._namespace,
                    service_manifest
                )
                logger.info(f"Service {service_name} created successfully")
                return
                
            except ApiException as e:
                if e.status == 409:  # Service already exists
                    logger.info(f"Service {service_name} already exists (conflict)")
                    return
                
                if attempt == max_retries - 1:
                    raise K8sPodManagerError(
                        f"Failed to create service {service_name} "
                        f"after {max_retries} attempts: {e}"
                    ) from e
                
                logger.warning(
                    f"Service creation attempt {attempt + 1} failed: {e}, retrying..."
                )
                await asyncio.sleep(1)

    def _build_service_manifest(self, project_id: str) -> dict:
        """
        Build Kubernetes Service manifest.

        Args:
            project_id: The project identifier.

        Returns:
            Service manifest dictionary.
        """
        service_name = self._service_name(project_id)
        
        return {
            "apiVersion": "v1",
            "kind": "Service",
            "metadata": {
                "name": service_name,
                "labels": {
                    "atoms.project_id": project_id,
                    "atoms.managed": "true",
                },
            },
            "spec": {
                "selector": {"atoms.project_id": project_id},
                "ports": [{
                    "port": self.CONTAINER_PORT,
                    "targetPort": self.CONTAINER_PORT,
                }],
                "type": "ClusterIP",
            },
        }

    async def destroy_pod(self, project_id: str) -> None:
        """
        Destroy a Pod and its associated Service.

        Args:
            project_id: The project identifier.

        Note:
            Idempotent - destroying a non-existent pod does not raise errors.
        """
        pod_name = self._pod_name(project_id)
        service_name = self._service_name(project_id)

        # Delete pod (with grace period for clean shutdown)
        try:
            logger.info(f"Deleting pod {pod_name}")
            self._core_api.delete_namespaced_pod(
                pod_name,
                self._namespace,
                grace_period_seconds=self.TERMINATION_GRACE_PERIOD,
            )
        except ApiException as e:
            if e.status == 404:
                logger.debug(f"Pod {pod_name} not found (already deleted)")
            else:
                logger.error(f"Failed to delete pod {pod_name}: {e}")

        # Delete service
        try:
            logger.info(f"Deleting service {service_name}")
            self._core_api.delete_namespaced_service(service_name, self._namespace)
        except ApiException as e:
            if e.status == 404:
                logger.debug(f"Service {service_name} not found (already deleted)")
            else:
                logger.error(f"Failed to delete service {service_name}: {e}")

        # Clean up tracking state
        self._pods.pop(project_id, None)
        logger.info(f"Pod {project_id} destruction completed")

    async def get_pod(self, project_id: str) -> Optional[PodInfo]:
        """
        Get information about a project's Pod.

        Args:
            project_id: The project identifier.

        Returns:
            PodInfo if pod exists, None otherwise.
        """
        pod_name = self._pod_name(project_id)

        try:
            pod = self._core_api.read_namespaced_pod(pod_name, self._namespace)

            # Determine state based on phase and container status
            state = self._determine_pod_state(pod, project_id)

            # Extract creation timestamp
            created_at = time.time()
            if pod.metadata.creation_timestamp:
                created_at = pod.metadata.creation_timestamp.timestamp()

            pod_info = PodInfo(
                project_id=project_id,
                state=state,
                endpoint=self._endpoint(project_id),
                created_at=created_at,
                pod_name=pod.metadata.name,
            )
            self._pods[project_id] = pod_info
            return pod_info

        except ApiException as e:
            if e.status == 404:
                self._pods.pop(project_id, None)
                return None
            logger.error(f"Failed to get pod {pod_name}: {e}")
            raise

    def _determine_pod_state(self, pod, project_id: str) -> PodState:
        """
        Determine pod state from Kubernetes pod object.

        Args:
            pod: Kubernetes pod object.
            project_id: The project identifier.

        Returns:
            PodState based on pod phase and readiness.
        """
        # Preserve COOLING state if already set (managed by LifecycleController)
        if project_id in self._pods and self._pods[project_id].state == PodState.COOLING:
            return PodState.COOLING

        # Check pod phase
        phase = pod.status.phase
        
        if phase == "Running":
            # Check if containers are ready
            if pod.status.container_statuses:
                for container_status in pod.status.container_statuses:
                    if not container_status.ready:
                        logger.debug(
                            f"Pod {pod.metadata.name} running but container "
                            f"{container_status.name} not ready"
                        )
                        return PodState.STARTING
            return PodState.ACTIVE
        
        elif phase in ("Pending", "ContainerCreating"):
            return PodState.STARTING
        
        elif phase in ("Failed", "Unknown"):
            logger.warning(
                f"Pod {pod.metadata.name} in {phase} state, treating as STARTING"
            )
            return PodState.STARTING
        
        else:
            # Unexpected phase
            logger.warning(f"Unexpected pod phase: {phase}, treating as STARTING")
            return PodState.STARTING

    async def list_pods(self) -> list[PodInfo]:
        """
        List all managed Pods.

        Returns:
            List of PodInfo for all managed pods.
        """
        try:
            pods = self._core_api.list_namespaced_pod(
                self._namespace,
                label_selector="atoms.managed=true",
            )
        except ApiException as e:
            logger.error(f"Failed to list pods: {e}")
            return []

        result = []
        for pod in pods.items:
            project_id = pod.metadata.labels.get("atoms.project_id")
            if not project_id:
                logger.warning(
                    f"Pod {pod.metadata.name} missing atoms.project_id label, skipping"
                )
                continue

            # Determine state using shared logic
            state = self._determine_pod_state(pod, project_id)

            # Extract creation timestamp
            created_at = time.time()
            if pod.metadata.creation_timestamp:
                created_at = pod.metadata.creation_timestamp.timestamp()

            pod_info = PodInfo(
                project_id=project_id,
                state=state,
                endpoint=self._endpoint(project_id),
                created_at=created_at,
                pod_name=pod.metadata.name,
            )
            self._pods[project_id] = pod_info
            result.append(pod_info)

        return result

    async def wait_ready(self, project_id: str, timeout: int) -> bool:
        """
        Wait for a Pod to become ready (healthy).

        Checks both Pod readiness status and HTTP health endpoint.

        Args:
            project_id: The project identifier.
            timeout: Maximum time to wait in seconds.

        Returns:
            True if pod became ready, False if timeout.
        """
        pod_name = self._pod_name(project_id)
        start_time = asyncio.get_event_loop().time()

        logger.info(f"Waiting for pod {pod_name} to become ready (timeout={timeout}s)")

        while asyncio.get_event_loop().time() - start_time < timeout:
            try:
                # Step 1: Check if pod exists and is in Running phase
                pod = self._core_api.read_namespaced_pod(pod_name, self._namespace)
                
                phase = pod.status.phase
                
                # Check for failure states
                if phase in ("Failed", "Unknown"):
                    logger.error(
                        f"Pod {pod_name} in {phase} state, cannot become ready"
                    )
                    return False
                
                # Pod must be Running
                if phase != "Running":
                    logger.debug(
                        f"Pod {pod_name} not running yet (phase={phase}), waiting..."
                    )
                    await asyncio.sleep(self.POD_READY_CHECK_INTERVAL)
                    continue

                # Step 2: Check container readiness
                if not pod.status.container_statuses:
                    logger.debug(f"Pod {pod_name} has no container status yet")
                    await asyncio.sleep(self.POD_READY_CHECK_INTERVAL)
                    continue

                all_ready = True
                for container_status in pod.status.container_statuses:
                    if not container_status.ready:
                        all_ready = False
                        logger.debug(
                            f"Container {container_status.name} in pod {pod_name} "
                            f"not ready yet"
                        )
                        
                        # Check for image pull errors
                        if container_status.state and container_status.state.waiting:
                            reason = container_status.state.waiting.reason
                            if reason in ("ImagePullBackOff", "ErrImagePull"):
                                logger.error(
                                    f"Pod {pod_name} has image pull error: {reason}, "
                                    f"message: {container_status.state.waiting.message}"
                                )
                                return False
                        break

                if not all_ready:
                    await asyncio.sleep(self.POD_READY_CHECK_INTERVAL)
                    continue

                # Step 3: Verify HTTP health endpoint
                endpoint = self._endpoint(project_id)
                try:
                    async with aiohttp.ClientSession() as session:
                        async with session.get(
                            f"{endpoint}{self.HEALTH_CHECK_PATH}",
                            timeout=aiohttp.ClientTimeout(total=self.HTTP_HEALTH_TIMEOUT),
                        ) as resp:
                            if resp.status == 200:
                                logger.info(f"Pod {pod_name} is ready and healthy")
                                
                                # Update pod state
                                if project_id in self._pods:
                                    self._pods[project_id].state = PodState.ACTIVE
                                
                                return True
                            else:
                                logger.debug(
                                    f"Pod {pod_name} health check returned {resp.status}"
                                )
                except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                    logger.debug(f"Pod {pod_name} health check failed: {e}")

            except ApiException as e:
                if e.status == 404:
                    logger.error(f"Pod {pod_name} not found")
                    return False
                logger.warning(f"Error checking pod {pod_name} status: {e}")

            await asyncio.sleep(self.POD_READY_CHECK_INTERVAL)

        logger.warning(f"Pod {pod_name} did not become ready within {timeout}s")
        return False

    async def signal_pod(self, project_id: str, signal: str) -> None:
        """
        Send a signal to a Pod's main process.

        Uses kubectl exec to send the signal to PID 1 (main process).
        Falls back gracefully if exec is not supported.

        Args:
            project_id: The project identifier.
            signal: Signal name (e.g., "SIGTERM", "SIGKILL").

        Note:
            - SIGTERM is sent via preStop hook automatically on pod deletion
            - This method provides explicit signal capability for lifecycle management
        """
        pod_name = self._pod_name(project_id)
        
        # Validate signal format
        if not signal.startswith("SIG"):
            logger.warning(f"Invalid signal format: {signal}, expected SIG prefix")
            return
        
        # Extract signal number/name (e.g., "SIGTERM" -> "TERM")
        signal_name = signal[3:]
        
        try:
            # Use kubernetes stream API to exec into container
            exec_command = [
                "/bin/sh",
                "-c",
                f"kill -{signal_name} 1 || true"  # PID 1 is the main process
            ]
            
            logger.info(f"Sending {signal} to pod {pod_name} via exec")
            
            # Execute command in pod
            resp = stream.stream(
                self._core_api.connect_get_namespaced_pod_exec,
                pod_name,
                self._namespace,
                command=exec_command,
                container="agent",
                stderr=True,
                stdin=False,
                stdout=True,
                tty=False,
                _preload_content=False,
            )
            
            # Read response
            resp.run_forever(timeout=5)
            
            if resp.returncode == 0:
                logger.info(f"Successfully sent {signal} to pod {pod_name}")
            else:
                logger.warning(
                    f"Signal {signal} to pod {pod_name} returned non-zero: "
                    f"{resp.returncode}"
                )
                
        except ApiException as e:
            if e.status == 404:
                logger.debug(f"Pod {pod_name} not found, cannot send signal")
            else:
                logger.error(f"Failed to send signal to pod {pod_name}: {e}")
        except Exception as e:
            # Non-critical failure - log but don't raise
            logger.warning(
                f"Failed to exec signal {signal} to pod {pod_name}: {e}. "
                f"Pod will still receive SIGTERM via preStop hook on deletion."
            )
