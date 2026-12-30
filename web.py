import os
from threading import Thread

import uvicorn

from apps.api.main import app
from shared.core import license_accepted
from workers.audio.worker import main as worker_main


def main():
    if not license_accepted():
        raise RuntimeError(
            "Acepta la licencia no comercial de XTTS-v2 y configura "
            "COQUI_TOS_AGREED=1 antes de iniciar."
        )

    Thread(target=worker_main, name="xtts-worker", daemon=True).start()
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "7860")))


if __name__ == "__main__":
    main()
