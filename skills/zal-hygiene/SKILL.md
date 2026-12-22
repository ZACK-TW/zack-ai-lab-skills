---
name: zal-hygiene
description: 僅在使用者明確點名 /zal-hygiene 時執行。支援 pragmatic（預設，攔截 AI 冗餘/臨時補丁註解、保留公開文件註解與 WHY 設計理由）與 strict（零註解）雙模式；用官方語法器安全處理、接入單一官方 Lint、設定高風險 API 與目錄邊界，並只為當前實際使用的 Agent 掛載 Stop Hook 與 Git pre-commit。
disable-model-invocation: true
---

# /zal-hygiene — 程式碼整潔與註解護欄初始化

僅在使用者明確點名 `/zal-hygiene`（或空專案初始化由 `/zal` 銜接）時執行。做完即停，不順手修改業務邏輯。

日常開發中，**禁止為了通過檢查而放寬既有 Lint 規則**；只有再次點名 `/zal-hygiene` 追加規則時才調整規則檔。

## 兩種核心操作

1. **初始化**：依使用者選定模式（`pragmatic` 或 `strict`）建立註解檢查；空專案或新建後端同時接入單一官方 Lint、高風險 API 限制與目錄邊界。
2. **將經驗寫成 Lint 規則**：使用者一句話指出反覆踩坑的寫法 → 直接寫入既有官方 Lint 規則、用最小違規樣本驗證錯誤訊息後刪樣本、重跑原建置。

> 完成的唯二判準：動過的檔案可被原語言官方語法器重新解析，且原建置仍然通過；否則撤回本步。

---

## 動手前檢查

- 工作區有未提交變更時先切新分支。
- 先跑通專案既有的建置命令；原建置本就失敗時立刻停下回報。
- 既有 Lint 與目錄結構只追加、不升大版本、不新增第二份重複設定、不動依賴目錄與壓縮產物。

---

## 註解治理雙模式

動手前若使用者未指定模式，用互動選項卡片確認：

- **`pragmatic`（推薦預設，適合團隊與既有專案）**：
  - **攔截**：AI 冗餘註解、解釋臨時補丁／workaround、提醒「下一個 Agent」、多餘的步驟流水帳與無意義 `TODO/FIXME/HACK` 佔位。
  - **保留**：公開 API 的 Python docstring（模組／類別／函式）、JSDoc `/** ... */`、`WHY:` 標記的架構取捨理由，以及所有編譯指令。
- **`strict`（零註解模式，適合新專案極致精簡）**：
  - 除編譯指令（shebang、Python encoding、Go `//go:`/`//+build`/`//export`/`//line`/cgo、TS `/// <reference`）外，禁止一切註解與孤立說明字串。

### 安全刪註解規則（僅於使用者明確要求清理既有註解時執行）

- 既有專案預設**只列既有命中清單，不擅自動手改既有檔案**；僅當使用者明確要求清空歷史技術債時，才按模組分批清理、每批驗建置。
- **必須用官方詞法／語法器按位元組區間刪除**（Go `go/parser`、Python `tokenize`+`ast`、JS/TS 使用專案既有 TypeScript/Babel 解析器），**嚴禁用正規表達式或整檔重排刪除**，避免誤傷 `https://` 或 `#fff` 字串。

---

## 高風險 API 與目錄邊界（僅限空專案或新建後端）

1. **官方 Lint（只選 1 套）**：JS/TS 用 ESLint（或既有 Biome）、Python 用 Ruff、Go 用 `golangci-lint`。既有專案若無 Lint，不強塞新框架。
2. **高風險 API（僅例外底層封裝目錄外禁止）**：
   - `eval`、`exec`、`new Function`
   - 吞掉錯誤：`except: pass`、空 `catch`、顯式丟棄 `err`
   - 以 `sleep` 硬等碰運氣：`sleep`、`time.Sleep`
3. **目錄邊界**：只對「原本就互不引用」的一對職責明確目錄加上雙向禁止 import 規則；已有互相引用的目錄不加規則，也不搬業務程式碼湊合。

---

## 跨宿主 Hook 設定（`scripts/check_comments.py`）

只為當前實際使用的宿主掛載，**不為未使用的工具建檔**。腳本自動排除 `.gitignore` 檔案、技能目錄（`.agents/skills/`、`.codex/skills/`、`.cursor/skills/`、`.claude/skills/`）與 hooks 目錄，且透過 `.git/zal-hygiene-comments-state.json` 記錄 Session 基線，只追問**本輪新增**的違規，同一條不反覆打擾。

- **Antigravity（`.agents/hooks.json`）**：
  - `SessionStart`、`PreInvocation`、`Stop` 皆為扁平陣列（不額外套 `hooks`）。
  - Windows 命令使用單條雙引號：`python "<scripts/check_comments.py 絕對路徑>" --hook antigravity --mode pragmatic`（或 `--mode strict`）。
  - `Stop` 追問回傳退出碼 `0` + `{"decision":"continue","reason":"..."}`；遇 `continuationActive`、`executionNum > 0`、`terminationReason` 為 `USER_CANCELED`/`ERROR` 時回 `{}` 放行。
- **Cursor（`.cursor/hooks.json`）**：掛 `sessionStart`、`beforeSubmitPrompt`、`stop`、`subagentStop`；追問回 `{"followup_message":"..."}`。
- **Claude Code（`.claude/settings.json`）**：掛 `SessionStart`、`UserPromptSubmit`、`Stop`、`SubagentStop`；追問回 `{"decision":"block","reason":"..."}`（禁用 `continue: false`）。
- **OpenAI Codex（`.codex/hooks.json`）**：置於頂層 `hooks.Stop` 與 `hooks.SubagentStop`（`--hook codex`）；追問回 `{"decision":"block","reason":"..."}`（遇 `stop_hook_active: true` 放行，首次無基線僅記錄不追問）；設定後須由使用者於 `/hooks` 信任才會執行。
- **Copilot（`.github/hooks/zal-hygiene-comments.json`）**：追問回 `{"decision":"block","reason":"..."}`。
- **Gemini CLI（`.gemini/settings.json` `AfterAgent`）**：追問回 `{"decision":"deny","reason":"..."}`。
- **Windsurf（`.windsurf/hooks.json` `pre_write_code`）**：違規時退出碼 `2` 並寫入 stderr。
- **Git `pre-commit`**（若使用者確認要掛）：於既有 pre-commit 追加 `python "<check_comments.py>" --pre-commit --mode <mode>`，僅掃描 `git diff --cached` 新增行，不攔截未追蹤草稿。
