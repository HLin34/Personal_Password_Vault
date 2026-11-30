import tkinter as tk

import pytest

from vault.core import VaultError, load_vault, save_vault
from vault import desktop
from vault.desktop import EntryDialog, VaultWindow


@pytest.fixture
def window():
    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"Tk display unavailable: {error}")
    root.withdraw()
    desktop = VaultWindow(root)
    try:
        yield desktop
    finally:
        desktop.close()


def test_desktop_unlock_search_save_edit_and_lock(window, tmp_path):
    path = tmp_path / "test.vault"
    password = "demo-master"
    save_vault(path, {"entries": []}, password)

    with pytest.raises(VaultError, match="Wrong master password"):
        window.unlock(path, "wrong-fake-master")
    assert window.path is None
    window.unlock(path, password)

    bank = {"title": "Demo Bank", "folder": "Bank", "username": "fake-user", "password": "fake-bank"}
    course = {"title": "Demo Course", "folder": "Online Courses", "username": "", "password": "fake-course"}
    window.save_entry(None, bank)
    window.save_entry(None, course)
    assert len(window.tree.get_children()) == 2

    window.folder.current(1)
    window.refresh()
    row, = window.tree.get_children()
    assert window.tree.item(row, "values") == ("Demo Bank", "Bank", "fake-user")
    window.query.set("course")
    assert not window.tree.get_children()
    window.folder.current(0)
    window.refresh()
    row, = window.tree.get_children()
    assert window.tree.item(row, "values")[0] == "Demo Course"

    first = load_vault(path, password)["entries"][1]
    window.save_entry(1, {**course, "title": "Updated Course"})
    updated = load_vault(path, password)["entries"][1]
    assert updated["id"] == first["id"]
    assert updated["title"] == "Updated Course"
    assert updated["password"] == "fake-course"

    window.lock()
    assert not window.tree.get_children()
    assert window.password is None


def test_desktop_refuses_to_overwrite_external_changes(window, tmp_path):
    path = tmp_path / "test.vault"
    password = "demo-master"
    save_vault(path, {"entries": []}, password)
    window.unlock(path, password)
    save_vault(path, {"entries": []}, "changed-demo-master")
    external = path.read_bytes()

    with pytest.raises(VaultError, match="changed on disk"):
        window.save_entry(None, {"title": "Demo", "folder": "", "username": "", "password": "fake"})
    assert path.read_bytes() == external
    assert not window.tree.get_children()


def test_entry_form_generates_and_masks_password(window, monkeypatch):
    monkeypatch.setattr(desktop, "generate_password", lambda length: "x" * length)
    actions = []

    def fill_form():
        dialog = next(child for child in window.root.winfo_children() if isinstance(child, EntryDialog))
        try:
            dialog.values["title"].set("Demo")
            dialog.length.set("32")
            dialog.generate()
            actions.append(dialog.password_input.cget("show"))
            dialog.apply()
        finally:
            dialog.destroy()

    window.root.after(1, fill_form)
    dialog = EntryDialog(window.root, {})
    assert actions == ["•"]
    assert dialog.result["title"] == "Demo"
    assert dialog.result["password"] == "x" * 32
