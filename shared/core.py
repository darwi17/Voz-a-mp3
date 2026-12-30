import os, sqlite3, time, uuid
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
STORAGE = ROOT / "storage"
SAMPLES, VOICES, OUTPUTS = (STORAGE / n for n in ("samples", "voices", "outputs"))
for d in (SAMPLES, VOICES, OUTPUTS):
    d.mkdir(parents=True, exist_ok=True)

def env(name, default):
    return type(default)(os.getenv(name, default))

def license_accepted():
    return os.getenv("COQUI_TOS_AGREED") == "1"

def db():
    c = sqlite3.connect(STORAGE / "app.db", timeout=30, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("""CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, type TEXT, payload TEXT,
        status TEXT, error TEXT, attempts INTEGER DEFAULT 0, created REAL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS voices(id TEXT PRIMARY KEY, name TEXT, language TEXT,
        duration REAL, created REAL)""")
    return c

def new_id():
    return uuid.uuid4().hex

def enqueue(job_id, kind, payload):
    db().execute("INSERT INTO jobs(id,type,payload,status,created) VALUES(?,?,?,'queued',?)",
                 (job_id, kind, payload, time.time()))
