# Feature Map 範本

## `features/README.md` 結構

```markdown
# <App Name> Feature Map

| Feature | File | Primary Entry | Preconditions |
| :--- | :--- | :--- | :--- |
| 建立紀錄 | [create-item.md](create-item.md) | `/items/new` 或 `app create` | 已登入 / 空白資料庫 |
| 搜尋與篩選 | [search.md](search.md) | `/items?q=...` 或 `app search` | 至少 2 筆種子資料 |
```

## 單一功能檔 `features/<feature>.md` 結構

```markdown
# <功能名稱（使用者視角）>

## Sub-features
- 核心子流程 1（例如：表單驗證失敗提示）
- 核心子流程 2（例如：送出成功後重整仍保留）

## How to get to it (user POV)
1. 開啟 `<入口 URL 或 CLI 命令>`。
2. 點擊／執行 `<明確動作>`。

## Driving it with <harness>
- 啟動前提：先跑 `Doctor` 確認服務就緒。
- 驅動步驟（真實選擇器／命令）：
  1. `<精確命令或 selector>`
  2. `<提交與回查動作>`
- 通過判準（Observable End State）：
  - HTTP 狀態碼為 `201`（或 CLI 退出碼 `0`）。
  - 重新載入／查詢後仍能讀回剛寫入的關鍵欄位。
  - 證據已存至 `<evidence-dir>/<feature>-proof.*`。

## Gotchas
- 記錄已知前置條件、權限限制、或容易卡住的狀態清理細節。
```
