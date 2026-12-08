# 履歷信件篩選管理系統

系統自動收取招募信箱的應徵信、解析履歷；HR 在後台篩選後轉寄用人主管；週報由系統自動產出。

> 目前狀態：前端大框架與假資料登入已完成；後端已完成**履歷列表（P03）、履歷詳情（P04）、備註、批次變更狀態**的 API 與測試。登入驗證、收信解析、轉寄、週報尚未開始。

## 文件

| 文件 | 內容 |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 架構、頁面地圖、角色權限、命名規範、分工（**開發前必讀**） |
## 技術

| 層 | 技術 |
|---|---|
| 前端 | React 18、Vite 8、TypeScript 5（strict）、React Router 6、Ant Design 5、TanStack Query 5 |
| 後端 | FastAPI（Python 3），測試用 pytest |
| 資料庫 | SQLite（`data/app.db`，表結構見 `backend/schema.sql`） |

## 專案結構

```
hr-homework/
├── docs/          架構文件
├── config/        jobs.yaml（職缺與必要條件，待補）
├── backend/       FastAPI（features/ 依功能分資料夾，tests/ 為測試）
├── frontend/      React 前端（見下方）
└── data/          原始資料（emails 不上傳）
```

前端的資料夾用途與分頁對照，請見 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) 第 4 節與第 6 節。

## 啟動前端

需要先安裝 [Node.js LTS](https://nodejs.org)。

```powershell
cd frontend
npm install
npm run dev
```

開啟瀏覽器到 Vite 顯示的網址（通常是 `http://localhost:5173`）。

檢查指令：

```powershell
npm run typecheck   # TypeScript 型別檢查
npm run build       # 型別檢查 + 打包
```

開發時使用示範帳號登入即可切換角色，用來測試不同角色的選單與權限（登入頁下方列出帳號，密碼任填）：

| Email | 角色 |
|---|---|
| admin@demo | 系統管理員 |
| recruiter@demo | 招募專員 |
| manager@demo | 用人主管 |

## 啟動後端

以下指令都在**專案根目錄**執行。

### 1. 建立虛擬環境並安裝套件（第一次才需要）

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install pytest httpx   # 跑測試才需要
```

之後每次開新終端機，先執行 `.venv\Scripts\Activate.ps1` 啟用虛擬環境。

### 2. 建立資料庫與開發用假資料

```powershell
python -m backend.features.resumes.dev_seed               # 寫入示範帳號、職缺與履歷
python -m backend.features.resumes.dev_seed --count 1000  # 想看大量資料時用
```

- 資料庫檔案是 `data/app.db`，不進版控；第一次執行時會依 `backend/schema.sql` 自動建表。
- 資料庫裡已經有帳號時，假資料不會重複寫入。想重來就刪掉 `data/app.db` 再執行一次。
- 修改 `backend/schema.sql` 後，也要刪掉 `data/app.db` 重建，新的表結構才會生效。

### 3. 啟動 API

正式登入還沒做好，暫時用環境變數 `TALENTLENS_DEV_USER_ID` 指定「目前登入的是誰」（填 `users.id`）：

```powershell
$env:TALENTLENS_DEV_USER_ID = "1"
uvicorn backend.main:app --reload
```

| id | 帳號 | 角色 |
|---|---|---|
| 1 | admin@demo | 系統管理員 |
| 2 | recruiter@demo | 招募專員 |
| 3 | recruiter2@demo | 招募專員 |
| 4 | manager@demo | 用人主管（研發部） |
| 5 | manager2@demo | 用人主管（設計部） |

- 啟動後開 `http://localhost:8000/docs`，可以看到所有 API 並直接試打。
- 想換角色：停掉 uvicorn，改 `TALENTLENS_DEV_USER_ID` 再啟動。用 curl 或測試時也可以改帶請求標頭 `X-Dev-User-Id: <id>`。
- 注意：前端登入頁選的角色**不會**傳給後端，後端看的是上面的環境變數。

### 4. 執行測試

```powershell
python -m pytest backend/tests
```

測試會使用暫存資料庫，不會動到 `data/app.db`。

## 協作規則

- `main` 分支必須隨時可以執行。
- 每個功能開 `feature/<模組>-<簡述>` 分支，透過 Pull Request 合併。
- 不要提交 `.env`、資料庫檔案、原始信件或任何真實個資。
- 修改分頁、角色、命名或分工，先更新 `docs/ARCHITECTURE.md`，再改程式碼。

## 工具

- 版本控制：GitHub
- 開發環境：VS Code（建議安裝 `.vscode/extensions.json` 內的擴充套件）
