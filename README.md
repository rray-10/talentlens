# 履歷信件篩選管理系統

系統自動收取招募信箱的應徵信、解析履歷；HR 在後台篩選後轉寄用人主管；週報由系統自動產出。

> 目前狀態：**登入、Session、登入鎖定、帳號管理（P06）已接上後端**。履歷列表、首頁、轉寄等功能尚未開始。

## 文件

| 文件 | 內容 |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 架構、頁面地圖、角色權限、登入安全、分工（**開發前必讀**） |
| [CLAUDE.md](CLAUDE.md) | 給 AI 開發助手讀的硬性規則與常用指令 |

## 技術

| 層 | 技術 |
|---|---|
| 前端 | React 18、Vite 8、TypeScript 5（strict）、React Router 6、Ant Design 5、TanStack Query 5 |
| 後端 | FastAPI（Python）、bcrypt、pytest |
| 資料庫 | SQLite（`backend/schema.sql` 為基準，變更以 `backend/migrations/` 的 SQL 檔執行） |

## 專案結構

```
talentlens/
├── docs/          架構文件
├── backend/
│   ├── app.py         應用程式工廠（註冊路由、錯誤格式、資料庫初始化）
│   ├── main.py        uvicorn 入口
│   ├── db.py          資料庫連線與 migration
│   ├── core/          平台層：Session、密碼、權限範圍、存取紀錄
│   ├── features/      各功能：auth（登入）、accounts（帳號與查詢清單）
│   ├── migrations/    資料表變更（只新增、不改舊檔）
│   └── tests/         後端測試
├── frontend/      React 前端
└── data/          資料庫與原始信件（不上傳）
```

## 第一次設定

需要先安裝 Python 3.11 以上與 [Node.js LTS](https://nodejs.org)。

**後端**（在專案根目錄執行）：

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

**建立第一個管理員**（密碼由系統產生，只會印出一次，請記下來）：

```bash
.venv/bin/python -m backend.features.accounts.seed --name 系統管理員 --email admin@example.com
```

加上 `--demo` 會另外建立招募專員與用人主管的示範帳號（`@demo.local`）。

**前端**：

```bash
cd frontend
npm install
```

### 資料庫版本錯誤

若啟動後端時出現「資料庫版本為 …，與程式預期不符」，代表 `data/app.db` 是舊版結構建立的。開發資料可以直接重建：

```bash
rm data/app.db
.venv/bin/python -m backend.features.accounts.seed --name 系統管理員 --email admin@example.com
```

## 日常開發

開兩個終端機：

```bash
# 終端機 1：後端（本機是 http，所以要關閉 Secure Cookie）
TL_COOKIE_SECURE=0 .venv/bin/uvicorn backend.main:app --port 8000 --reload

# 終端機 2：前端
cd frontend && npm run dev
```

開啟 `http://localhost:5173`，用管理員帳號登入。前端的 `/api` 請求會由 Vite 轉到 `127.0.0.1:8000`，見 `frontend/vite.config.ts`。

**測試與檢查：**

```bash
.venv/bin/python -m pytest              # 後端測試
cd frontend && npm run typecheck        # 前端型別檢查
cd frontend && npm run build            # 型別檢查 + 打包
```

## 正式環境

正式環境不使用 Vite 開發伺服器。建議由 Nginx 或同類反向代理在同一網域下提供前端靜態檔與 `/api`，並負責 HTTPS。部署前的檢查項目見 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) 第 19 節。

## 協作規則

- `stag` 是目前的共用分支。功能分支命名為 `feature/<模組>-<簡述>`。
- 不要提交 `.env`、資料庫檔案、原始信件或任何真實個資。測試資料一律使用合成資料。
- 修改分頁、角色、命名或分工，先更新 `docs/ARCHITECTURE.md`，再改程式碼。

## 工具

- 版本控制：GitHub
- 開發環境：VS Code（建議安裝 `.vscode/extensions.json` 內的擴充套件）
