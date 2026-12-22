---
name: zal-verify-sync
description: 定期巡檢專案本地驗證技能（verify-*）與 Feature Map 是否與程式碼漂移：透過平行原始碼掃描＋單一實機驗收循環，修正文件與驅動腳本漂移，嚴禁趁機偷改產品程式碼。
disable-model-invocation: true
---

# /zal-verify-sync — 專案驗證技能與 Feature Map 巡檢同步

應用程式每次改版，驗證技能與 Feature Map 都可能過時。本技能負責以「**功能（Feature）為單位**」執行巡檢，確保每份功能說明都經過原始碼核對與實機驅動驗證。

## 唯三種誠實結局（結案時必須明說其一）

- **`clean`**：每個功能都完成原始碼核對與實機驅動，沒有漂移。不開分支、不發變更。
- **`changed`**：僅針對驗證技能自身目錄提交一組經實跑證明有效的修正。
- **`blocked`**：無法完成覆蓋或安全寫入；必須明確說明卡在哪一項前置條件或阻礙。

## 嚴格編輯邊界

**只允許修改目標驗證技能自己的目錄**（`SKILL.md`、`features/` 與其附屬 harness 腳本）。**絕不於本輪順手修改產品程式碼**：若 App 行為確實壞掉，記為 `product gap` 回報使用者，絕不為了讓驗證變綠而竄改文件粉飾缺陷。

---

## 巡檢 6 步驟

0. **定位目標**：在 `.agents/skills/verify-*/`、`.codex/skills/verify-*/`、`.cursor/skills/verify-*/`、`.claude/skills/verify-*/` 中尋找具 Launch/Drive 與 `features/` 的專案驗證技能。多個候選就問使用者選哪個；找不到就停下並建議先跑 `/zal-verify-init`。
1. **索引健檢**：比對 `features/README.md` 與目錄實際檔案，清查漏列、多餘、重複或失效連結。
2. **原始碼平行掃描（Source Wave）**：每個功能檔派一位唯讀子代理平行核對原始碼（或於小專案依序唯讀掃描），回報四件事：`真實功能運作方式 / 原始碼入口路徑 / 疑似漂移點（附引用）或無 / 一條精簡實機驗證腳本`。子代理不驅動 App、不改檔。
3. **彙整與補漏（Reconcile）**：整合重疊的實機狀態以減少重啟次數；掃描近期 Git 異動，找出已新增但漏寫進 Feature Map 的使用者功能（必須附具體原始碼路徑）。
4. **實機端對端驗證（Live Pass，即使原始碼看似無漂移也必跑）**：
   - 嚴格遵守三項不變條件（Invariants）：
     1. **先 Doctor 再驅動**：初次驅動前、每個新 Session、以及任何單次驅動失敗後，必先跑 `Doctor`；遇健康程序卡在異常 UI 狀態則重置或重啟。
     2. **證據防誤刪**：每次 Cleanup 後確認既有證據仍完好保存在指定位置。
     3. **零殘留回收**：每輪失敗與最終結束後皆徹底清理本輪啟動的程序與暫存狀態。
   - 若因欠缺真實前置條件（權限、外部憑證、特定 OS）無法觸達某功能，記為 `verified-unreachable` 並列出具體前提；若 Feature Map 漏寫該前提，視為 doc drift 並補上。
   - 任何剛修好的 harness 腳本都必須重跑實機驗證通過才算定案。
5. **問題分診（Triage）**：
   - 使用者視角描述過時 → **doc drift**（修正 `features/` 或 `SKILL.md`）。
   - App 正常但腳本驅動不到 → **harness gap**（修正輔助腳本並重測）。
   - App 行為真的損壞 → **product gap**（忠實回報使用者，不修改產品程式碼也不改壞測試）。
6. **總結交付**：重讀所有修改過的驗證技能檔案，回報結局（`clean` / `changed` / `blocked`）、覆蓋清單、不可達前置條件與任何發現的 product gap。
