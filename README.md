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
