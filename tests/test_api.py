import json

from fastapi.testclient import TestClient
import pytest

from apps.api import main
from shared import core
from workers.audio.worker import main as worker_main


def client_with_storage(tmp_path, monkeypatch):
    storage = tmp_path / "storage"
    storage.mkdir()
    monkeypatch.setattr(core, "STORAGE", storage)
    monkeypatch.setattr(main, "SAMPLES", storage / "samples")
    monkeypatch.setattr(main, "VOICES", storage / "voices")
    monkeypatch.setattr(main, "OUTPUTS", storage / "outputs")
    for directory in (main.SAMPLES, main.VOICES, main.OUTPUTS):
        directory.mkdir()
    monkeypatch.setenv("COQUI_TOS_AGREED", "1")
    return TestClient(main.app)


def test_pwa_resources_are_served(tmp_path, monkeypatch):
    client = client_with_storage(tmp_path, monkeypatch)

    assert client.get("/").status_code == 200
    assert client.get("/manifest.webmanifest").json()["name"] == "Voz a MP3"
    assert "install" in client.get("/service-worker.js").text
    assert client.get("/icon.svg").headers["content-type"].startswith("image/svg+xml")


def test_homepage_has_language_fallback_and_server_diagnostic(tmp_path, monkeypatch):
    client = client_with_storage(tmp_path, monkeypatch)

    html = client.get("/").text
    assert html.count('<option value="es" selected>Español</option>') == 2
    assert html.count('<option value="en">Inglés</option>') == 2
    assert "http://127.0.0.1:<puerto>" in html
    assert "window.location.protocol==='file:'" in html
    assert "Procesando voz..." in html
    assert ">Texto a voz</button>" in html


def test_api_config_and_base_voices(tmp_path, monkeypatch):
    client = client_with_storage(tmp_path, monkeypatch)

    config = client.get("/api/config").json()
    assert config["languages"][:2] == ["es", "en"]
    assert config["default_language"] == "es"
    base_voices = client.get("/api/voices").json()
    assert base_voices
    assert all(voice["base"] for voice in base_voices)


