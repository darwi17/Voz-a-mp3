import json, logging, os, time
from shared.core import *
from .dsp import UserError, prepare_sample, split_text, export_mp3

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                    handlers=[logging.StreamHandler(), logging.FileHandler(STORAGE / "worker.log")])
log = logging.getLogger("worker")

def clone(model, job, p):
    import torch

    wav = SAMPLES / f"{job}.wav"
    seconds = prepare_sample(SAMPLES / job, wav)
    gpt, spk = model.get_conditioning_latents(audio_path=[str(wav)])
    torch.save({"gpt": gpt.cpu(), "spk": spk.cpu()}, VOICES / f"{job}.pt")
    db().execute("INSERT OR REPLACE INTO voices VALUES(?,?,?,?,?)",
                 (job, p["name"], p["language"], round(seconds, 1), time.time()))

def speak(model, job, p):
    import torch

    vid = p["voice_id"]
    if vid.startswith("base:"):
        v = model.speaker_manager.speakers[vid[5:]]
        gpt, spk = v["gpt_cond_latent"], v["speaker_embedding"]
    else:
        path = VOICES / f"{vid}.pt"
        if not path.exists():
            raise UserError("Esa voz ya no existe.")
        v = torch.load(path, weights_only=True)
        gpt, spk = v["gpt"], v["spk"]
    device = next(model.parameters()).device
    chunks = []
    blocks = split_text(p["text"])
    for i, (text, pause) in enumerate(blocks, 1):
        log.info("job=%s bloque %d/%d", job, i, len(blocks))
        r = model.inference(text, p["language"], gpt.to(device), spk.to(device),
                            speed=p["speed"], temperature=0.65)
        chunks.append((r["wav"], pause))
    export_mp3(chunks, 24000, OUTPUTS / f"{job}.mp3", p["title"])

def cleanup():
    limit = time.time() - env("RETENTION_HOURS", 24) * 3600
    busy = {r["id"] for r in db().execute("SELECT id FROM jobs WHERE status IN('queued','processing')")}
    for f in [*SAMPLES.iterdir(), *OUTPUTS.iterdir()]:
        if f.stat().st_mtime < limit and f.name.split(".")[0] not in busy:
            f.unlink(missing_ok=True)

def main():
    if os.getenv("COQUI_TOS_AGREED") != "1":
        raise RuntimeError("Confirma la licencia no comercial de XTTS-v2 en COQUI_TOS_AGREED.")

    from TTS.api import TTS

    log.info("Cargando XTTS-v2 (la primera vez descarga unos 2 GB)...")
    model = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(env("DEVICE", "cpu")).synthesizer.tts_model
    db().execute("UPDATE jobs SET status='queued' WHERE status='processing'")  # recupera caídas
    log.info("Worker listo")
    while True:
        j = db().execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
        if not j:
            cleanup(); time.sleep(1); continue
        job, attempt = j["id"], j["attempts"] + 1
        db().execute("UPDATE jobs SET status='processing', attempts=? WHERE id=?", (attempt, job))
        status, error = "completed", None
        try:
            {"clone": clone, "tts": speak}[j["type"]](model, job, json.loads(j["payload"]))
        except UserError as e:
            status, error = "failed", str(e)
        except Exception:
            log.exception("job=%s intento=%d", job, attempt)
            status = "queued" if attempt < 3 else "failed"
            error = "Error al procesar el audio." if status == "failed" else None
            time.sleep(2 * attempt)
        db().execute("UPDATE jobs SET status=?, error=? WHERE id=?", (status, error, job))
        log.info("job=%s estado=%s", job, status)
        if status != "queued":
            for f in SAMPLES.glob(f"{job}*"):
                f.unlink()

if __name__ == "__main__":
    main()
