"""Command-line operations for the local vault."""

import argparse
import json
import warnings
from contextlib import contextmanager
from getpass import GetPassWarning, getpass
from pathlib import Path
from uuid import uuid4

from .core import VaultError, load_vault, save_vault

FIELDS = ("title", "folder", "username")


def _secret(prompt):
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        return getpass(prompt)


@contextmanager
def _write_lock(path):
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


def _entries(data):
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


def _find(entries, entry_id):
    for entry in entries:
        if entry["id"] == entry_id:
            return entry
    raise VaultError("No entry with that ID.")


def _new_secret(prompt):
    value = _secret(prompt)
    if not value:
        raise VaultError("Password cannot be empty.")
    if value != _secret("Confirm password: "):
        raise VaultError("Passwords do not match.")
    return value


def _fields(entry, args):
    for field in FIELDS:
        value = getattr(args, field)
        if value is not None:
            entry[field] = value
    if not entry.get("title", "").strip():
        raise VaultError("Title cannot be empty.")


def _print_entries(entries, show_password=False):
    fields = ("id", *FIELDS, "password") if show_password else ("id", *FIELDS)
    visible = [{field: entry[field] for field in fields} for entry in entries]
    print(json.dumps(visible, indent=2))


def _read(args, path):
    entries = _entries(load_vault(path, _secret("Master password: ")))
    if args.command == "show":
        _print_entries([_find(entries, args.id)], args.reveal)
    else:
        if args.folder is not None:
            folder = args.folder.casefold()
            entries = [entry for entry in entries if entry["folder"].casefold() == folder]
        _print_entries(entries)


def _write(args, path):
    if args.command == "init":
        if path.exists() or path.is_symlink():
            raise VaultError("Vault file already exists.")
        password = _new_secret("New master password: ")
        save_vault(path, {"entries": []}, password)
        print("Vault created.")
        return

    password = _secret("Master password: ")
    data = load_vault(path, password)
    entries = _entries(data)
    if args.command == "add":
        entry = {"id": uuid4().hex, "folder": "", "username": ""}
        _fields(entry, args)
        entry["password"] = _new_secret("Entry password: ")
        entries.append(entry)
    else:
        entry = _find(entries, args.id)
        if args.command == "delete":
            if input("Delete this entry? [y/N] ").strip().lower() != "y":
                print("Deletion cancelled.")
                return
            entries.remove(entry)
        else:
            _fields(entry, args)
            if args.change_password:
                entry["password"] = _new_secret("New entry password: ")
    save_vault(path, data, password)
    print(f"{args.command.capitalize()} successful. Entry ID: {entry['id']}")


def _parser():
    parser = argparse.ArgumentParser(description="Local vault for fictional credentials.")
    parser.add_argument("--file", type=Path, default=Path("demo.vault"), help="vault path (default: demo.vault)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="create an empty vault")
    listing = commands.add_parser("list", help="list entry details without passwords")
    listing.add_argument("--folder", help="filter by exact folder name, ignoring case")
    show = commands.add_parser("show", help="view one entry by ID")
    show.add_argument("id")
    show.add_argument("--reveal", action="store_true", help="print the entry password")
    for command in ("add", "edit"):
        editor = commands.add_parser(command, help=f"{command} an entry")
        editor.add_argument("--title", required=command == "add")
        editor.add_argument("--folder")
        editor.add_argument("--username")
        if command == "edit":
            editor.add_argument("id")
            editor.add_argument("--change-password", action="store_true")
    delete = commands.add_parser("delete", help="delete an entry after confirmation")
    delete.add_argument("id")
    return parser


def run(argv):
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        # Resolve aliases so concurrent invocations use the same lock path.
        path = args.file.resolve()
        if path.suffix != ".vault":
            raise VaultError("Vault files must use the .vault extension.")
        if args.command in ("list", "show"):
            _read(args, path)
        else:
            with _write_lock(path):
                _write(args, path)
    except GetPassWarning:
        parser.exit(1, "Error: A terminal with hidden password input is required.\n")
    except (EOFError, KeyboardInterrupt):
        parser.exit(1, "\nError: Operation cancelled.\n")
    except (OSError, ValueError, VaultError) as error:
        parser.exit(1, f"Error: {error}\n")
