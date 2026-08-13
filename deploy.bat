@echo off
chcp 65001 >nul
echo ===== 钉钉门店排班服务 - 一键部署 =====

REM 1. 检查 docker
where docker >nul 2>nul
if %errorlevel% neq 0 (
    echo 错误: 未检测到 docker，请先安装 Docker Desktop
    exit /b 1
)

REM 2. 检查 .env 是否已配置
if not exist ".env" (
    echo 未找到 .env 文件，从模板创建...
    copy .env.example .env >nul
    echo 请编辑 .env 文件，填入钉钉应用凭证等信息后重新运行本脚本
    exit /b 1
)

REM 3. 构建并启动
echo 构建镜像并启动服务...
docker compose up -d --build

REM 4. 等待服务就绪
echo 等待服务启动...
timeout /t 5 /nobreak >nul

REM 5. 健康检查
curl -sf http://localhost:8080/health >nul 2>nul
if %errorlevel% equ 0 (
    echo.
    echo 部署成功! 服务运行于 http://localhost:8080
    echo   健康检查: http://localhost:8080/health
    echo   回调地址: http://公网IP:8080/dingtalk/callback
) else (
    echo 警告: 健康检查未通过，请查看日志:
    docker compose logs --tail 50
)
