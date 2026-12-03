"""Launch the local demo with the settings in the repository's .env file."""

import os
from pathlib import Path

from .app import create_app


ROOT = Path(__file__).resolve().parents[1]
SETTINGS = {"LESIONCAM_PORT", "LESIONCAM_MODEL_MANIFEST", "LESIONCAM_UPLOAD_POLICY", "LESIONCAM_GALLERY_MANIFEST"}


def load_local_environment():
    try:
        lines = (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return

    values = {}
    for line in lines:
        name, separator, value = line.partition("=")
        if separator and name.strip() in SETTINGS:
            values[name.strip()] = value.strip()
    for name, value in values.items():
        os.environ.setdefault(name, value)


def main():
    load_local_environment()
    port = int(os.environ.get("LESIONCAM_PORT", "5000"))
    create_app().run(host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=False, load_dotenv=False)


if __name__ == "__main__":
    main()
