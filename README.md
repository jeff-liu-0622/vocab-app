# Vocab App

一個用 FastAPI 做的單字學習工具，可以依照書本、分類與章節整理單字，並透過 Cambridge Dictionary 自動補上詞性、英文解釋、中文意思、例句與音標。

## 功能

- 建立書本或分類
- 建立章節
- 手動新增單字
- 快速查字典並新增單字
- 批次新增單字
- 編輯與刪除單字
- 依照熟悉度與答錯次數安排複習
- 查看章節統計

## 啟動

```powershell
.\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

啟動後打開：

```text
http://127.0.0.1:8000
```

## 資料庫

目前使用 SQLite，資料存在專案根目錄的 `vocab.db`。
