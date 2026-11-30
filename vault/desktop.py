"""Tkinter desktop interface for a local practice vault."""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from uuid import uuid4

from .core import VaultError, decrypt_vault, encrypt_vault, read_vault_bytes, write_vault_bytes
from .shared import (
    FIELDS, backup_vault, generate_password, restore_vault, vault_entries, vault_path, write_lock,
)

VAULT_FILE_TYPES = [("Vault files", "*.vault")]


class EntryDialog(simpledialog.Dialog):
    def __init__(self, parent, entry):
        self.entry = entry
        super().__init__(parent, "Edit entry" if entry else "New entry")

    def body(self, parent):
        parent.columnconfigure(1, weight=1)
        self.values = {}
        for row, field in enumerate((*FIELDS, "password")):
            ttk.Label(parent, text=field.capitalize()).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=6)
            value = tk.StringVar(value=self.entry.get(field, ""))
            self.values[field] = value
            widget = ttk.Entry(parent, textvariable=value, width=38, show="•" if field == "password" else "")
            widget.grid(row=row, column=1, sticky="ew", pady=6)
            if field == "title":
                first = widget
            if field == "password":
                self.password_input = widget

        controls = ttk.Frame(parent)
        controls.grid(row=4, column=1, sticky="w", pady=(4, 8))
        self.reveal = tk.BooleanVar()
        ttk.Checkbutton(controls, text="Show", variable=self.reveal, command=self.toggle_password).pack(side="left")
        self.length = tk.StringVar(value="24")
        ttk.Label(controls, text="Length").pack(side="left", padx=(18, 5))
        ttk.Spinbox(controls, from_=16, to=128, width=4, textvariable=self.length).pack(side="left")
        ttk.Button(controls, text="Generate", command=self.generate).pack(side="left", padx=(8, 0))
        return first

    def buttonbox(self):
        buttons = ttk.Frame(self, padding=(0, 8, 0, 12))
        buttons.pack()
        ttk.Button(buttons, text="Save entry", command=self.ok).pack(side="left", padx=5)
        ttk.Button(buttons, text="Cancel", command=self.cancel).pack(side="left", padx=5)
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

    def toggle_password(self):
        self.password_input.configure(show="" if self.reveal.get() else "•")

    def generate(self):
        try:
            length = int(self.length.get())
        except ValueError:
            length = 0
        if not 16 <= length <= 128:
            messagebox.showerror("Invalid length", "Enter a length from 16 to 128.", parent=self)
            return
        self.values["password"].set(generate_password(length))
        self.reveal.set(False)
        self.toggle_password()

    def validate(self):
        if self.values["title"].get().strip() and self.values["password"].get():
            return True
        messagebox.showerror("Incomplete entry", "Enter a title and a password.", parent=self)
        return False

    def apply(self):
        self.result = {field: value.get() for field, value in self.values.items()}


