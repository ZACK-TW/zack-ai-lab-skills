# zack-ai-lab-skills（`zal-*` 極速手打版）

**Zack AI Lab** 專屬的 Vibe Coding 專案初始化、架構梳理與自動化護欄技能套件。

本套件參考 [kuidream/kele-ai-skills](https://github.com/kuidream/kele-ai-skills) 與多個開源工程技能庫（`mattpocock/skills`、`cursor/plugins/pstack`、`garrytan/gstack`）的設計思路，進行**全本地自包含重構、跨平台腳本重寫與深度優化**，並全面統一為簡短、防撞名、一眼可懂的 **`zal-*`（Zack AI Lab）** 原生命名體系。

> [!NOTE]
> 本資料夾僅作為專案內的本地自訂技能庫，**不會自動安裝**至全域目錄或 `.agents/skills/`。需要啟用時，再手動複製或建立符號連結至目標宿主的技能目錄。

---

## 核心設計亮點

| 面向 | 常見開源套件的痛點 | `zack-ai-lab-skills`（`zal-*`）做法 |
| :--- | :--- | :--- |
| **極速防撞名命名** | 含外人難懂的私人梗（`dune-init`、`poteto-mode`）與超長名稱（40+ 字元），或短名容易與外部衝突 | 統一採用 **`zal-*`** 前綴（主入口 `/zal`，其餘 10 個全為短職責名），好打、零衝突、原生一致 |
| **零外部斷鏈** | 上游多個技能實際引用未安裝的子技能或遺失腳本 | **全部 11 個技能 100% 自包含（Self-Contained）**，內建詞彙表、決策樹、紅隊協議與跨平台腳本 |
| **雙模式註解治理** | 強制「零註解」容易誤刪 Python docstring 與正當 API 文件註解 | `zal-hygiene` 支援 **`--mode pragmatic`（預設，攔截 AI 冗餘／補丁註解，保留公開文件註解與 `WHY:` 理由）** 與 **`--mode strict`（零註解）** |
| **跨平台安全護欄** | 依賴 Unix Bash 腳本，Windows 不相容且單裝即斷鏈 | `zal-guard` 內建跨平台 Python 腳本 `guard_check.py`，同時攔截 **Bash 與 PowerShell 高風險指令**，並提供目錄編輯冷凍邊界 |
| **現成可複用 Hooks** | 每次設定 Hooks 都要由 AI 臨場手寫腳本 | 內建通過測試的 `hook_post_edit.py`（外觀／地基分流快檢）與 `hook_stop_gate.py`（完工防作弊＋熔斷），附標準 JSON 範本 |
| **規則檔安全瘦身** | 架構步直接刪減既有 `AGENTS.md` / `CLAUDE.md` / `.cursorrules` | 改為**先列預計刪除與保留清單、取得確認後再瘦身** |
| **通用黑箱驗收** | 綁定特定第三方雲端工具 | 泛化為通用黑箱沙盒驗收提示詞（`qa-prompt.md`），適用於任何瀏覽器子代理、獨立測試 Agent 或真人 QA |
| **跨宿主與 Windows** | 多處寫死 `.cursor/skills/` 與 Unix 指令 | 統一自動偵測宿主（Antigravity `.agents/`、Codex `.codex/`、Cursor `.cursor/`、Claude Code `.claude/`），全腳本 UTF-8 原生支援 Windows / macOS / Linux |

---

## 什麼情境該叫哪個技能？（速查表）

| 你現在想做的事 | 呼叫指令 |
| :--- | :--- |
| 新專案從零建立專案架構，或既有專案全面健檢補缺口 | `/zal` |
| 規劃新功能／重構藍圖（取得確認前不改程式碼） | Plan 模式 + `/zal <需求>` |
| 核對既有專案文件與程式碼差異、抓幽靈需求與野生功能 | `/zal 核對需求與程式碼衝突` |
| 只想加裝／升級「外觀 vs 地基」防作弊 Hooks | `/zal 設定 hooks` |
| 把模糊想法追問到底並順手產出 `GLOSSARY.md` 與 ADR | `/zal-clarify` |
| 寫碼前先畫出兩套不同型別／模組架構方案對比 | `/zal-architect` |
| 掃描重構熱點、輸出視覺化 HTML 深模組分析報告 | `/zal-deepen` |
| 建立雙模式註解治理、官方 Lint 與目錄邊界 | `/zal-hygiene` |
| 開啟防高風險指令（Bash/PowerShell）＋鎖定目錄編輯範圍 | `/zal-guard` |
| 針對單一 Bug 先寫失敗回歸測試再修復 | `/zal-tdd` |
| 找紅隊用實跑命令嘗試打壞這次改動（無憑不報） | `/zal-redteam` |
| 為專案建立或定期巡檢端對端實機驗證技能 | `/zal-verify-init` / `/zal-verify-sync` |
| 切換極精簡、精煉直白、高紀律的資深工匠協作模式 | `/zal-craft` |

---

## 完整技能總覽（共 11 個）

所有技能皆標記 `disable-model-invocation: true`，平時不自動觸發，僅在明確點名時執行。

1. **`/zal`**（[SKILL.md](skills/zal/SKILL.md)）：總入口路由。含 5 條獨立快速通道與 6 步漸進式健檢流程（需求 → 架構 → 安全 → 測試 → 維運 → 索引）。
2. **`/zal-clarify`**（[SKILL.md](skills/zal-clarify/SKILL.md)）：深度決策樹追問訪談，邊收斂設計邊即時沉澱 `GLOSSARY.md` 與 `docs/adr/`。
3. **`/zal-architect`**（[SKILL.md](skills/zal-architect/SKILL.md)）：寫碼前先畫出兩套具象型別／簽名／模組邊界方案，比較狀態歸屬與呼叫端負擔後定型。
4. **`/zal-deepen`**（[SKILL.md](skills/zal-deepen/SKILL.md)）：以深模組（Deep Modules）詞彙掃描近期熱點程式碼，輸出獨立互動式 HTML 架構重構報告。
5. **`/zal-hygiene`**（[SKILL.md](skills/zal-hygiene/SKILL.md)）：程式碼整潔與護欄初始化器。支援雙模式註解治理、單一官方 Lint 接入、高風險 API 限制、目錄邊界與跨宿主 Hook。
6. **`/zal-guard`**（[SKILL.md](skills/zal-guard/SKILL.md)）：完整安全模式。透過 `guard_check.py` 同時啟用高風險指令攔截（Bash + PowerShell）與目錄編輯冷凍邊界。
7. **`/zal-tdd`**（[SKILL.md](skills/zal-tdd/SKILL.md)）：務實回歸測試修復（紅燈 → 最小修復 → 綠燈），測試成本過高時退回最接近的可執行檢查。
8. **`/zal-redteam`**（[SKILL.md](skills/zal-redteam/SKILL.md)）：對抗式紅隊審查。只收錄「經實際執行命令重現並破壞原始意圖」的真實缺陷，無憑不報。
9. **`/zal-verify-init`**（[SKILL.md](skills/zal-verify-init/SKILL.md)）：為目標專案生成跨宿主的 `verify-<app>` 實機驗證技能與 Feature Map，並先自測跑通才交付。
10. **`/zal-verify-sync`**（[SKILL.md](skills/zal-verify-sync/SKILL.md)）：定期巡檢專案 `verify-<app>` 與 Feature Map，透過平行原始碼掃描＋實機驅動修正漂移。
11. **`/zal-craft`**（[SKILL.md](skills/zal-craft/SKILL.md)）：高密度、精煉直白的資深工匠協作模式，整合十二條核心工程原則、實跑舉證與子代理紀律。

---

## 目錄結構

```text
zack-ai-lab-skills/
├── LICENSE
├── NOTICE
├── README.md
├── skills/
│   ├── zal/
│   │   ├── SKILL.md
│   │   ├── references/          # 11 份按需載入細則 + 3 份 Hooks/Guardrails JSON 範本（含 Antigravity & Codex）
│   │   └── scripts/             # discover.py, hook_post_edit.py, hook_stop_gate.py
│   ├── zal-hygiene/
│   │   ├── SKILL.md
│   │   └── scripts/             # check_comments.py
│   ├── zal-guard/
│   │   ├── SKILL.md
│   │   └── scripts/             # guard_check.py
│   ├── zal-clarify/
│   ├── zal-architect/
│   ├── zal-deepen/
│   ├── zal-tdd/
│   ├── zal-redteam/
│   ├── zal-verify-init/
│   ├── zal-verify-sync/
│   └── zal-craft/
└── tests/                       # 全腳本與命名／連結完整性自動化測試
```

---

## 執行本地測試

```powershell
python -m unittest discover -s zack-ai-lab-skills/tests -p "test_*.py" -v
```

---

## 未來若要手動啟用（選擇性）

目前完全未安裝。若日後想在某個專案啟用全部或部分技能，手動複製對應資料夾即可：

- **Antigravity（專案級）**：複製到 `<目標專案>/.agents/skills/zal*/`
- **Antigravity（全域）**：複製到 `~/.gemini/config/skills/zal*/`
- **OpenAI Codex（專案級）**：複製到 `<目標專案>/.codex/skills/zal*/` 或 `<目標專案>/.agents/skills/zal*/`（在 Codex CLI 中可用 `$zal` 或 `/skills` 呼叫；專案 Hooks 寫入 `.codex/hooks.json` 後須先透過 `/hooks` 信任）
- **OpenAI Codex（全域）**：複製到 `~/.codex/skills/zal*/` 或 `~/.agents/skills/zal*/`
- **Cursor（專案級）**：複製到 `<目標專案>/.cursor/skills/zal*/`
- **Claude Code（專案級）**：複製到 `<目標專案>/.claude/skills/zal*/`

---

## 授權與致謝（License & Credits）

本專案採用 **[Apache License 2.0](LICENSE)** 授權（`Copyright 2026 ZACK-TW`）。

本套件的指令設計、工作流思路與概念靈感參考以下採用 **MIT License** 的開源專案，完整著作權與授權聲明請見 [NOTICE](NOTICE)：

- [kuidream/kele-ai-skills](https://github.com/kuidream/kele-ai-skills)（MIT，作者 `kuidream`／可樂 AI）
- [mattpocock/skills](https://github.com/mattpocock/skills)（MIT，`Copyright (c) 2026 Matt Pocock`）
- [cursor/plugins/pstack](https://github.com/cursor/plugins/tree/main/pstack)（MIT，`Copyright (c) 2026 Lauren Tan`）
- [garrytan/gstack](https://github.com/garrytan/gstack)（MIT，`Copyright (c) 2026 Garry Tan`）