def test_voice_upload_requires_consent_and_queues_job(tmp_path, monkeypatch):
    client = client_with_storage(tmp_path, monkeypatch)

    denied = client.post(
        "/api/voices",
        files={"file": ("sample.wav", b"audio", "audio/wav")},
        data={"name": "Mi voz", "language": "es"},
    )
    assert denied.status_code == 400
    assert not list(main.SAMPLES.iterdir())
    assert core.db().execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0

    response = client.post(
        "/api/voices",
        files={"file": ("sample.wav", b"audio", "audio/wav")},
        data={"name": "Mi voz", "language": "es", "consent": "true"},
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    assert (main.SAMPLES / job_id).read_bytes() == b"audio"
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "queued"
    job = core.db().execute("SELECT type, payload FROM jobs WHERE id=?", (job_id,)).fetchone()
    assert job["type"] == "clone"
    assert json.loads(job["payload"]) == {"name": "Mi voz", "language": "es"}

def test_voice_upload_rejects_missing_license_before_writing_sample(tmp_path, monkeypatch):
    client = client_with_storage(tmp_path, monkeypatch)
    monkeypatch.setenv("COQUI_TOS_AGREED", "0")

    response = client.post(
        "/api/voices",
        files={"file": ("sample.wav", b"audio", "audio/wav")},
        data={"name": "Mi voz", "language": "es", "consent": "true"},
    )

    assert response.status_code == 403
    assert not list(main.SAMPLES.iterdir())
    assert core.db().execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0


def test_voice_upload_enforces_size_limit(tmp_path, monkeypatch):
    client = client_with_storage(tmp_path, monkeypatch)
    monkeypatch.setattr(main, "MAX_MB", 0)

    response = client.post(
        "/api/voices",
        files={"file": ("sample.wav", b"x", "audio/wav")},
        data={"name": "Mi voz", "language": "es", "consent": "true"},
    )

    assert response.status_code == 413
    assert not list(main.SAMPLES.iterdir())


def test_tts_queues_without_loading_xtts(tmp_path, monkeypatch):
    client = client_with_storage(tmp_path, monkeypatch)

    response = client.post(
        "/api/tts",
        json={"text": "Hola, mundo.", "voice_id": "base:Ana Florence"},
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "queued"
    job = core.db().execute("SELECT type, payload FROM jobs WHERE id=?", (job_id,)).fetchone()
    assert job["type"] == "tts"
    assert json.loads(job["payload"])["text"] == "Hola, mundo."

def test_tts_rejects_missing_license_before_queuing(tmp_path, monkeypatch):
    client = client_with_storage(tmp_path, monkeypatch)
    monkeypatch.setenv("COQUI_TOS_AGREED", "0")

    response = client.post(
        "/api/tts",
        json={"text": "Hola.", "voice_id": "base:Ana Florence"},
    )

    assert response.status_code == 403
    assert core.db().execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0


def test_tts_enforces_text_limit(tmp_path, monkeypatch):
    client = client_with_storage(tmp_path, monkeypatch)
    monkeypatch.setattr(main, "MAX_CHARS", 3)

    response = client.post(
        "/api/tts",
        json={"text": "texto", "voice_id": "base:Ana Florence"},
    )

    assert response.status_code == 400
    assert core.db().execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0


def test_worker_rejects_missing_license_before_loading_xtts(monkeypatch):
    monkeypatch.delenv("COQUI_TOS_AGREED", raising=False)

    with pytest.raises(RuntimeError, match="licencia no comercial"):
        worker_main()


def test_web_entrypoint_rejects_missing_license_before_starting_services(monkeypatch):
    import web

    monkeypatch.setenv("COQUI_TOS_AGREED", "0")
    monkeypatch.setattr(
        web,
        "Thread",
        lambda **kwargs: pytest.fail("El worker no debe iniciarse sin licencia."),
    )

    with pytest.raises(RuntimeError, match="licencia no comercial"):
        web.main()


def test_web_entrypoint_starts_worker_and_uses_configured_port(monkeypatch):
    import web

    started = {}

    class FakeThread:
        def __init__(self, **kwargs):
            started["worker"] = kwargs["target"]
            started["thread_name"] = kwargs["name"]
            started["daemon"] = kwargs["daemon"]

        def start(self):
            started["thread_started"] = True

    def run(app, **kwargs):
        started["app"] = app
        started["server"] = kwargs

    monkeypatch.setenv("COQUI_TOS_AGREED", "1")
    monkeypatch.setenv("PORT", "7860")
    monkeypatch.setattr(web, "Thread", FakeThread)
    monkeypatch.setattr(web.uvicorn, "run", run)

    web.main()

    assert started["worker"] is worker_main
    assert started["thread_name"] == "xtts-worker"
    assert started["daemon"] is True
    assert started["thread_started"] is True
    assert started["app"] is main.app
    assert started["server"] == {"host": "0.0.0.0", "port": 7860}


def test_tts_rejects_unknown_voice_and_missing_job(tmp_path, monkeypatch):
    client = client_with_storage(tmp_path, monkeypatch)

    response = client.post(
        "/api/tts",
        json={"text": "Hola.", "voice_id": "no-existe"},
    )
    assert response.status_code == 400
    assert client.get("/api/jobs/no-existe").status_code == 404


def test_mp3_download_requires_completed_job(tmp_path, monkeypatch):
    client = client_with_storage(tmp_path, monkeypatch)
    job_id = "pending-job"
    (main.OUTPUTS / f"{job_id}.mp3").write_bytes(b"not-ready")
    core.db().execute(
        "INSERT INTO jobs(id,type,payload,status,created) VALUES(?,?,?,?,?)",
        (job_id, "tts", "{}", "processing", 0),
    )

    assert client.get(f"/api/jobs/{job_id}/mp3").status_code == 409
