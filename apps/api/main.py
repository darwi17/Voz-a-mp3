import json
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from shared.core import *

app = FastAPI(title="Voz a MP3")
LANGS = ["es", "en", "pt", "fr", "it", "de"]
DEFAULT_LANG = "es"
BASE = ["Ana Florence", "Claribel Dervla", "Damien Black", "Viktor Eka"]
MAX_MB, MAX_CHARS = env("MAX_UPLOAD_MB", 20), env("MAX_TEXT_CHARS", 5000)

@app.get("/")
def home():
    return FileResponse(ROOT / "apps/web/index.html")

@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(ROOT / "apps/web/manifest.webmanifest",
                        media_type="application/manifest+json")

@app.get("/service-worker.js")
def service_worker():
    return FileResponse(ROOT / "apps/web/service-worker.js",
                        media_type="application/javascript")

@app.get("/icon.svg")
def icon():
    return FileResponse(ROOT / "apps/web/icon.svg", media_type="image/svg+xml")

@app.get("/api/config")
def config():
    return {"languages": LANGS, "default_language": DEFAULT_LANG,
            "max_chars": MAX_CHARS, "max_mb": MAX_MB}

@app.get("/api/voices")
def voices():
    cloned = [dict(r) | {"base": False} for r in db().execute("SELECT * FROM voices ORDER BY created DESC")]
    return cloned + [{"id": f"base:{n}", "name": f"{n} (base)", "base": True} for n in BASE]

@app.post("/api/voices", status_code=202)
def clone(file: UploadFile = File(...), name: str = Form(..., min_length=1, max_length=60),
          language: str = Form("es"), consent: bool = Form(False)):
    if not license_accepted():
        raise HTTPException(403, "Debes aceptar la licencia no comercial de XTTS-v2 antes de usar la aplicación.")
    if not consent:
        raise HTTPException(400, "Debes confirmar que tienes autorización para usar esta voz.")
    if not name.strip():
        raise HTTPException(400, "Escribe un nombre para la voz.")
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in {"wav", "mp3", "m4a", "webm", "ogg", "mp4"} or language not in LANGS:
        raise HTTPException(400, "Formato o idioma no admitido (usa WAV, MP3 o M4A).")
    data = file.file.read(MAX_MB * 1024 * 1024 + 1)
    if len(data) > MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"El archivo supera {MAX_MB} MB.")
    job = new_id()
    (SAMPLES / job).write_bytes(data)
    enqueue(job, "clone", json.dumps({"name": name.strip(), "language": language}))
    return {"job_id": job}

@app.delete("/api/voices/{voice_id}", status_code=204)
def delete_voice(voice_id: str):
    if db().execute("DELETE FROM voices WHERE id=?", (voice_id,)).rowcount:
        (VOICES / f"{voice_id}.pt").unlink(missing_ok=True)

class TTS(BaseModel):
    text: str
    voice_id: str
    language: str = DEFAULT_LANG
    speed: float = Field(1.0, ge=0.7, le=1.4)
    title: str = Field("Mi audio", max_length=80)

@app.post("/api/tts", status_code=202)
def tts(r: TTS):
    if not license_accepted():
        raise HTTPException(403, "Debes aceptar la licencia no comercial de XTTS-v2 antes de usar la aplicación.")
    if not r.text.strip() or len(r.text) > MAX_CHARS:
        raise HTTPException(400, f"Escribe entre 1 y {MAX_CHARS} caracteres.")
    known = r.voice_id in {f"base:{n}" for n in BASE} or \
        db().execute("SELECT 1 FROM voices WHERE id=?", (r.voice_id,)).fetchone()
    if not known or r.language not in LANGS:
        raise HTTPException(400, "Voz o idioma no válido.")
    job = new_id()
    enqueue(job, "tts", r.model_dump_json())
    return {"job_id": job}

def find(job_id):
    row = db().execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Trabajo no encontrado.")
    return row

@app.get("/api/jobs/{job_id}")
def status(job_id: str):
    j = find(job_id)
    return {"id": j["id"], "status": j["status"], "error": j["error"]}

@app.get("/api/jobs/{job_id}/mp3")
def mp3(job_id: str):
    job = find(job_id)
    if job["status"] != "completed":
        raise HTTPException(409, "El trabajo aún no ha terminado correctamente.")
    path = OUTPUTS / f"{job_id}.mp3"
    if not path.exists():
        raise HTTPException(404, "El MP3 no está listo o ya se borró.")
    return FileResponse(path, media_type="audio/mpeg", filename="audio.mp3")
