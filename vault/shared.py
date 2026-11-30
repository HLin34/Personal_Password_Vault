"""Entry and file operations used by both local interfaces."""

import secrets
import string
from contextlib import contextmanager

from .core import VaultError

FIELDS = ("title", "folder", "username")
PASSWORD_ALPHABET = string.ascii_letters + string.digits + "!@#$%&*+-=?"


@contextmanager
def write_lock(path):
    lock = path.with_name(path.name + ".lock")
    try:
        with lock.open("x"):
            pass
    except FileExistsError:
        raise VaultError("Vault is locked by another write.") from None
    try:
        yield
    finally:
        lock.unlink()


def vault_entries(data):
    entries = data.get("entries")
    if not isinstance(entries, list):
        raise VaultError("Invalid vault entries.")
    ids = set()
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise VaultError("Invalid vault entry.")
        # Accept entries created with the phase-one example structure.
        entry.setdefault("id", f"legacy-{index}")
        entry.setdefault("username", "")
        if any(not isinstance(entry.get(key), str) for key in (*FIELDS, "id", "password")):
            raise VaultError("Invalid vault entry.")
        if not entry["id"] or entry["id"] in ids:
            raise VaultError("Invalid or duplicate vault entry ID.")
        ids.add(entry["id"])
    return entries


def generate_password(length):
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))


def vault_path(path):
    path = path.resolve()
    if path.suffix != ".vault":
        raise VaultError("Vault files must use the .vault extension.")
    return path
