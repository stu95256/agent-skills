# Ubuntu 文字傳輸封包

封包包含 frontend、backend Plugin、Ubuntu 操作指南、版本資訊和檔案校驗值。

## 建置

需要 Python 3.10+ 和 7-Zip（`7z` 在 PATH 中，或安裝於 Windows 預設位置）。先建置 Plugin，再產生文字檔：

```powershell
python scripts/build.py --plugin all
python scripts/validate.py --plugin all
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\base64-transfer\build-transfer.ps1
```

也可執行 `python tools/base64-transfer/transfer.py build`；以 `verify` 檢查既有封包。

## Ubuntu 還原

將 `transfer.txt` 和 `agent-skills.7z.sha256.txt` 放在要解壓的目錄。需要 `coreutils` 和 `7z`（Ubuntu 可安裝 `p7zip-full`）。

```bash
tr -d '\r' < transfer.txt | base64 --decode > agent-skills.7z
tr -d '\r' < agent-skills.7z.sha256.txt | sha256sum --check --strict - && 7z x agent-skills.7z
```

內容直接解壓到目前目錄，同名檔案由 7z 詢問如何處理。之後可執行 `sha256sum --check --strict SHA256SUMS`，並閱讀 `UBUNTU_REVIEW.zh-TW.md`。
