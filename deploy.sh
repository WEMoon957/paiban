#!/usr/bin/env bash
# ============================================================
# 钉钉门店排班服务 - Linux 一键部署脚本
# 用法: bash deploy.sh
# ============================================================
set -euo pipefail

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

info()  { echo -e "${GREEN}[INFO]${NC} $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC} $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*"; }

# ============================================================
# 1. 检查 docker 环境
# ============================================================
check_docker() {
    if ! command -v docker &> /dev/null; then
        error "未检测到 docker，请先安装 Docker: https://docs.docker.com/engine/install/"
        exit 1
    fi

    # 兼容 docker compose（v2）与 docker-compose（v1）
    if docker compose version &> /dev/null; then
        COMPOSE="docker compose"
    elif command -v docker-compose &> /dev/null; then
        COMPOSE="docker-compose"
    else
        error "未检测到 docker compose 插件，请安装 Docker Compose"
        exit 1
    fi
    info "使用 $COMPOSE"
}

# ============================================================
# 2. 准备 .env 配置
# ============================================================
prepare_env() {
    if [ ! -f ".env" ]; then
        info "未找到 .env，从模板创建 .env.example -> .env"
        cp .env.example .env
        echo ""
        error "请先编辑 .env 文件，填入以下必填项后重新运行本脚本："
        echo ""
        echo "  DINGTALK_APP_KEY      钉钉应用 AppKey"
        echo "  DINGTALK_APP_SECRET   钉钉应用 AppSecret"
        echo "  DINGTALK_TOKEN        事件订阅签名 token"
        echo "  DINGTALK_AES_KEY      事件订阅加密 aes_key（43位）"
        echo "  STORE_NAME            门店名（用于自动解析部门/考勤组/班次）"
        echo ""
        echo "  编辑命令: vim .env"
        exit 1
    fi
}

# ============================================================
# 3. 校验必填项
# ============================================================
check_required() {
    info "校验 .env 配置..."

    local missing=0
    local placeholder="your_app_key"

    check_var() {
        local key="$1"
        local val
        val=$(grep -E "^${key}=" .env | head -n1 | cut -d'=' -f2- | tr -d '"' | tr -d "'" | xargs)
        if [ -z "$val" ] || [ "$val" = "$placeholder" ]; then
            error "必填项 ${key} 未填写"
            missing=1
        fi
    }

    check_var "DINGTALK_APP_KEY"
    check_var "DINGTALK_APP_SECRET"
    check_var "DINGTALK_TOKEN"
    check_var "DINGTALK_AES_KEY"
    check_var "STORE_NAME"

    # aes_key 长度校验（标准 43 位）
    local aes_key
    aes_key=$(grep -E "^DINGTALK_AES_KEY=" .env | head -n1 | cut -d'=' -f2- | tr -d '"' | tr -d "'" | xargs)
    if [ -n "$aes_key" ] && [ "${#aes_key}" -ne 43 ]; then
        error "DINGTALK_AES_KEY 长度应为 43 位，当前为 ${#aes_key} 位，请核对"
        missing=1
    fi

    if [ "$missing" -ne 0 ]; then
        error "存在未填写的必填项，请编辑 .env 后重试"
        exit 1
    fi
    info "配置校验通过"
}

# ============================================================
# 4. 构建并启动
# ============================================================
deploy() {
    info "构建镜像并启动服务..."
    $COMPOSE up -d --build
}

# ============================================================
# 5. 健康检查
# ============================================================
health_check() {
    info "等待服务启动..."
    sleep 5

    local max_retry=12
    local retry=0
    while [ $retry -lt $max_retry ]; do
        if curl -sf http://localhost:8080/health > /dev/null 2>&1; then
            echo ""
            info "部署成功! 服务运行于 http://localhost:8080"
            echo ""
            echo "  ┌─────────────────────────────────────────────┐"
            echo "  │  健康检查  http://localhost:8080/health      │"
            echo "  │  回调地址  http://<公网IP>:8080/dingtalk/callback │"
            echo "  │  手动触发  POST http://localhost:8080/trigger/<taskId> │"
            echo "  └─────────────────────────────────────────────┘"
            echo ""
            info "请在钉钉开放平台「事件订阅」配置回调地址"
            return 0
        fi
        retry=$((retry + 1))
        sleep 5
    done

    warn "健康检查未通过，请查看日志："
    $COMPOSE logs --tail 50
    exit 1
}

# ============================================================
# 主流程
# ============================================================
main() {
    echo ""
    echo "============================================"
    echo "   钉钉门店排班服务 - 一键部署"
    echo "============================================"
    echo ""

    check_docker
    prepare_env
    check_required
    deploy
    health_check
}

main "$@"
