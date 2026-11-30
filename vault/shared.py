"""Entry and file operations used by both local interfaces."""

import secrets
import string
from contextlib import contextmanager

from .core import VaultError, decrypt_vault, read_vault_bytes, write_vault_bytes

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


def backup_vault(source, target, password):
    """Verify a vault and save its encrypted bytes to a new file."""
    if source == target:
        raise VaultError("Vault and backup must use different files.")
    with write_lock(target):
        if target.exists() or target.is_symlink():
            raise VaultError("Backup file already exists.")
        blob = read_vault_bytes(source)
        vault_entries(decrypt_vault(blob, password))
        write_vault_bytes(target, blob)


def restore_vault(source, target, password, confirm_replace):
    """Validate a backup before asking to replace an existing file."""
    if source == target:
        raise VaultError("Vault and backup must use different files.")
    blob = read_vault_bytes(source)
    data = decrypt_vault(blob, password)
    vault_entries(data)
    with write_lock(target):
        if (target.exists() or target.is_symlink()) and not confirm_replace():
            return None
        write_vault_bytes(target, blob)
    return blob, data
