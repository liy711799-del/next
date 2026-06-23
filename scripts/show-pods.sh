#!/bin/bash
# scripts/show-pods.sh
# Show running Agent Pods with idle detection status
# Supports both Docker and Kubernetes deployment modes

set -e

DATA_ROOT="${1:-./data}"
GATEWAY_URL="${GATEWAY_URL:-http://localhost:8080}"
DEPLOYMENT_MODE="${DEPLOYMENT_MODE:-}"

# Colors
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
BLUE='\033[0;34m'
GRAY='\033[0;90m'
NC='\033[0m' # No Color

# Auto-detect deployment mode if not specified
if [ -z "$DEPLOYMENT_MODE" ]; then
    # Try to detect from running environment
    if command -v kubectl &> /dev/null && kubectl get pods -l atoms.managed=true &> /dev/null 2>&1; then
        DEPLOYMENT_MODE="kubernetes"
    elif command -v docker &> /dev/null && docker ps --filter "name=atoms-agent-proj_" &> /dev/null 2>&1; then
        DEPLOYMENT_MODE="docker"
    else
        DEPLOYMENT_MODE="docker"  # Default fallback
    fi
    echo "Auto-detected deployment mode: $DEPLOYMENT_MODE" >&2
fi

# Function to format duration in human-readable format
format_duration() {
    local seconds=$1
    if [ -z "$seconds" ] || [ "$seconds" == "null" ]; then
        echo "-"
        return
    fi
    
    # Handle float by converting to int
    seconds=$(printf "%.0f" "$seconds" 2>/dev/null || echo "0")
    
    if [ "$seconds" -lt 0 ]; then
        echo "0s"
    elif [ "$seconds" -lt 60 ]; then
        echo "${seconds}s"
    elif [ "$seconds" -lt 3600 ]; then
        local mins=$((seconds / 60))
        local secs=$((seconds % 60))
        echo "${mins}m${secs}s"
    else
        local hours=$((seconds / 3600))
        local mins=$(((seconds % 3600) / 60))
        echo "${hours}h${mins}m"
    fi
}

# Extract JSON field value (simple parser for our needs)
json_value() {
    local json="$1"
    local key="$2"
    echo "$json" | grep -o "\"$key\":[^,}]*" | head -1 | cut -d':' -f2 | tr -d ' "'
}

# Fetch idle status from Gateway API
echo "Fetching pod status from Gateway API..." >&2
idle_status_json=$(curl -s "$GATEWAY_URL/api/admin/pods/status" 2>/dev/null || echo "{}")

# Function to get pods based on deployment mode
get_pods_list() {
    if [ "$DEPLOYMENT_MODE" == "kubernetes" ]; then
        # Get pods from Kubernetes
        kubectl get pods -l atoms.managed=true -o json 2>/dev/null | \
            python3 -c "
import json, sys
try:
    data = json.load(sys.stdin)
    for pod in data.get('items', []):
        name = pod['metadata']['name']
        labels = pod['metadata'].get('labels', {})
        project_name = labels.get('atoms.project_name', '<No Label>')
        owner_name = labels.get('atoms.owner_name', '-')
        phase = pod['status']['phase']
        # Normalize phase to match Docker states
        if phase == 'Running':
            status = 'running'
        else:
            status = phase.lower()
        print(f'{name}|{project_name}|{owner_name}|{status}')
except:
    pass
" || echo ""
    else
        # Get pods from Docker
        docker ps -a --filter "name=atoms-agent-proj_" \
            --format "{{.Names}}|{{.Label \"atoms.project_name\"}}|{{.Label \"atoms.owner_name\"}}|{{.State}}"
    fi
}

echo "============================================================================================================================================"
printf "%-32s %-16s %-11s %-12s %-42s %-6s\n" \
    "Pod Name" "Project Name" "Owner" "Status" "Idle Status" "Conns"
echo "--------------------------------------------------------------------------------------------------------------------------------------------"

