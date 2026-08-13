#!/usr/bin/env bash
# ============================================================
# 钉钉门店排班服务 - Docker 一键部署（纯 docker 命令）
# 用法: bash docker-deploy.sh
# 不依赖 docker compose，仅需安装 Docker
# ============================================================
set -euo pipefail

IMAGE="dingtalk-scheduling:latest"
CONTAINER="dingtalk-scheduling"
PORT="8080"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()  { echo -e "${GREEN}[INFO]${NC} $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC} $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*"; }

# 1. 检查 docker
if ! command -v docker &> /dev/null; then
    error "未检测到 docker，请先安装：https://docs.docker.com/engine/install/"
    exit 1
fi

# 2. 准备 .env
if [ ! -f ".env" ]; then
    info "未找到 .env，从 .env.example 创建"
    cp .env.example .env
    error "请编辑 .env 填入配置后重新运行："
    echo ""
    echo "  必填项："
    echo "    DINGTALK_APP_KEY / DINGTALK_APP_SECRET"
    echo "    DINGTALK_TOKEN / DINGTALK_AES_KEY(43位)"
    echo "    STORE_NAME（门店名，自动解析部门/考勤组/班次）"
    echo ""
    echo "  编辑：vim .env"
    exit 1
fi

# 3. 构建镜像
info "构建镜像 $IMAGE ..."
docker build -t "$IMAGE" .

# 4. 停止并删除旧容器（幂等）
if docker ps -a --format '{{.Names}}' | grep -q "^${CONTAINER}$"; then
    info "移除旧容器 $CONTAINER"
    docker rm -f "$CONTAINER" > /dev/null
fi

# 5. 运行容器
info "启动容器 $CONTAINER ..."
docker run -d \
    --name "$CONTAINER" \
    --restart unless-stopped \
    -p "$PORT:8080" \
    --env-file .env \
    -v "$(pwd)/logs:/app/logs" \
    --memory 512m \
    --cpus 1.0 \
    --read-only \
    --tmpfs /tmp:size=64m,mode=1777 \
    --security-opt no-new-privileges:true \
    "$IMAGE"

# 6. 健康检查
info "等待服务启动..."
sleep 3
if docker inspect --format='{{.State.Health.Status}}' "$CONTAINER" 2>/dev/null | grep -q "healthy"; then
    echo ""
    info "部署成功! 服务运行于 http://localhost:$PORT"
    echo ""
    echo "  ┌─────────────────────────────────────────────┐"
    echo "  │  健康检查  http://localhost:8080/health      │"
    echo "  │  回调地址  http://<公网IP>:8080/dingtalk/callback │"
    echo "  │  手动触发  POST /trigger/<taskId>            │"
    echo "  └─────────────────────────────────────────────┘"
else
    warn "健康检查未通过，查看日志："
    docker logs --tail 50 "$CONTAINER"
    exit 1
fi
