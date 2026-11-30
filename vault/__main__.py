"""Run a round trip using fictional data in a temporary directory."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .cli import run
from .core import load_vault, save_vault


def main() -> None:
    records = {
        "entries": [
            {"folder": "Bank", "title": "Demo Bank", "password": "fictional-bank-01"},
            {"folder": "Online Courses", "title": "Demo Course", "password": "fictional-course-02"},
        ]
    }
    demo_password = "demo-only-master-passphrase"
    with TemporaryDirectory() as directory:
        path = Path(directory) / "demo.vault"
        save_vault(path, records, demo_password)
        restored = load_vault(path, demo_password)
        if restored != records:
            raise RuntimeError("Demo verification failed.")
    print(f"Demo passed: encrypted and recovered {len(restored['entries'])} fake entries.")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run(sys.argv[1:])
    else:
        main()
