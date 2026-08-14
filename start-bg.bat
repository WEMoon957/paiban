@echo off
cd /d "%~dp0"
if not exist logs mkdir logs
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p = Start-Process -FilePath 'python' -ArgumentList @('-m','uvicorn','src.server:app','--host','0.0.0.0','--port','8080') -WorkingDirectory '%~dp0' -WindowStyle Hidden -RedirectStandardOutput '%~dp0logs\server.out.log' -RedirectStandardError '%~dp0logs\server.err.log' -PassThru; $p.Id | Out-File -Encoding ascii '%~dp0logs\server.pid'"
echo started. logs: logs\server.out.log / logs\server.err.log, pid: logs\server.pid
