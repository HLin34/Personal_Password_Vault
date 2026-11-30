import json

import pytest

from vault import cli, shared
from vault.core import VaultError, load_vault, save_vault

MASTER = "fictional-master"
ENTRY_PASSWORD = "fictional-entry"


@pytest.fixture
def invoke(tmp_path, monkeypatch):
    path = tmp_path / "test.vault"

    def command(*args, secrets=(MASTER,)):
        answers = iter(secrets)
        monkeypatch.setattr(cli, "_secret", lambda prompt: next(answers))
        cli.run(["--file", str(path), *args])

    return path, command


def test_full_workflow(invoke, capsys, monkeypatch):
    path, command = invoke
    command("init", secrets=(MASTER, MASTER))
    command("add", "--title", "Demo bank", "--folder", "Bank", "--username", "fake",
            secrets=(MASTER, ENTRY_PASSWORD, ENTRY_PASSWORD))
    capsys.readouterr()
    assert ENTRY_PASSWORD.encode() not in path.read_bytes()

    command("list", "--folder", "bank")
    entries = json.loads(capsys.readouterr().out)
    assert len(entries) == 1
    entry_id = entries[0]["id"]
    assert "password" not in entries[0]

    command("list", "--folder", "Online Courses")
    assert json.loads(capsys.readouterr().out) == []
    command("show", entry_id)
    assert "password" not in json.loads(capsys.readouterr().out)[0]
    command("show", entry_id, "--reveal")
    assert json.loads(capsys.readouterr().out)[0]["password"] == ENTRY_PASSWORD

    command("edit", entry_id, "--folder", "Online Courses", "--change-password",
            secrets=(MASTER, "new-fake", "new-fake"))
    assert load_vault(path, MASTER)["entries"][0]["password"] == "new-fake"
    assert load_vault(path, MASTER)["entries"][0]["folder"] == "Online Courses"

    monkeypatch.setattr("builtins.input", lambda prompt: "")
    command("delete", entry_id)
    assert len(load_vault(path, MASTER)["entries"]) == 1
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    command("delete", entry_id)
    assert load_vault(path, MASTER)["entries"] == []


def test_failed_attempts_preserve_vault(invoke):
    path, command = invoke
    command("init", secrets=(MASTER, MASTER))
    original = path.read_bytes()

    for arguments, secrets in [
        (("init",), ()),
        (("add", "--title", "Demo"), ("wrong-fake",)),
        (("add", "--title", "Demo"), (MASTER, "first", "second")),
    ]:
        with pytest.raises(SystemExit) as error:
            command(*arguments, secrets=secrets)
        assert error.value.code == 1
        assert path.read_bytes() == original
        assert not path.with_suffix(".vault.lock").exists()


def test_existing_lock_blocks_write(invoke):
    path, command = invoke
    lock = path.with_suffix(".vault.lock")
    lock.touch()
    with pytest.raises(SystemExit) as error:
        command("init", secrets=())
    assert error.value.code == 1
    assert not path.exists()
    assert lock.exists()


def test_legacy_entries_can_be_edited(invoke):
    path, command = invoke
    save_vault(path, {"entries": [{"title": "Demo", "folder": "Bank", "password": ENTRY_PASSWORD}]}, MASTER)
    command("edit", "legacy-1", "--username", "fake")
    assert load_vault(path, MASTER)["entries"][0] == {
        "id": "legacy-1", "title": "Demo", "folder": "Bank",
        "username": "fake", "password": ENTRY_PASSWORD,
    }

def test_generate_on_add_and_edit_without_printing_password(invoke, capsys, monkeypatch):
    path, command = invoke
    monkeypatch.setattr(shared.secrets, "choice", lambda alphabet: alphabet[0])
    command("init", secrets=(MASTER, MASTER))
    command("add", "--title", "Demo", "--generate")
    entry = load_vault(path, MASTER)["entries"][0]
    assert entry["password"] == "a" * 24
    assert entry["password"] not in capsys.readouterr().out

    command("edit", entry["id"], "--generate", "32")
    assert load_vault(path, MASTER)["entries"][0]["password"] == "a" * 32
    assert "a" * 32 not in capsys.readouterr().out
    before = path.read_bytes()
    with pytest.raises(SystemExit) as error:
        command("edit", entry["id"], "--generate", "15", secrets=())
    assert error.value.code == 2
    assert path.read_bytes() == before


def test_master_password_rotation_preserves_entries(invoke):
    path, command = invoke
    data = {"entries": [{"id": "demo", "title": "Demo", "folder": "",
                         "username": "", "password": ENTRY_PASSWORD}]}
    save_vault(path, data, MASTER)
    replacement = "another-fictional-master"
    command("change-master-password", secrets=(MASTER, replacement, replacement))
    assert load_vault(path, replacement) == data
    with pytest.raises(VaultError, match="Wrong master password"):
        load_vault(path, MASTER)


def test_failed_rotation_preserves_original_vault(invoke, monkeypatch):
    path, command = invoke
    command("init", secrets=(MASTER, MASTER))
    original = path.read_bytes()

    def fail_replace(self, target):
        raise PermissionError("Simulated file lock")

    monkeypatch.setattr(type(path), "replace", fail_replace)
    with pytest.raises(SystemExit) as error:
        command("change-master-password", secrets=(MASTER, "new-fake", "new-fake"))
    assert error.value.code == 1
    assert path.read_bytes() == original
    assert load_vault(path, MASTER) == {"entries": []}


def test_backup_and_restore(invoke, monkeypatch):
    path, command = invoke
    backup = path.with_name("backup.vault")
    command("init", secrets=(MASTER, MASTER))
    original = path.read_bytes()
    command("backup", str(backup))
    assert backup.read_bytes() == original

    with pytest.raises(SystemExit) as error:
        command("backup", str(backup), secrets=())
    assert error.value.code == 1
    assert backup.read_bytes() == original

    command("add", "--title", "Demo", "--generate")
    changed = path.read_bytes()
    with pytest.raises(SystemExit) as error:
        command("restore", str(backup), secrets=("wrong-fake-master",))
    assert error.value.code == 1
    assert path.read_bytes() == changed

    monkeypatch.setattr("builtins.input", lambda prompt: "")
    command("restore", str(backup))
    assert path.read_bytes() == changed
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    command("restore", str(backup))
    assert path.read_bytes() == original
    assert load_vault(path, MASTER) == {"entries": []}


def test_restore_into_new_file(invoke):
    path, command = invoke
    backup = path.with_name("backup.vault")
    save_vault(backup, {"entries": []}, MASTER)
    command("restore", str(backup))
    assert path.read_bytes() == backup.read_bytes()