# Get all agent pods
get_pods_list | sort | while IFS="|" read -r container_name label_project_name label_owner_name status; do
    
    # Extract project_id from container name
    project_id=$(echo "$container_name" | sed 's/atoms-agent-//')
    
    # --- 1. Resolve Project Name ---
    project_name="${label_project_name:-<No Label>}"
    owner_name="${label_owner_name:--}"

    # --- 2. Get Status from API ---
    if [ "$status" == "running" ]; then
        # Extract pod-specific JSON
        pod_json=$(echo "$idle_status_json" | grep -o "\"$project_id\":{[^}]*}")
        
        pod_state=$(json_value "$pod_json" "state")
        idle_duration=$(json_value "$pod_json" "idle_duration")
        connection_count=$(json_value "$pod_json" "connection_count")
        idle_timeout=$(json_value "$pod_json" "idle_timeout")
        cooling_period=$(json_value "$pod_json" "cooling_period")
        cooling_elapsed=$(json_value "$pod_json" "cooling_elapsed")
        pod_age=$(json_value "$pod_json" "pod_age")
        
        # Default values
        [ -z "$connection_count" ] && connection_count="0"
        [ -z "$idle_timeout" ] && idle_timeout="600"
        [ -z "$cooling_period" ] && cooling_period="30"
        
        # --- 3. Build Status Display ---
        case "$pod_state" in
            "active")
                if [ "$connection_count" != "0" ]; then
                    # Has active connections
                    idle_status="${GREEN}活跃中 (有连接)${NC}"
                elif [ -n "$idle_duration" ] && [ "$idle_duration" != "null" ]; then
                    # Idle for some time (had SSE before)
                    idle_seconds=$(printf "%.0f" "$idle_duration" 2>/dev/null || echo "0")
                    remaining=$((idle_timeout - idle_seconds))
                    
                    if [ "$remaining" -gt 0 ]; then
                        idle_status="${YELLOW}空闲 $(format_duration "$idle_seconds"), 还剩 $(format_duration "$remaining")${NC}"
                    else
                        idle_status="${RED}空闲 $(format_duration "$idle_seconds"), 等待清理${NC}"
                    fi
                else
                    # No idle duration (never had SSE)
                    if [ -n "$pod_age" ]; then
                        age_seconds=$(printf "%.0f" "$pod_age" 2>/dev/null || echo "0")
                        remaining=$((idle_timeout - age_seconds))
                        
                        if [ "$remaining" -gt 0 ]; then
                            idle_status="${BLUE}新建 $(format_duration "$age_seconds"), 还剩 $(format_duration "$remaining")${NC}"
                        else
                            idle_status="${RED}超时 $(format_duration "$age_seconds"), 等待清理${NC}"
                        fi
                    else
                        idle_status="${BLUE}刚创建${NC}"
                    fi
                fi
                ;;
            "cooling")
                # In COOLING state
                if [ -n "$cooling_elapsed" ]; then
                    elapsed_seconds=$(printf "%.0f" "$cooling_elapsed" 2>/dev/null || echo "0")
                    remaining=$((cooling_period - elapsed_seconds))
                    
                    if [ "$remaining" -gt 0 ]; then
                        idle_status="${RED}冷却 $(format_duration "$elapsed_seconds"), 还剩 $(format_duration "$remaining") 销毁${NC}"
                    else
                        idle_status="${RED}冷却中, 正在销毁${NC}"
                    fi
                else
                    idle_status="${RED}冷却中, 即将销毁${NC}"
                fi
                ;;
            "starting")
                idle_status="${BLUE}启动中${NC}"
                ;;
            *)
                idle_status="${GRAY}未知${NC}"
                ;;
        esac
    else
        # Not running
        idle_status="${GRAY}exited${NC}"
        connection_count="-"
    fi

    # --- 4. Formatting ---
    # Truncate long names
    if [ ${#project_name} -gt 14 ]; then project_name="${project_name:0:11}..."; fi
    if [ ${#owner_name} -gt 9 ]; then owner_name="${owner_name:0:6}..."; fi
    
    # Colorize docker status
    if [ "$status" == "running" ]; then
        status_display="${GREEN}${status}${NC}"
    else
        status_display="${GRAY}${status}${NC}"
    fi
    
    # Print row
    printf "%-32s %-16s %-11s %-12b %-42b %-6s\n" \
        "$container_name" \
        "$project_name" \
        "$owner_name" \
        "$status_display" \
        "$idle_status" \
        "$connection_count"
done

echo "============================================================================================================================================"
echo ""
echo -e "${BLUE}部署模式:${NC} ${DEPLOYMENT_MODE}"
echo -e "${BLUE}配置:${NC} 空闲超时=${YELLOW}${idle_timeout:-600}秒${NC} (${YELLOW}$((${idle_timeout:-600} / 60))分钟${NC}), 冷却期=${YELLOW}${cooling_period:-30}秒${NC}"
echo ""
echo -e "${BLUE}状态说明:${NC}"
echo -e "  ${GREEN}活跃中${NC}              - 有 SSE 连接，不会被清理"
echo -e "  ${BLUE}新建 5m, 还剩 5m${NC}   - 新 Pod 运行 5 分钟，还有 5 分钟到超时"
echo -e "  ${YELLOW}空闲 3m, 还剩 7m${NC}   - 空闲 3 分钟，还有 7 分钟到超时"
echo -e "  ${RED}超时 35m, 等待清理${NC} - 已超时，等待 GC 清理（每 60 秒运行）"
echo -e "  ${RED}冷却 10s, 还剩 20s${NC} - 冷却 10 秒，20 秒后销毁"
echo ""
echo -e "${BLUE}清理流程:${NC} 新 Pod 或空闲 Pod 超过 10 分钟 ${YELLOW}→${NC} 冷却 30 秒 ${RED}→${NC} 销毁"
echo ""
echo -e "${YELLOW}注意:${NC} HTTP 请求会重置空闲计时器，Conns=连接数 (0=无前端连接)"
echo -e "${GRAY}提示: 设置 DEPLOYMENT_MODE=kubernetes 使用 kubectl 查询 K8s Pods${NC}"
