---
name: zal-verify-init
description: 為目標專案生成專屬的實機端對端驗證技能（verify-<app>）與 Feature Map，讓後續任何 Agent 都能像真實使用者一樣啟動、驅動並留存證據。跨宿主支援 Antigravity / Codex / Cursor / Claude Code。
disable-model-invocation: true
---

# /zal-verify-init — 專案實機驗證技能生成器

自動對應當前宿主技能目錄（Antigravity → `.agents/skills/verify-<app>/`、Codex → `.codex/skills/verify-<app>/` 或 `.agents/skills/verify-<app>/`、Cursor → `.cursor/skills/verify-<app>/`、Claude Code → `.claude/skills/verify-<app>/`），產出一份**給「從未看過此專案的下一個 Agent」冷啟動閱讀的實機驗證技能**，確保專案擁有一套可重複執行的端對端驗證腳本與功能地圖。

---

## 1. 先向專案原始碼提問（非必要不問人）

直接從原始碼、建置檔與 README 找出以下 5 項事實，只有真的觀察不到時才問使用者：

- **Surface（接觸面）**：使用者實際互動的是什麼？Web UI、CLI/TUI、桌面 App、HTTP API、行動 App 或 Library？有多個時選定主要表面並記錄其餘。
- **Run（啟動方式）**：優先沿用專案既有開發命令（`package.json`、`Makefile`、README）。釐清連接埠、環境變數、種子資料與登入方式。
- **Drive（驅動介面）**：優先複用既有框架（Playwright/Cypress、HTTP client、CLI 測試工具）；若無，依表面選擇通用驅動（Web/Electron → 瀏覽器工具或 Playwright/CDP；CLI → 子程序／PTY；API → 真實 HTTP 請求）。
- **Observe（證據採集）**：截圖、終端輸出、HTTP 回應內容（Body）、精確退出碼、寫入後的檔案或資料庫狀態。
- **Isolate（隔離能力）**：是否允許兩個執行個體同時運行（獨立 port、獨立資料目錄）？若無法隔離，必須明寫於產出技能中，寧可拒絕雙開也不要汙染使用者的作業階段。

> 若現有程式碼根本無法建置或啟動，先回報或修通基礎啟動問題，不要在壞地基上生成錯誤教學。

---

## 2. 生成專案驗證技能 `verify-<app>/SKILL.md`

建立於當前宿主的專案技能目錄（如 `.agents/skills/verify-<app>/SKILL.md`），附完整 YAML frontmatter（`name: verify-<app>` 與清楚說明 App 與觸發時機的 `description`），且**不留任何預留佔位字元**，必含 6 個章節：

1. **Launch**：從空白資料目錄啟動（含遷移與種子資料）的精確命令，以及「真正可用」的就緒訊號（不只是 Port 打開，還包含初始化完成）。CLI 工具則說明建置命令與每次獨立執行方式。
2. **Doctor**：單條唯讀健康檢查，確認程序活著、版本正確、連接埠歸屬正確、認證有效。任何異常先跑 Doctor。
3. **Drive**：使用專案內真實的選擇器／路由／子命令（優先穩定語意屬性如 ARIA label、`data-testid`、路由、CLI flag，避免脆弱座標與 Tab 順序）。
4. **Evidence**：定義證據儲存路徑與舉證標準——必須走真實使用者路徑，同時驗證畫面／輸出與底層副作用（寫檔、資料庫列、事件）；若使用 dry-run，須實證它真的沒誤觸外部副作用。
5. **Cleanup**：精準回收本次啟動的程序與暫存狀態（**嚴禁按程序名稱整批 kill**，只清自己啟動的 PID），且**絕不刪除已擷取的證據檔案**。
6. **Helpers**：任何附帶輔助腳本必須可直接跨平台執行，並在 `SKILL.md` 正文寫明完整呼叫方式。

---

## 3. 建立初始 Feature Map

依 `references/feature-map-template.md` 在 `verify-<app>/features/` 下建立：
- `README.md`（功能索引表）
- 挑出最重要的 **3–5 個使用者核心功能**，各自建立一份 `<feature>.md`，固定包含 4 個 H2：
  - `## Sub-features`
  - `## How to get to it (user POV)`
  - `## Driving it with <harness>`
  - `## Gotchas`

若種子資料缺前置條件導致路徑無法跑通，據實記錄在 `Gotchas` 並回報失敗，**絕不為了綠燈而簡化驗收路徑**。

---

## 4. 交付前必跑一次完整自證

**沒有實際跑通的驗證技能只是草稿，不算交付。**
生成後必須依剛寫好的指令端對端實跑一次：
`Launch → Doctor → 實測至少 1 個已對應功能 → 擷取證據 → Cleanup → 確認證據在清理後仍完好存在`

任何失敗修復後重跑，且每次失敗迭代後同樣執行 Cleanup 防止殘留背景程序與佔用連接埠。完成後提醒使用者：日後程式碼演進時，可用 `/zal-verify-sync` 定期校正漂移。
