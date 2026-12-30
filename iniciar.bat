@echo off
setlocal
cd /d "%~dp0"

where docker >nul 2>nul
if errorlevel 1 (
  echo No se encontro Docker. Instala Docker Desktop y vuelve a intentarlo.
  exit /b 1
)
docker info >nul 2>nul
if errorlevel 1 (
  echo Docker Desktop no esta iniciado. Abrelo, espera a que este listo e intenta de nuevo.
  exit /b 1
)
docker compose version >nul 2>nul
if errorlevel 1 (
  echo Esta instalacion de Docker no incluye Docker Compose.
  exit /b 1
)

if not exist ".env" (
  echo XTTS-v2 utiliza una licencia CPML: este modelo solo puede usarse con fines no comerciales.
  echo Consulta la licencia antes de continuar: https://coqui.ai/cpml
  choice /C YN /N /M "Aceptas la licencia no comercial de XTTS-v2 y deseas continuar? [Y/N] "
  if errorlevel 2 (
    echo No se creo .env y la aplicacion no se inicio.
    exit /b 1
  )
  copy /Y ".env.example" ".env" >nul
  if errorlevel 1 (
    echo No se pudo crear .env desde .env.example.
    exit /b 1
  )
  goto accept_license
)

findstr /X /C:"COQUI_TOS_AGREED=1" ".env" >nul
if not errorlevel 1 goto license_accepted
echo XTTS-v2 utiliza una licencia CPML: este modelo solo puede usarse con fines no comerciales.
echo Consulta la licencia antes de continuar: https://coqui.ai/cpml
choice /C YN /N /M "Aceptas la licencia no comercial de XTTS-v2 y deseas continuar? [Y/N] "
if errorlevel 2 (
  echo La licencia no fue aceptada. La aplicacion no se iniciara.
  exit /b 1
)

:accept_license
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p='.env'; $c=Get-Content $p; $c=$c -replace '^COQUI_TOS_AGREED=.*$', 'COQUI_TOS_AGREED=1'; Set-Content -Path $p -Value $c -Encoding ascii"
if errorlevel 1 (
  echo No se pudo guardar la aceptacion de licencia en .env.
  exit /b 1
)

:license_accepted
docker compose up -d --build
if errorlevel 1 (
  echo No se pudo iniciar la aplicacion. Revisa Docker Desktop y los archivos del proyecto.
  exit /b 1
)

echo Esperando a que la API este lista...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$url='http://localhost:8000/api/config'; $until=(Get-Date).AddMinutes(5); while((Get-Date) -lt $until) { try { Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3 | Out-Null; exit 0 } catch { Start-Sleep -Seconds 2 } }; exit 1"
if errorlevel 1 (
  echo La API no respondio a tiempo. Ultimos registros:
  docker compose logs --tail=80
  exit /b 1
)

start "" "http://localhost:8000"
echo Aplicacion lista en http://localhost:8000
