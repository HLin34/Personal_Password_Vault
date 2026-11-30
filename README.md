# Personal Password Vault

這是 Windows 11 上的 Python 本機練習專案。請使用假資料與示範主密碼。範例用「銀行」與「網課」當作兩筆資料的分類欄位，目前的操作入口是終端機示範。

## 1. 在 VS Code 開啟專案

選擇「檔案 → 開啟資料夾」，開啟 `personal-password-vault`。再選擇「終端機 → 新增終端機」，在 PowerShell 確認 Python 版本。

```powershell
python --version
```

本專案使用 Python 3.13。虛擬環境把這個專案的套件和其他 Python 專案隔開。若資料夾內已有 `.venv`，可略過建立指令。

```powershell
python -m venv .venv
```

若已安裝 VS Code 的 Python 擴充功能，可從命令面板執行 `Python: Select Interpreter` 並選擇 `.venv\Scripts\python.exe`。以下指令直接使用這個環境的 Python，無需先啟用環境。

## 2. 安裝套件

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt` 指定 Argon2id、AES-GCM 和 pytest 所用的套件版本。

## 3. 執行假資料示範

```powershell
.\.venv\Scripts\python.exe -m vault
```

程式會把兩筆假資料寫入暫存資料夾中的加密檔，解密後比對內容，接著清除暫存資料夾。成功時會顯示 `Demo passed: encrypted and recovered 2 fake entries.`。

## 4. 執行測試

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

測試涵蓋中文資料的加解密、每次寫入更換 salt 和 nonce、錯誤主密碼、檔案竄改、不支援的格式、空主密碼，以及寫入失敗時保留原檔。

## 5. 閱讀加密核心

- `vault/core.py` 提供 `encrypt_vault`、`decrypt_vault`、`save_vault` 和 `load_vault`。
- 每次加密產生 16 位元組隨機 salt。Argon2id 使用 64 MiB 記憶體、3 次迭代和平行度 4，從主密碼衍生 32 位元組金鑰。這組參數屬於檔案格式 v1。
- AES-256-GCM 使用新產生的 12 位元組 nonce 加密整份 JSON，並驗證檔頭與密文。檔案依序存放格式識別、版本、salt、nonce，以及附有驗證標籤的密文。
- 儲存時先將密文寫入同一資料夾的暫存檔，寫入成功後才替換目標檔案。同時寫入同一檔案時，最後一次成功替換的內容會留下。
- 解密後的資料會出現在 Python 程序的記憶體中。這個原型請只用於假資料。

套件文件：[Argon2id](https://argon2-cffi.readthedocs.io/en/25.1.0/api.html#argon2.low_level.hash_secret_raw) · [AES-GCM](https://cryptography.io/en/stable/hazmat/primitives/aead/#cryptography.hazmat.primitives.ciphers.aead.AESGCM)
