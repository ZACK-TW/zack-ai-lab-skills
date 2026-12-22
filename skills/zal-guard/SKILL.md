---
name: zal-guard
description: 完整安全模式：同時啟用高風險指令攔截（Bash + Windows PowerShell）與目錄範圍編輯冷凍邊界（freeze/unfreeze）。原生跨平台 Python 實作，支援 Windows / macOS / Linux 與 Antigravity / Codex / Cursor / Claude Code。
disable-model-invocation: true
---

# /zal-guard — 完整安全模式（跨平台高風險攔截＋目錄冷凍）

內建跨平台 Python 腳本 `scripts/guard_check.py`，同時提供兩道即時防護：
1. **高風險指令守衛（Destructive Command Guard）**：攔截或警告不可逆危險指令，同時涵蓋 **Unix/Bash**（`rm -rf /|~`、`git push --force main`、`git reset --hard`、`DROP TABLE`/`TRUNCATE`、`mkfs`/`dd of=/dev/`）與 **Windows PowerShell**（`Remove-Item -Recurse -Force` 指向根目錄／家目錄／系統路徑、`Format-Volume`、`Clear-Disk`、`rd /s /q`）。
2. **目錄編輯冷凍邊界（Edit Freeze Boundary）**：鎖定只允許修改指定目錄內的檔案，任何試圖編輯邊界外檔案的寫入工具呼叫將直接被攔截。狀態以絕對路徑保存於 `.git/zal-guard-freeze.json`。

---

## 啟用流程

1. 使用互動提問請使用者輸入「允許編輯的目錄路徑」（例如 `src/billing` 或 `.` 表示僅限當前專案內）。
2. 執行腳本設定冷凍邊界（會正規化解析實體絕對路徑，防止符號連結逃逸）：

```bash
python "<本技能目錄>/scripts/guard_check.py" freeze "<使用者指定的目錄路徑>"
```

若設定腳本回傳非零退出碼，**絕不宣稱保護已啟動**，直接回報錯誤原因。

3. 若尚未在當前宿主的 Hook 設定檔中掛載 `PreToolUse`，依宿主格式合併追加（不覆蓋既有 Hook；完整範本見 `../zal/references/hooks.antigravity.example.json` 與 `../zal/references/hooks.codex.example.json`）：
   - **Antigravity（`.agents/hooks.json`）**：在 `PreToolUse` 下針對 `run_command` 掛 `--mode command --hook antigravity`，針對 `write_file|edit_file` 掛 `--mode edit --hook antigravity`。
   - **OpenAI Codex（`.codex/hooks.json`）**：在頂層 `hooks.PreToolUse` 下針對 `Bash|shell` 掛 `--mode command --hook codex`，針對 `apply_patch|write_file|edit_file` 掛 `--mode edit --hook codex`（會逐檔驗證 `apply_patch` 內的所有異動路徑；設定後提醒使用者於 Codex `/hooks` 信任）。
   - **Claude Code（`.claude/settings.json`）**：在 `PreToolUse` 下對 `Bash|PowerShell` 掛 `--mode command --hook claude`，對 `Edit|Write|NotebookEdit` 掛 `--mode edit --hook claude`。
   - **Cursor（`.cursor/hooks.json`）**：比照同樣指令旗標掛載。

4. 告知使用者已啟用兩項保護，以及如何解除或查詢狀態：
   - 查詢狀態：`python "<本技能目錄>/scripts/guard_check.py" status`
   - 解除目錄邊界：`python "<本技能目錄>/scripts/guard_check.py" unfreeze`

---

## 攔截分級

- **硬拒絕（Hard Deny）**：刪除 `/`、`~`、Windows 磁碟根目錄或系統目錄；向 `main`/`master` force-push；抹除磁碟；跨出已鎖定冷凍目錄的寫入。
- **警告／確認（Warn / Ask）**：一般 `rm -rf`、`Remove-Item -Recurse -Force`、`git reset --hard`、`git clean -fd`、`DROP TABLE`、`TRUNCATE TABLE`、`DELETE FROM` 無 `WHERE`、`kubectl delete` 等。
- **安全豁免**：刪除本專案內的常見建置暫存目錄（如 `node_modules`、`dist`、`build`、`.next`、`__pycache__`、`.pytest_cache`、`coverage`）不會誤觸硬拒絕。
