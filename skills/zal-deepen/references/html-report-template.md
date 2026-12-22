# HTML 架構檢視報告範本規範

產出至暫存目錄的 `<tmpdir>/architecture-review-<timestamp>.html` 須為**單檔可獨立開啟**的視覺化報告，遵循以下設計規格：

## 技術與版面

- 使用現代深色或高對比淺色編輯排版（乾淨留白、字級層次清楚、卡片陰影克制）。
- 結構圖優先採用內嵌 SVG（離線也能完美顯示，不因 CDN 被擋而空白）；若需要複雜呼叫圖，可輔以 Mermaid CDN（並提供無網路時可讀的文字備援）。
- 頁面結構：
  1. **Header**：專案名稱、掃描範圍（Git 熱點或指定模組）、掃描日期、統計摘要（掃描模組數／候選數／Strong 數）。
  2. **Top Recommendation Banner**：最值得先動手的第 1 名候選與一句核心理由。
  3. **Candidate Cards（逐張展開）**：
     - 標題（使用 `GLOSSARY.md` 領域名詞）＋ 推薦強度 Badge（`Strong` 綠、`Worth exploring` 琥珀、`Speculative` 灰）
     - 雙欄或上下對照的 **Before（淺模組碎片） vs After（深模組收斂）** 視覺化結構圖（明確標出 Interface 厚度與內部隱藏複雜度）
     - Problem / Solution / Benefits（涵蓋 Locality、Leverage、Test Surface）
     - 涉及檔案列表（等寬字體標籤）
     - ADR 衝突警示框（若有）
  4. **Glossary & ADR Context Footer**：列出本次參考的領域名詞與現有 ADR 編號。

## 視覺原則

- **Before 圖**要一眼看出「多層轉發、厚重介面、跳轉箭頭交錯」。
- **After 圖**要一眼看出「窄介面（Thin Interface）＋ 厚實內部（Deep Module）＋ 單一清晰測試面」。
- 避免塞入大段程式碼；圖與短句就能讓決策者 30 秒內判斷要不要選這張卡。
