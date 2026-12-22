---
name: zal
description: Zack AI Lab 總入口，僅在使用者輸入 /zal（或 Codex 的 $zal）時執行。微小改動（改文案、調樣式、小修缺陷、改名）直接修改不追問；Plan 模式或功能/重構規劃只讀 plan.md，取得確認前不改檔；既有專案需求核對只執行 spec-audit.md；設定或升級 Hooks 護欄只執行 hooks-init.md；補生黑箱驗收提示詞只執行 qa-prompt.md。其餘情境先執行專案健檢，提出短清單獲確認後才按步漸進載入細則。
disable-model-invocation: true
---

# /zal — Zack AI Lab 總入口

僅在使用者明確輸入 `/zal`（或在 OpenAI Codex CLI 以 `$zal` 呼叫）時執行；平時不主動出現。

核心原則：**對 AI 友善優先於教條式優雅**（強型別、編譯器錯誤訊息明確、主流訓練語料、無隱式魔法），搭配**漸進式揭露**（細則保留在 `references/`，執行到哪一步才打開哪一份）。

---

## 一、快速通道（健檢前優先判斷）

命中以下任一條時，**不執行健檢，不啟動 6 步全流程**：

1. **微小改動**：`/zal` 後面明確為改文案、調樣式、修單點小 Bug、改名 → 不追問、不出步驟清單，直接改完並驗證後收尾（不讀其他 `references/`）。
2. **Plan 模式 / 功能或重構規劃**：處於 Plan 模式，或要求規劃新功能／重構 → 只讀 `references/plan.md`，取得確認前絕不改動程式碼。
3. **既有專案需求對帳**：要求梳理既有專案需求、核對文件與程式碼衝突、清理過時需求 → 只讀 `references/spec-audit.md`，不改業務程式碼。
4. **獨立設定或升級 Hooks 護欄**：例如 `/zal 設定 hooks`、`/zal 升級 hooks 護欄` → 只讀 `references/hooks-init.md`，完成紅藍演練即停。
5. **單獨產生黑箱驗收提示詞**：要求為剛剛完成的工作產出沙盒測試提示詞 → 只讀 `references/qa-prompt.md`，根據當前對話直接輸出，不改檔。

> 以上第 1–3 條若在本輪實際改過程式碼或交出了改造計畫（且使用者未要求跳過），收尾前可額外讀取 `references/qa-prompt.md` 於回覆最末附一段通用黑箱驗收提示詞；純核對文件未交計畫時不附。

---

## 二、專案健檢（未命中快速通道時）

於目標專案根目錄執行本技能目錄下的探測腳本：

```bash
python "<本技能目錄>/scripts/discover.py"
```

（若環境只有 `python3`，改用 `python3`；執行完只讀回傳的 JSON，**此時不讀任何 `references/`**。）

解讀重點：
- `project`：`empty`（空專案）或 `existing`（既有專案）。
- `modules`：六項模組狀態為 `已有`、`已有（待核對）`、`缺失`。「安全設定」與「測試/驗證」標示為 `已有（待核對）` 時不可跳過，必須核對底線。
- `ai_rules`：專案內既有 AI 規則檔清單，架構步中會列出瘦身建議（須先經確認才刪除段落）。
- `hooks`、`antigravity_hook`、`codex_hook` 與 `guard_hook`：檢查既有宿主 Hook；在 Antigravity 下僅 `antigravity_hook == "ready"` 算設定妥當，在 Codex 下僅 `codex_hook == "ready"` 算設定妥當，`guard_hook` 標示高風險攔截是否已掛載。
- `skills`：列出本套件與宿主目錄中可用的 `zal-*` 延伸技能路徑（`zal-clarify`、`zal-architect`、`zal-deepen`、`zal-hygiene`、`zal-guard`、`zal-tdd`、`zal-redteam`、`zal-verify-init`、`zal-verify-sync`、`zal-craft`）。
- `is_web_frontend`：判斷是否為 Web 前端專案（原生 App、純後端、CLI 皆不載入 `ui-ux.md`）。

---

## 三、決定步驟並請求確認

6 步固定順序：
1. **需求**（`references/specs.md`）
2. **架構**（`references/architecture.md`）
3. **安全**（`references/security.md`，可用同套件 `/zal-guard` 補強）
4. **測試**（`references/testing.md`，可搭配同套件 `/zal-verify-init` / `/zal-tdd`）
5. **維運**（`references/ops.md`）
6. **索引**（`references/progressive.md`）

篩選規則：
- 使用者沒指定範圍：空專案跑滿 6 步；既有專案只跑 `缺失` 與 `已有（待核對）`，跳過 `已有`。
- 使用者已點名步驟或排除某步：以使用者指令為準。
- 單步暫時無法執行時，說明原因並跳過，不中斷整體流程。

**寫入檔案前必須先輸出「精簡步驟清單」**（優先使用宿主互動選項卡片，無卡片工具時用簡短文字確認），獲確認後才修改檔案。

---

## 四、按步漸進執行（一次只讀當前步驟文件）

嚴禁一次把 `references/` 全部塞進 Context。僅當本輪會修改 Web 畫面時，才額外打開 `references/ui-ux.md`。

1. **需求**：讀 `references/specs.md`（若專案需要深度領域詞彙建模，可銜接同套件 `../zal-clarify/SKILL.md`）。
2. **架構**：讀 `references/architecture.md`。
   - 既有 AI 規則檔：先列出擬刪除的冗餘段落與保留的隱性約束，獲確認後瘦身。
   - 空專案定型後：銜接同套件 `../zal-hygiene/SKILL.md` 與 `references/hooks-init.md`。
   - 既有專案架構／梳理：嚴禁未詢問就跑 `zal-hygiene`、`git init` 或寫入 Hook；缺護欄，或當前宿主（Antigravity 的 `antigravity_hook` / Codex 的 `codex_hook`）狀態非 `ready` 時，先以互動卡片詢問是否補齊，確認後再執行。
3. **安全**：讀 `references/security.md`；若使用者要開啟高風險指令攔截＋目錄冷凍邊界，銜接同套件 `../zal-guard/SKILL.md`。
4. **測試**：讀 `references/testing.md`。預設不自動啟動多代理對抗審查；僅在使用者明確要求壓力審查時銜接 `../zal-redteam/SKILL.md`，單次超時或受阻立刻收尾，不阻塞流程。需要補齊實機驅動腳本時可銜接 `../zal-verify-init/SKILL.md`。
5. **維運**：讀 `references/ops.md`。
6. **索引**：讀 `references/progressive.md`。

> 工作區有未提交改動且本步須修改程式碼時，建議先切新分支再動手。

---

## 五、寫入邊界與完成標準

- `/zal` 只建立或維護：`docs/specs/`、`docs/out-of-scope/`、`docs/adr/`、`docs/deployment-guide.md`、`GLOSSARY.md`（需要時），以及根目錄既有的 `AGENTS.md` / `CLAUDE.md` 與當前宿主的 Hooks 設定。
- 嚴禁刪除專案原有的 `README.md` 或業務文件。
- 任一步失敗即撤回該步改動，保留已完成步驟並停下回報；跳過不算失敗。
- 做完清單即停，不順手改清單外的業務程式碼。
- 本輪若實際改過程式碼或交出改造藍圖（且使用者未說跳過驗收提示詞），停之前只讀 `references/qa-prompt.md` 附於回覆末尾。
