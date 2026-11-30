import json

import pytest

from vault import cli
from vault.core import load_vault, save_vault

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
