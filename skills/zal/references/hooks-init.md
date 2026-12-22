# Hooks 兩層護欄初始化（Hooks Init）

僅於以下時機載入：
- 使用者明確點名設定或升級 Hooks 護欄（獨立快速通道，做完紅藍演練即停）。
- 空專案初始化：於架構定型與 `zal-hygiene` 之後自動銜接。
- 既有專案架構／梳理：經互動卡片確認使用者同意補齊當前宿主護欄後執行。

---

## 1. 先盤點真實專案結構再確認

嚴禁編造目錄或命令。掃描專案目錄、建置檔（`package.json`、`pyproject.toml`、`go.mod`、`Cargo.toml`、`Makefile`）與既有 Hook 設定，整理 4 項事實：

1. **外觀目錄（Cosmetic）**：純樣式、展示型 UI、靜態文案、文件等低風險且可秒撤回的路徑。
2. **地基目錄（Foundation）**：後端路由、資料庫 Schema／遷移、驗證與權限（Auth）、核心業務邏輯、建置與部署設定。
3. **真實快速命令**：專案內確定可跑的快檢（Lint / Typecheck）與地基快速測試命令；沒有就填 `無`，不編造。
4. **當前宿主與 Python 執行器**：只為當前實際使用的宿主寫入設定（不幫沒用到的宿主建檔），以專案本機可用的 `python` 或 `python3` 執行，不依賴 `jq` 或 Unix-only `bash`。

使用宿主互動選項卡片讓使用者確認以上分組與命令（第一項標 `(Recommended)`），確認後再寫檔。

---

## 2. 複用內建跨平台兩層腳本

本技能已內建跨 Windows / macOS / Linux 的現成 Python 護欄腳本與範例範本（`references/guardrails.example.json`、`references/hooks.antigravity.example.json`、`references/hooks.codex.example.json`），**直接複製到專案宿主目錄（如 `.agents/hooks/`、`.codex/hooks/`、`.cursor/hooks/`、`.claude/hooks/`）並填寫真實的 `guardrails.json` 外觀／地基規則**，無需臨場手寫容易出錯的 Shell 腳本：

1. **改後外觀／地基分流快檢（`scripts/hook_post_edit.py`）**：
   - 從 `stdin` JSON 讀取本次修改路徑（相容 Antigravity `toolCall.args.Path`、Codex `apply_patch` 多檔補丁、Cursor／Claude `tool_input.file_path`）；若修改路徑落在專案根目錄之外（例如 IDE Artifact），直接回 `{}` 放行。
   - 僅觸碰外觀目錄 → 直接回 `{}` 放行。
   - 觸碰地基目錄且有設定快檢命令 → 執行輕量快檢（預設超時 15 秒，超時放行不阻塞流程），失敗時依宿主協議回傳錯誤原文給 Agent 立即修正。
2. **完工防作弊與地基門禁（`scripts/hook_stop_gate.py`）**：
   - **本輪新增防作弊掃描**：同時掃描 `git diff`（含 staged）新增行與新建立的未追蹤原始碼檔，抓出跳過測試或無條件繞過型別／Lint 的寫法（`.skip(`、`xit(`、`it.only(`、`@pytest.mark.skip`、`@ts-ignore`、`@ts-nocheck`、不帶規則碼的裸 `# type: ignore`／`# noqa`／`eslint-disable`），保留帶具體規則碼的合理標註（如 `# noqa: E402`），且自動排除 hooks 與技能目錄防止誤報自身。
   - **地基真驗收**：僅當本輪 diff 觸碰地基目錄且有設定快速測試命令時才執行；純外觀改動直接放行。
   - **防無窮迴圈熔斷**：偵測到 Antigravity `continuationActive` / `executionNum > 0` / `terminationReason in (USER_CANCELED, ERROR)`、Cursor `loop_count > 0`、Claude Code / Codex `stop_hook_active` 為真，或腳本異常／無法識別事件時，一律回 `{}` 退出碼 `0` 放行。

