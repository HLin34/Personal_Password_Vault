# Personal_Password_Vault

A local Python password vault prototype for Windows 11. The command-line demo uses two fictional entries in the Bank and Online Courses categories. Use fictional credentials and a demo master password throughout.

## 1. Open the project in VS Code

Open the project folder via **File > Open Folder**, then open PowerShell via **Terminal > New Terminal**. Check that you have Python 3.13.

```powershell
python --version
```

Create a virtual environment to isolate this project's dependencies. If the project folder already contains a working `.venv`, skip this command.

```powershell
python -m venv .venv
```

If you have the VS Code Python extension, choose **Python: Select Interpreter** from the Command Palette and select `.venv\Scripts\python.exe`. The commands below use that interpreter directly.

## 2. Install dependencies

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt` pins the packages used for Argon2id, AES-GCM, and pytest.

## 3. Run the demo

```powershell
.\.venv\Scripts\python.exe -m vault
```

The demo writes two fictional entries to an encrypted file in a temporary directory, decrypts the file, checks the recovered entries, and removes the temporary directory. A successful run prints `Demo passed: encrypted and recovered 2 fake entries.`

## 4. Run the tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The tests cover Unicode round trips, a fresh salt and nonce for each encryption, incorrect or empty master passwords, file tampering, unsupported formats, and preservation of the original file when replacement fails.

## 5. Explore the encryption core

- `vault/core.py` provides `encrypt_vault`, `decrypt_vault`, `save_vault`, and `load_vault`.
- Each encryption generates a random 16-byte salt. Argon2id derives a 32-byte key from the master password using 64 MiB of memory, three iterations, and a parallelism of four. These settings are fixed for file format version 1.
- AES-256-GCM encrypts the full JSON payload with a fresh 12-byte nonce and authenticates the header and ciphertext. The file stores the format identifier, version, salt, nonce, and ciphertext with its authentication tag.
- Saving writes the encrypted bytes to a temporary file in the same directory and then replaces the destination. If writes overlap, the last successful replacement determines the stored contents.
- Decrypted data is held in Python process memory. Use this prototype with fictional credentials only.

[Argon2id documentation](https://argon2-cffi.readthedocs.io/en/25.1.0/api.html#argon2.low_level.hash_secret_raw) · [AES-GCM documentation](https://cryptography.io/en/stable/hazmat/primitives/aead/#cryptography.hazmat.primitives.ciphers.aead.AESGCM)

## Use the interactive commands

Run these commands in a PowerShell terminal from the project folder. Use a fictional master password and fictional entry passwords. The CLI prompts for passwords with hidden input. Each command opens the chosen file independently.

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m vault --file practice.vault init
& $python -m vault --file practice.vault add --title 'Demo Bank' --folder 'Bank' --username 'fake-user'
& $python -m vault --file practice.vault list --folder 'Bank'
```

Copy the entry ID from the list and replace the placeholder below.

```powershell
$id = '<entry ID>'
& $python -m vault --file practice.vault show $id
& $python -m vault --file practice.vault edit $id --folder 'Online Courses'
& $python -m vault --file practice.vault list --folder 'Online Courses'
& $python -m vault --file practice.vault delete $id
```

- Use `show --reveal` to print the entry password in the terminal, where it can remain visible in scrollback.
- Use `edit --change-password` to replace the entry password through hidden prompts.
- Deletion requires confirmation. The `init` command refuses to overwrite an existing vault.
- `--file` comes before the command and accepts paths ending in `.vault`. If omitted, commands use `demo.vault`. Running `python -m vault` without arguments still runs the temporary phase-one demo.
- CLI writes use a sibling `.vault.lock` file. If a process exits unexpectedly and leaves a lock behind, remove that lock only after checking that no command is still writing to its vault.

## Generate an entry password

Add `--generate` when creating or editing an entry. The default length is 24 characters. Supply a length from 16 to 128 to override it. The generator uses Python's `secrets` module and draws from letters, digits, and symbols. The CLI saves the result directly to the encrypted vault and displays it only when you explicitly use `show --reveal`.

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m vault --file practice.vault add --title 'Demo Course' --folder 'Online Courses' --generate 32
```

## Change the master password

```powershell
& $python -m vault --file practice.vault change-master-password
```

Enter the current master password, then enter the new one twice. The vault is re-encrypted before the file is replaced. Existing backup files still require the master password used when they were created.

## Back up and restore

```powershell
& $python -m vault --file practice.vault backup practice-backup.vault
& $python -m vault --file restored-practice.vault restore practice-backup.vault
```

The backup command verifies the vault and saves a byte-for-byte encrypted copy to a new file. It refuses to overwrite an existing backup. Restore verifies the backup using its master password. Restoring to an existing vault requires confirmation and replaces the whole vault. After restoring, unlock the resulting vault with the backup's master password.

## Open the Windows desktop interface

From PowerShell in the project folder, launch the desktop window:

```powershell
.\.venv\Scripts\python.exe -m vault.desktop
```

Choose **New vault** to create an empty vault. Pick a new `.vault` file and enter the fictional master password twice. Choose **Open vault** to unlock an existing practice file such as `practice.vault`.

Use the **Folder** selector and **Search** together to narrow the list. Search matches titles, folder names, and usernames. Use **New entry** or **Edit selected** to open the form, then choose **Save entry** to write your changes to the encrypted vault. **Generate** fills the masked password field using the length in the form. Choose **Lock** to close the vault and clear the list. If a CLI command changes the file while it is open, reopen it before saving in the desktop window.

Choose **Back up** while a vault is unlocked to save an encrypted copy to a new `.vault` file. To recover it, choose **Restore backup**, select the backup, and choose where to restore it. Enter the backup's master password. The desktop opens the restored vault after saving. If the destination already exists, the app asks for confirmation before replacing all its entries. To try restoration without changing your practice vault, choose a new destination such as `restored-practice.vault`.
