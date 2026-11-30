"""Version 1 authenticated vault files."""

import json
import os
import struct
from pathlib import Path
from tempfile import NamedTemporaryFile

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"PVLT"
VERSION = 1
HEADER = struct.Struct(">4sB16s12s")
TAG_SIZE = 16
MAX_PLAINTEXT = 8 * 1024 * 1024
MAX_FILE_SIZE = HEADER.size + TAG_SIZE + MAX_PLAINTEXT


class VaultError(Exception):
    """The vault format is invalid or authentication failed."""


def _derive_key(password: str, salt: bytes) -> bytes:
    if not password:
        raise ValueError("Master password cannot be empty.")
    # These parameters are fixed by the v1 file format.
    return hash_secret_raw(
        secret=password.encode("utf-8"),
        salt=salt,
        time_cost=3,
        memory_cost=65536,
        parallelism=4,
        hash_len=32,
        type=Type.ID,
        version=19,
    )


def encrypt_vault(data: dict, password: str) -> bytes:
    """Encrypt a JSON-compatible dictionary and return the vault file bytes."""
    if not isinstance(data, dict):
        raise TypeError("Vault data must be a dictionary.")
    plaintext = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(plaintext) > MAX_PLAINTEXT:
        raise VaultError("Vault data exceeds the 8 MiB limit.")
    salt = os.urandom(16)
    nonce = os.urandom(12)
    header = HEADER.pack(MAGIC, VERSION, salt, nonce)
    ciphertext = AESGCM(_derive_key(password, salt)).encrypt(nonce, plaintext, header)
    return header + ciphertext


def decrypt_vault(blob: bytes, password: str) -> dict:
    """Authenticate the complete vault file before decoding any data."""
    if not HEADER.size + TAG_SIZE <= len(blob) <= MAX_FILE_SIZE:
        raise VaultError("Invalid vault file size.")
    header = blob[:HEADER.size]
    magic, version, salt, nonce = HEADER.unpack(header)
    if magic != MAGIC or version != VERSION:
        raise VaultError("Unsupported vault file format.")
    try:
        plaintext = AESGCM(_derive_key(password, salt)).decrypt(
            nonce, blob[HEADER.size:], header
        )
    except InvalidTag:
        raise VaultError("Wrong master password or damaged vault.") from None
    try:
        data = json.loads(plaintext.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        raise VaultError("Invalid vault contents.") from None
    if not isinstance(data, dict):
        raise VaultError("Invalid vault contents.")
    return data


def save_vault(path: Path, data: dict, password: str) -> None:
    """Encrypt data and atomically save it."""
    write_vault_bytes(path, encrypt_vault(data, password))


def write_vault_bytes(path: Path, blob: bytes) -> None:
    """Write previously encrypted bytes and replace the destination after flushing."""
    temporary_path = None
    try:
        with NamedTemporaryFile(
            dir=path.parent, suffix=".vault.tmp", delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(blob)
            temporary.flush()
            os.fsync(temporary.fileno())
        temporary_path.replace(path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def read_vault_bytes(path: Path) -> bytes:
    """Read up to the supported file size plus one byte to detect oversize files."""
    with path.open("rb") as file:
        return file.read(MAX_FILE_SIZE + 1)


def load_vault(path: Path, password: str) -> dict:
    """Read and authenticate a vault file."""
    return decrypt_vault(read_vault_bytes(path), password)