> [!IMPORTANT]
> 本步**只設定 AI 宿主 Hooks**，不修改 `git pre-commit`（交由 `zal-hygiene` 視需要處理）、不改 `core.hooksPath`、不執行 `git init`，不碰父目錄的 `.git`。既有 Hook 條目必須「合併追加」，嚴禁覆寫刪除。

---

## 3. 各宿主返回協議（嚴禁混用）

- **Antigravity（工作區 `.agents/hooks.json`）**：
  - `PostToolUse`：`matcher` 設為 `write_file|edit_file`，處理指令放在 `hooks` 陣列中，`timeout: 15`。地基快檢失敗仍以退出碼 `0` 輸出 `{"overwriteResult": "..."}`。
  - `Stop`（與 `SessionStart` / `PreInvocation`）：**指令直接放在事件陣列中，不額外套一層 `hooks`**。追問時退出碼 `0`，stdout 輸出 `{"decision": "continue", "reason": "..."}`（切勿使用 `followup_message`、`block` 或 `deny`，會導致直接中止）。
  - Windows 上命令必須為單條雙引號格式：`python "<腳本絕對或專案路徑>" --hook antigravity`，禁用 `python3 || python` 與單引號。
- **OpenAI Codex（`.codex/hooks.json`，完整範本見 `references/hooks.codex.example.json`）**：
  - 所有事件皆放在頂層 `"hooks"` 物件下，處理器放在事件項目的 `hooks` 陣列中（`"type": "command"`）。
  - `PostToolUse`：`matcher` 涵蓋 `apply_patch|write_file|edit_file`，呼叫 `hook_post_edit.py --hook codex`（自動解析 `apply_patch` 內所有異動檔案）。
  - `Stop` / `SubagentStop`：呼叫 `check_comments.py --hook codex` 與 `hook_stop_gate.py --hook codex`；追問時退出碼 `0` 並輸出 `{"decision": "block", "reason": "..."}`（禁用 `continue: false`），遇 `stop_hook_active: true` 立刻回 `{}` 放行。
  - **信任機制**：專案級 `.codex/hooks.json` 寫入後，須提醒使用者在 Codex CLI 內透過 `/hooks` 審核並信任專案 Hooks 才會生效。
- **Cursor（`.cursor/hooks.json`）**：`stop` / `subagentStop` 追問時退出碼 `0`，stdout 輸出 `{"followup_message": "..."}`。
- **Claude Code（`.claude/settings.json`）**：`Stop` / `SubagentStop` 追問時退出碼 `0`，stdout 輸出 `{"decision": "block", "reason": "..."}`（禁止輸出 `continue: false`）。
- **其他宿主（Copilot / Gemini CLI / Windsurf）**：對齊 `../../zal-hygiene/SKILL.md` 中的宿主協議對照表。

---

## 4. 強制紅藍演練（未驗證不算完成）

設定寫入後，必須於當前對話實跑以下演練，並在回覆中貼出命令、退出碼與輸出原文：

1. **綠燈基線實測**：不放違規樣本直接呼叫 `Stop` 腳本，確認回傳 `{}` 且退出碼 `0`（驗證不會誤報自身）。若已啟用 `zal-hygiene`，同步驗證新腳本通過註解檢查。
2. **紅燈攔截 + 熔斷實測**：
   - 用暫存測試或模擬 diff 觸發新增 `.skip(` / `@ts-ignore`，確認 `Stop` 輸出符合當前宿主的追問 JSON。
   - 傳入熔斷旗標（Antigravity `{"continuationActive": true}` / Cursor `{"loop_count": 1}` / Claude `{"stop_hook_active": true}`），確認立刻回傳 `{}` 放行。
   - Antigravity 另測一次 `PostToolUse`：外觀路徑回 `{}`；地基快檢失敗回 `overwriteResult`。

演練結束後務必清除全部臨時測試樣本，確認工作區無殘留。若無法修通，撤回本次新增的 Hook 設定與腳本並停下回報。
