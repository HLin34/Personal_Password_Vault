"""Command-line operations for the local vault."""

import argparse
import json
import secrets
import string
import warnings
from contextlib import contextmanager
from getpass import GetPassWarning, getpass
from pathlib import Path
from uuid import uuid4

from .core import (
    VaultError,
    decrypt_vault,
    load_vault,
    read_vault_bytes,
    save_vault,
    write_vault_bytes,
)

FIELDS = ("title", "folder", "username")
PASSWORD_ALPHABET = string.ascii_letters + string.digits + "!@#$%&*+-=?"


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


def _generated_password(length):
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))


def _password_length(value):
    length = int(value)
    if not 16 <= length <= 128:
        raise argparse.ArgumentTypeError("password length must be between 16 and 128")
    return length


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
    if args.command == "change-master-password":
        new_password = _new_secret("New master password: ")
        if new_password == password:
            raise VaultError("New master password must differ from the current one.")
        save_vault(path, data, new_password)
        print("Master password changed.")
        return

    if args.command == "add":
        entry = {"id": uuid4().hex, "folder": "", "username": ""}
        _fields(entry, args)
        entry["password"] = (
            _generated_password(args.generate)
            if args.generate is not None
            else _new_secret("Entry password: ")
        )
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
            if args.generate is not None:
                entry["password"] = _generated_password(args.generate)
            elif args.change_password:
                entry["password"] = _new_secret("New entry password: ")
    save_vault(path, data, password)
    print(f"{args.command.capitalize()} successful. Entry ID: {entry['id']}")


def _vault_path(path):
    path = path.resolve()
    if path.suffix != ".vault":
        raise VaultError("Vault files must use the .vault extension.")
    return path


def _transfer(args, path):
    backup = _vault_path(args.backup_file)
    if backup == path:
        raise VaultError("Vault and backup must use different files.")

    restoring = args.command == "restore"
    source, target = (backup, path) if restoring else (path, backup)
    with _write_lock(target):
        exists = target.exists() or target.is_symlink()
        if exists and not restoring:
            raise VaultError("Backup file already exists.")
        blob = read_vault_bytes(source)
        prompt = "Backup master password: " if restoring else "Master password: "
        _entries(decrypt_vault(blob, _secret(prompt)))
        if restoring and exists:
            if input("Replace the current vault with this backup? [y/N] ").strip().lower() != "y":
                print("Restore cancelled.")
                return
        write_vault_bytes(target, blob)
    print("Vault restored." if restoring else "Encrypted backup created.")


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
        password_options = editor.add_mutually_exclusive_group()
        password_options.add_argument(
            "--generate", nargs="?", const=24, type=_password_length, metavar="LENGTH",
            help="generate and store a password (16–128 characters, default: 24)",
        )
        if command == "edit":
            editor.add_argument("id")
            password_options.add_argument("--change-password", action="store_true")
    delete = commands.add_parser("delete", help="delete an entry after confirmation")
    delete.add_argument("id")
    commands.add_parser("change-master-password", help="re-encrypt the vault with a new master password")
    backup = commands.add_parser("backup", help="copy the authenticated vault to a new backup file")
    backup.add_argument("backup_file", type=Path)
    restore = commands.add_parser("restore", help="verify a backup and restore it")
    restore.add_argument("backup_file", type=Path)
    return parser


def run(argv):
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        # Resolve aliases so concurrent invocations use the same lock path.
        path = _vault_path(args.file)
        if args.command in ("list", "show"):
            _read(args, path)
        elif args.command in ("backup", "restore"):
            _transfer(args, path)
        else:
            with _write_lock(path):
                _write(args, path)
    except GetPassWarning:
        parser.exit(1, "Error: A terminal with hidden password input is required.\n")
    except (EOFError, KeyboardInterrupt):
        parser.exit(1, "\nError: Operation cancelled.\n")
    except (OSError, ValueError, VaultError) as error:
        parser.exit(1, f"Error: {error}\n")
