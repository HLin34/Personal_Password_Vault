import pytest

from vault.core import HEADER, VaultError, decrypt_vault, encrypt_vault, load_vault, save_vault

PASSWORD = "示範-only-passphrase"
DATA = {"entries": [{"folder": "網課", "password": "fictional-record-password"}]}


@pytest.fixture(scope="module")
def encrypted():
    return encrypt_vault(DATA, PASSWORD)


def test_round_trip(encrypted):
    assert decrypt_vault(encrypted, PASSWORD) == DATA
    assert b"fictional-record-password" not in encrypted


def test_fresh_salt_and_nonce(encrypted):
    _, _, first_salt, first_nonce = HEADER.unpack_from(encrypted)
    _, _, second_salt, second_nonce = HEADER.unpack_from(encrypt_vault(DATA, PASSWORD))
    assert first_salt != second_salt
    assert first_nonce != second_nonce


def test_wrong_password(encrypted):
    with pytest.raises(VaultError, match="Wrong master password or damaged vault"):
        decrypt_vault(encrypted, "wrong-demo-password")


@pytest.mark.parametrize("offset", [5, 21, HEADER.size, -1])
def test_tampering(encrypted, offset):
    modified = bytearray(encrypted)
    modified[offset] ^= 1
    with pytest.raises(VaultError, match="Wrong master password or damaged vault"):
        decrypt_vault(bytes(modified), PASSWORD)


@pytest.mark.parametrize("blob", [b"", b"PVLT\xff" + bytes(48)])
def test_invalid_format(blob):
    with pytest.raises(VaultError):
        decrypt_vault(blob, PASSWORD)


def test_empty_password():
    with pytest.raises(ValueError, match="cannot be empty"):
        encrypt_vault(DATA, "")


def test_save_replaces_existing_file(tmp_path):
    path = tmp_path / "test.vault"
    save_vault(path, DATA, PASSWORD)
    assert load_vault(path, PASSWORD) == DATA
    save_vault(path, {"entries": []}, PASSWORD)
    assert load_vault(path, PASSWORD) == {"entries": []}
    assert list(tmp_path.iterdir()) == [path]


def test_failed_replace_preserves_previous_file(tmp_path, monkeypatch):
    path = tmp_path / "test.vault"
    save_vault(path, DATA, PASSWORD)
    original = path.read_bytes()

    def fail_replace(self, target):
        raise PermissionError("Simulated file lock")

    monkeypatch.setattr(type(path), "replace", fail_replace)
    with pytest.raises(PermissionError):
        save_vault(path, {"entries": []}, PASSWORD)
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]