class VaultWindow:
    def __init__(self, root):
        self.root = root
        root.title("Personal Password Vault")
        root.geometry("860x520")
        root.minsize(650, 380)

        page = ttk.Frame(root, padding=24)
        page.pack(fill="both", expand=True)
        heading = ttk.Frame(page)
        heading.pack(fill="x")
        ttk.Label(heading, text="Personal Password Vault", font=("Segoe UI", 20, "bold")).pack(side="left")
        self.lock_button = ttk.Button(heading, text="Lock", command=self.lock)
        self.lock_button.pack(side="right")
        ttk.Button(heading, text="Open vault…", command=self.open_vault).pack(side="right", padx=8)
        self.summary = ttk.Label(page)
        self.summary.pack(anchor="w", pady=(4, 8))
        files = ttk.Frame(page)
        files.pack(fill="x", pady=(0, 12))
        ttk.Button(files, text="New vault…", command=self.new_vault).pack(side="left")
        self.backup_button = ttk.Button(files, text="Back up…", command=self.back_up)
        self.backup_button.pack(side="left", padx=8)
        ttk.Button(files, text="Restore backup…", command=self.restore_backup).pack(side="left")

        controls = ttk.Frame(page)
        controls.pack(fill="x", pady=(0, 10))
        ttk.Label(controls, text="Search").pack(side="left")
        self.query = tk.StringVar()
        self.search = ttk.Entry(controls, textvariable=self.query, width=24)
        self.search.pack(side="left", padx=(6, 14))
        ttk.Label(controls, text="Folder").pack(side="left")
        self.folder = ttk.Combobox(controls, state="readonly", width=18)
        self.folder.pack(side="left", padx=6)
        self.edit_button = ttk.Button(controls, text="Edit selected", command=self.edit_selected)
        self.edit_button.pack(side="right")
        self.add_button = ttk.Button(controls, text="New entry", command=self.edit_entry)
        self.add_button.pack(side="right", padx=8)

        table = ttk.Frame(page)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, columns=FIELDS, show="headings", selectmode="browse")
        for field, width in zip(FIELDS, (245, 165, 180)):
            self.tree.heading(field, text=field.capitalize())
            self.tree.column(field, width=width, minwidth=85)
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(fill="y", side="right")
        self.tree.pack(fill="both", expand=True)
        self.status = ttk.Label(page)
        self.status.pack(anchor="w", pady=(10, 0))

        self.query.trace_add("write", lambda *_: self.refresh())
        self.folder.bind("<<ComboboxSelected>>", lambda event: self.refresh())
        self.tree.bind("<<TreeviewSelect>>", lambda event: self.update_selection())
        self.tree.bind("<Double-1>", self.on_row_double_click)
        self.tree.bind("<Return>", lambda event: self.edit_selected())
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.lock()

    def lock(self):
        self.path = None
        self.password = None
        self.blob = None
        self.data = {"entries": []}
        self.summary.configure(text="Open a .vault file containing fictional credentials.")
        self.lock_button.configure(state="disabled")
        self.backup_button.configure(state="disabled")
        self.add_button.configure(state="disabled")
        self.search.configure(state="disabled")
        self.folder.configure(state="disabled", values=("All folders",))
        self.folder.current(0)
        self.query.set("")

    def close(self):
        self.lock()
        self.root.destroy()

    def open_vault(self):
        selected = filedialog.askopenfilename(
            parent=self.root, title="Open vault", filetypes=VAULT_FILE_TYPES
        )
        if not selected:
            return
        password = simpledialog.askstring(
            "Unlock vault", "Master password", show="•", parent=self.root
        )
        if password is None:
            return
        try:
            self.unlock(Path(selected), password)
        except (OSError, ValueError, VaultError) as error:
            messagebox.showerror("Could not unlock vault", str(error), parent=self.root)

    def choose_destination(self, title):
        selected = filedialog.asksaveasfilename(
            parent=self.root, title=title, defaultextension=".vault",
            filetypes=VAULT_FILE_TYPES, confirmoverwrite=False,
        )
        return Path(selected) if selected else None

    def new_vault(self):
        selected = self.choose_destination("Create a new vault")
        if selected is None:
            return
        title = "New vault"
        try:
            path = vault_path(selected)
            if path.exists():
                raise VaultError("Vault file already exists.")
            password = simpledialog.askstring(title, "New master password", show="•", parent=self.root)
            if password is None:
                return
            if not password:
                raise VaultError("Master password cannot be empty.")
            confirmation = simpledialog.askstring(title, "Confirm master password", show="•", parent=self.root)
            if confirmation is None:
                return
            if password != confirmation:
                raise VaultError("Passwords do not match.")
            with write_lock(path):
                if path.exists() or path.is_symlink():
                    raise VaultError("Vault file already exists.")
                data = {"entries": []}
                blob = encrypt_vault(data, password)
                write_vault_bytes(path, blob)
            self.show_vault(path, password, blob, data)
        except (OSError, ValueError, VaultError) as error:
            messagebox.showerror("Could not create vault", str(error), parent=self.root)

    def back_up(self):
        if self.path is None:
            return
        target = self.choose_destination("Save an encrypted backup")
        if target is None:
            return
        try:
            backup_vault(self.path, vault_path(target), self.password)
        except (OSError, ValueError, VaultError) as error:
            messagebox.showerror("Could not back up vault", str(error), parent=self.root)
        else:
            messagebox.showinfo("Backup created", "The encrypted backup was saved.", parent=self.root)

    def restore_backup(self):
        source = filedialog.askopenfilename(
            parent=self.root, title="Open an encrypted backup", filetypes=VAULT_FILE_TYPES
        )
        if not source:
            return
        target = self.choose_destination("Restore vault to")
        if target is None:
            return
        password = simpledialog.askstring(
            "Restore backup", "Backup master password", show="•", parent=self.root
        )
        if password is None:
            return
        try:
            target = vault_path(target)

            def confirm_replace():
                return messagebox.askyesno(
                    "Replace existing vault?",
                    f"Replace {target.name} with the backup? All current entries in that file will be replaced.",
                    default=messagebox.NO, parent=self.root,
                )

            restored = restore_vault(vault_path(Path(source)), target, password, confirm_replace)
            if restored is not None:
                self.show_vault(target, password, *restored)
        except (OSError, ValueError, VaultError) as error:
            messagebox.showerror("Could not restore vault", str(error), parent=self.root)

    def unlock(self, path, password):
        path = vault_path(path)
        blob = read_vault_bytes(path)
        data = decrypt_vault(blob, password)
        vault_entries(data)
        self.show_vault(path, password, blob, data)

    def show_vault(self, path, password, blob, data):
        self.lock()
        self.path, self.password, self.blob, self.data = path, password, blob, data
        self.summary.configure(text=path.name)
        self.lock_button.configure(state="normal")
        self.backup_button.configure(state="normal")
        self.add_button.configure(state="normal")
        self.search.configure(state="normal")
        self.folder.configure(state="readonly")
        self.refresh_folders()
        self.refresh()
        self.search.focus_set()

    def refresh_folders(self):
        selected = self.folder.current()
        previous = self.folders[selected - 1] if selected > 0 else None
        self.folders = sorted({entry["folder"] for entry in self.data["entries"]}, key=str.casefold)
        labels = [f"Folder: {name}" if name else "(No folder)" for name in self.folders]
        self.folder.configure(values=("All folders", *labels))
        self.folder.current(self.folders.index(previous) + 1 if previous in self.folders else 0)

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        index = self.folder.current()
        selected_folder = self.folders[index - 1] if index > 0 else None
        query = self.query.get().strip().casefold()
        count = 0
        for row, entry in enumerate(self.data["entries"]):
            if selected_folder is not None and entry["folder"] != selected_folder:
                continue
            if not any(query in entry[field].casefold() for field in FIELDS):
                continue
            self.tree.insert("", "end", iid=str(row), values=tuple(entry[field] for field in FIELDS))
            count += 1
        self.status.configure(text=f"{count} of {len(self.data['entries'])} entries" if self.path else "Vault locked")
        self.update_selection()

    def update_selection(self):
        self.edit_button.configure(state="normal" if self.tree.selection() else "disabled")

    def on_row_double_click(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            self.edit_entry(int(row))

    def edit_selected(self):
        selection = self.tree.selection()
        if selection:
            self.edit_entry(int(selection[0]))

    def edit_entry(self, index=None):
        current = self.data["entries"][index] if index is not None else {}
        dialog = EntryDialog(self.root, current)
        if dialog.result is None:
            return
        try:
            self.save_entry(index, dialog.result)
        except (OSError, ValueError, VaultError) as error:
            messagebox.showerror("Could not save entry", str(error), parent=self.root)

    def save_entry(self, index, values):
        if self.path is None:
            raise VaultError("Open a vault before saving.")
        entries = self.data["entries"].copy()
        if index is None:
            entries.append({"id": uuid4().hex, **values})
        else:
            entries[index] = {**entries[index], **values}
        updated = {**self.data, "entries": entries}
        with write_lock(self.path):
            if read_vault_bytes(self.path) != self.blob:
                raise VaultError("The vault changed on disk. Reopen it before saving.")
            blob = encrypt_vault(updated, self.password)
            write_vault_bytes(self.path, blob)
        self.blob, self.data = blob, updated
        self.refresh_folders()
        self.refresh()


def main():
    root = tk.Tk()
    VaultWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
