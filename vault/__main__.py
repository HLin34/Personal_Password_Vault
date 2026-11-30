"""Run a round trip using fictional data in a temporary directory."""

from pathlib import Path
from tempfile import TemporaryDirectory

from .core import load_vault, save_vault


def main() -> None:
    records = {
        "entries": [
            {"folder": "銀行", "title": "示範銀行", "password": "fictional-bank-01"},
            {"folder": "網課", "title": "示範課程", "password": "fictional-course-02"},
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
    main()
