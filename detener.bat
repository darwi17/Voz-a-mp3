@echo off
setlocal
cd /d "%~dp0"

where docker >nul 2>nul
if errorlevel 1 (
  echo No se encontro Docker. Instala Docker Desktop para detener la aplicacion.
  exit /b 1
)
docker compose down
if errorlevel 1 (
  echo No se pudo detener la aplicacion. Comprueba que Docker Desktop este iniciado.
  exit /b 1
)
echo Aplicacion detenida. Los audios, las voces y el modelo se conservaron.
