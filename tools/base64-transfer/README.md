# 用純文字傳輸 Ubuntu 審查套件

套件只含完整的 `plugins/frontend/`、`plugins/backend/`、[Ubuntu 部署與驗收指南](../../workflows/review/docs/UBUNTU_REVIEW.zh-TW.md)、`VERSION.json` 與逐檔校驗表 `SHA256SUMS`。兩套 Plugin 都包含角色、Skill、指令、授權文件和 Review 腳本。完整原始碼才有建置、單元測試與 `scripts/review_eval.py` 盲測工具。

## 在 Windows 建置

在專案根目錄用安裝了 `requirements-dev.txt` 的 Python 3.10+ 環境執行。先從來源重建兩個 Plugin，避免把先前的產物或本機修改帶入套件。

```powershell
python scripts/build.py --plugin all
python scripts/validate.py --plugin all
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\base64-transfer\build-transfer.ps1
```

PowerShell 先找專案的 `.venv\Scripts\python.exe`，再找 `python`。也能在 `-File` 的檔名後指定 `-Python C:\path\to\python.exe`。各平台可直接執行 `python tools/base64-transfer/transfer.py build`。打包僅用標準函式庫，文字檔統一為 LF，排除快取、開發目錄與隱藏檔。

`build` 會寫入並重新讀取下列兩個文字檔。只想檢查現有版本時執行 `python tools/base64-transfer/transfer.py verify`，程式會解碼、檢查封包 SHA-256，逐一比對解壓後的檔名、權限和內容，拒絕多餘、缺漏、重複或過時的檔案。

- `tools/base64-transfer/transfer.txt`
- `tools/base64-transfer/agent-skills.tar.xz.sha256.txt`

## 在 Ubuntu 還原

把兩個文字檔放到同一個目錄，再從該目錄執行下列 Bash 命令。需要 `coreutils`、`tar` 與 `xz-utils`。請先透過可信來源核對校驗值，SHA-256 本身無法證明發行者身分或版本新舊。

```bash
set -euo pipefail
umask 077
mkdir -p "$HOME/.local/share"
dest=$(mktemp -d "$HOME/.local/share/review.XXXXXXXX")
tr -d '\r' < transfer.txt | base64 --decode > "$dest/agent-skills.tar.xz"
tr -d '\r' < agent-skills.tar.xz.sha256.txt | (cd "$dest" && sha256sum --check --strict -)
tar -xJf "$dest/agent-skills.tar.xz" -C "$dest" --no-same-owner
bundle="$dest/agent-skills"
(cd "$bundle" && sha256sum --check --strict --quiet SHA256SUMS && cat VERSION.json)
printf 'bundle=%q\n' "$bundle"
cat "$bundle/UBUNTU_REVIEW.zh-TW.md"
```

校驗失敗請停止使用該套件，重新取得同一版本的兩個文字檔。升級一律還原到新目錄，完成驗收後再更新執行環境的 `REVIEW_PLUGIN_DIR`。
