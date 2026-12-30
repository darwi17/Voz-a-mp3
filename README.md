---
title: Voz a MP3
emoji: 🎙️
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# Voz a MP3

Aplicación local en español para clonar una voz con autorización y convertir texto a MP3. No tiene inicio de sesión ni está diseñada para publicarse en internet. No agregues reglas de router, túneles ni reenvíos de puertos: el servicio solo escucha en tu propio equipo.

## Motor y licencia

La aplicación ejecuta `coqui-tts` y el modelo XTTS-v2 localmente, sin pagar por uso de una API ni por minuto de generación. El código de la biblioteca se distribuye bajo su propia licencia; el modelo XTTS-v2 está sujeto a la licencia CPML, que limita su uso a fines no comerciales. Lee y acepta esa licencia antes de descargar o utilizar el modelo; “gratuito en local” no significa uso comercial gratuito.

## Instalación sencilla en Windows

1. Instala [Docker Desktop](https://www.docker.com/products/docker-desktop/) y ábrelo. Espera hasta que indique que Docker está funcionando.
2. Descomprime este proyecto y abre la carpeta donde está `iniciar.bat`.
3. Haz doble clic en `iniciar.bat`.
4. La primera vez, el programa te pedirá confirmar que aceptas la licencia no comercial de XTTS-v2. Lee la [licencia CPML](https://coqui.ai/cpml) antes de responder. Si no la aceptas, no se creará `.env` ni se iniciará la aplicación.
5. Cuando termine, se abrirá <http://localhost:8000>. En el navegador puedes instalar la aplicación desde el menú **Instalar aplicación** o **Añadir a pantalla de inicio**.

El botón `iniciar.bat` requiere Docker Desktop. La primera instalación construye la imagen y el primer arranque descarga el modelo XTTS-v2 (aproximadamente 2 GB). Puede tardar varios minutos y requiere conexión a internet. Mantén Docker Desktop abierto. La imagen usa PyTorch CPU; CUDA no está configurado ni habilitado. El procesamiento en CPU puede ser lento.

## Despliegue en Hugging Face Spaces

El Dockerfile también sirve como Docker Space: `web.py` ejecuta la API y el worker en un mismo contenedor, y escucha en el puerto 7860. La configuración del Space está declarada en los metadatos YAML de este README.

La aplicación no tiene inicio de sesión: crea el Space como **privado** para no exponer voces ni audios. Antes de iniciar el Space, acepta la licencia CPML de XTTS-v2 y configura `COQUI_TOS_AGREED=1` en sus variables/secretos; si no se acepta, el contenedor no arranca. Necesitarás hardware con memoria suficiente para el modelo XTTS-v2 (aproximadamente 2 GB de descarga, además de la memoria del proceso). Los archivos guardados dentro de un Space pueden perderse al reiniciarlo si no habilitas almacenamiento persistente.

Para apagarla, ejecuta `detener.bat`. No elimina tus audios, las voces clonadas ni el modelo descargado. Para volver a iniciar, ejecuta `iniciar.bat`.

## Uso básico

1. En **Clonar voz**, escribe un nombre y carga un audio o graba con el micrófono.
2. Usa una grabación clara, sin música ni ruido, idealmente de 20 a 60 segundos.
3. Marca la casilla solo si es tu voz o tienes autorización expresa de su titular. Pulsa **Clonar voz** y espera a que el estado indique que terminó.
4. Abre **Texto a MP3**, selecciona una voz, idioma y velocidad, escribe el texto y pulsa **Generar MP3**.
5. Escucha el resultado o descárgalo desde el enlace.

## Uso responsable y privacidad

- XTTS-v2 se ofrece bajo la licencia CPML y solo permite uso no comercial. Comprueba la licencia vigente y tus obligaciones antes de utilizar el modelo.
- Clona únicamente tu voz o una voz para la que tengas autorización expresa. Eres responsable del audio, el texto y el uso de los resultados.
- No hay cuentas, autenticación ni protección para varios usuarios. No expongas este servicio a internet ni a otras redes. Docker Compose enlaza el puerto exclusivamente a `127.0.0.1`.
- La configuración inicial deja `COQUI_TOS_AGREED=0`; la API rechaza la clonación y el TTS hasta que la licencia se acepta. `iniciar.bat` solicita la aceptación y solo entonces cambia esa opción a `1`. La API también comprueba la autorización específica para clonar la voz antes de guardar el audio o crear el trabajo.
- Los audios, voces, trabajos y la base de datos permanecen en `storage/` en tu equipo. El modelo se conserva en un volumen de Docker. No compartas ni publiques esos archivos.
- La PWA guarda en caché únicamente la interfaz y sus recursos estáticos; las rutas `/api` siempre van directamente a la aplicación y nunca se guardan en caché.

## Requisitos y solución de problemas

- Para iniciar con doble clic: Windows 10/11 de 64 bits, Docker Desktop en ejecución, conexión a internet para descargar la imagen y el modelo XTTS-v2, y espacio libre para ambos (el modelo ocupa aproximadamente 2 GB).
- Alternativa para desarrollo sin Docker: Python 3.11 y FFmpeg/ffprobe instalados. Sigue la sección de desarrollo para instalar las dependencias de Python e iniciar API y worker manualmente. Esta alternativa no hace que `iniciar.bat` funcione sin Docker.
- Para desarrollo local y las pruebas DSP, instala FFmpeg (incluye `ffprobe`) con `winget install --id Gyan.FFmpeg.Shared --exact`, abre una terminal nueva y verifica con `ffmpeg -version` y `ffprobe -version`. También puedes instalar un paquete de FFmpeg desde [ffmpeg.org](https://ffmpeg.org/download.html) y agregar su carpeta `bin` al `PATH`.
- Si `iniciar.bat` indica que no encuentra Docker, instala Docker Desktop, ábrelo y vuelve a intentarlo.
- Si la API no responde, abre una terminal en esta carpeta y ejecuta `docker compose logs --tail=100`. Revisa que el puerto local 8000 esté libre.
- Para reiniciar los servicios: `docker compose restart`. Para ver su estado: `docker compose ps`.
- No borres el volumen de Docker si quieres conservar el modelo descargado. Los datos de usuario están en `storage/`.
- La publicación local de Docker usa `127.0.0.1:8000:8000`. Solo para acceder desde otro equipo de una red privada de confianza, puedes reemplazar en `docker-compose.yml` esa dirección por la IP privada fija de este equipo, por ejemplo `192.168.1.20:8000:8000`, y reiniciar con `docker compose up -d`. Como no hay inicio de sesión, cualquiera que alcance esa dirección podrá usar la API: no abras el puerto en el router, no uses un túnel y no publiques el servicio en internet.

## Desarrollo y pruebas

Las pruebas de `tests/` ejercitan la API, el procesamiento de audio y los recursos PWA sin cargar ni descargar XTTS-v2. Necesitan Python 3.11, FFmpeg y las dependencias de prueba:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-test.txt
python -m pytest -q
```

La API de desarrollo puede iniciarse con `uvicorn apps.api.main:app --host 127.0.0.1 --port 8000`. Para procesar trabajos reales, acepta primero la licencia, copia `.env.example` como `.env`, instala PyTorch CPU (igual que hace Docker) y las dependencias de la aplicación:

```powershell
Copy-Item .env.example .env
# Ejecuta esta línea solo después de aceptar la licencia CPML no comercial:
(Get-Content .env) -replace '^COQUI_TOS_AGREED=0$', 'COQUI_TOS_AGREED=1' | Set-Content .env
python -m pip install torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
python -m workers.audio.worker
```

El worker descargará el modelo XTTS-v2 la primera vez.

El workflow de GitHub Actions ejecuta las pruebas y construye la imagen. En push a `main` o a una etiqueta `v*`, también publica la imagen en GitHub Container Registry (`ghcr.io`).
