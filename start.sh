#!/usr/bin/env bash
# =================================================================
# Atoms-next - 统一启动脚本
# =================================================================
# 描述: 自动检测系统架构并启动相应的 Docker Compose 配置
# 支持: AMD64 (x86_64) 和 ARM64 (aarch64)
# =================================================================

set -euo pipefail

# =================================================================
# 颜色输出
# =================================================================
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${BLUE}ℹ${NC} $1"
}

log_success() {
    echo -e "${GREEN}✅${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}⚠️${NC} $1"
}

log_error() {
    echo -e "${RED}❌${NC} $1"
}

# =================================================================
# 架构检测
# =================================================================
detect_architecture() {
    local arch=$(uname -m)
    case "$arch" in
        x86_64)
            echo "amd64"
            ;;
        aarch64|arm64)
            echo "arm64"
            ;;
        *)
            log_error "不支持的架构: $arch"
            log_info "支持的架构: x86_64 (AMD64), aarch64 (ARM64)"
            exit 1
            ;;
    esac
}

# =================================================================
# 环境检查
# =================================================================
check_prerequisites() {
    log_info "检查前置条件..."
    
    # 检查 Docker
    if ! command -v docker &> /dev/null; then
        log_error "Docker 未安装"
        log_info "请安装 Docker: https://docs.docker.com/get-docker/"
        exit 1
    fi
    
    # 检查 Docker Compose
    if ! docker compose version &> /dev/null; then
        log_error "Docker Compose 未安装或版本过低"
        log_info "请安装 Docker Compose V2"
        exit 1
    fi
    
    log_success "前置条件检查通过"
}

# =================================================================
# 环境变量初始化
# =================================================================
init_env_file() {
    if [ ! -f .env ]; then
        if [ -f env.example ]; then
            log_info "未找到 .env 文件，从 env.example 创建..."
            cp env.example .env
            log_success ".env 文件创建成功"
        else
            log_warn "未找到 env.example，跳过 .env 创建"
        fi
    else
        log_info "使用现有 .env 文件"
    fi
}

# =================================================================
# 创建必要目录
# =================================================================
create_directories() {
    log_info "创建必要目录..."
    mkdir -p data
    mkdir -p logs/gateway
    log_success "目录创建完成"
}

# =================================================================
# 选择 Compose 文件
# =================================================================
select_compose_file() {
    local arch=$1
    local compose_file="docker-compose.${arch}.yml"
    
    if [ ! -f "$compose_file" ]; then
        log_error "找不到配置文件: $compose_file"
        exit 1
    fi
    
    echo "$compose_file"
}

# =================================================================
# 启动服务
# =================================================================
start_services() {
    local compose_file=$1
    local arch=$2
    local mode=$3
    
    log_info "启动 Atoms-next 服务 (架构: $arch, 模式: $mode)..."
    
    # 导出架构信息
    export ARCH="$arch"
    
    # 根据模式启动
    if [ "$mode" = "full" ]; then
        log_info "启动完整服务 (Gateway + Frontend)..."
        docker compose -f "$compose_file" --profile full-stack up -d
    else
        log_info "启动 Gateway 服务..."
        docker compose -f "$compose_file" up -d gateway
    fi
    
    if [ $? -eq 0 ]; then
        log_success "服务启动成功！"
        echo ""
        log_info "Gateway: http://localhost:${GATEWAY_PORT:-8080}"
        if [ "$mode" = "full" ]; then
            log_info "Frontend: http://localhost:${FRONTEND_PORT:-5173}"
        fi
        log_info "查看日志: make logs"
        log_info "停止服务: make down 或 ./stop.sh"
    else
        log_error "服务启动失败"
        exit 1
    fi
}

# =================================================================
# 主函数
# =================================================================
main() {
    echo ""
    echo "=========================================="
    echo "  Atoms-next - 启动脚本"
    echo "=========================================="
    echo ""
    
    # 解析参数
    local mode="gateway"
    if [ "${1:-}" = "--full" ]; then
        mode="full"
    fi
    
    # 1. 检查前置条件
    check_prerequisites
    
    # 2. 检测架构
    ARCH=$(detect_architecture)
    log_info "检测到系统架构: $ARCH"
    
    # 3. 初始化环境变量
    init_env_file
    
    # 4. 创建必要目录
    create_directories
    
    # 5. 选择 Compose 文件
    COMPOSE_FILE=$(select_compose_file "$ARCH")
    log_info "使用配置文件: $COMPOSE_FILE"
    
    # 6. 启动服务
    start_services "$COMPOSE_FILE" "$ARCH" "$mode"
    
    echo ""
    echo "=========================================="
}

# 执行主函数
main "$@"
