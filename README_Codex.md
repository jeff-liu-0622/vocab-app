# Vocab App Codex Notes

## 專案簡介

這是一個 FastAPI + SQLite + Jinja2 的個人單字 app。

目前功能包含 Cambridge dictionary lookup、Book / Chapter 分類、答題複習、複習紀錄與統計。複習資料主要由 `review_sessions` 和 `review_logs` 記錄，並提供 `/review-stats` 統計頁。測驗模式包含單章節測驗、混合章節測驗與 random quiz。

## 主要功能

- 新增 Book / Chapter
- 編輯 Book / Chapter
- 快速新增單字
- 批次新增單字
- 新增前預覽
- Cambridge 多義項抓取
- 編輯 / 刪除單字
- 單字庫 `/library`
- 單章節測驗
- 隨機測驗
- 複習紀錄 `/review-sessions`
- 複習統計 `/review-stats`
- 資料庫備份 `/backup-db`
- 單字 CSV 匯出 `/export-words.csv`

## 主要資料表

- `books`
- `chapters`
- `words`
- `word_chapters`
- `review_sessions`
- `review_logs`

## familiarity 熟悉度規則

- 範圍是 `0.0` 到 `5.0`
- 答對：`+0.5`
- 答錯：`-0.7`
- 單章節測驗未抽中的同章節單字目前下降 `-0.3`
- 混合章節測驗中，被選章節但未抽中的單字目前下降 `-0.1`
- 隨機測驗目前不做未抽中衰退
- 出題時約 70% 從 `familiarity <= 2` 抽，約 30% 從 `familiarity > 2` 抽

## Codex 開發注意事項

- 做最小必要修改
- 不要重寫整個專案
- 不要隨便改資料庫 schema
- 改 schema 時要提醒 SQLite 可能需要 migration 或重建資料庫
- 保留現有功能，不要破壞快速新增、批次新增、預覽頁、編輯/刪除、測驗、紀錄、統計與 `/library`
- 改完要說明修改檔案和測試方式
- 備份檔會放在 `backups/`，不要把備份檔加入 git。建議在 `.gitignore` 加上：

```text
backups/
```
