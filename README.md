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

**前端**：

```bash
cd frontend
npm install
```

**建立資料**（下方「建立開發資料」）。

## 從舊版更新（拉取 stag 後必做）

資料庫結構在 v3 已經定案。如果你的 `data/app.db` 是舊版建立的，啟動後端時會看到「資料庫版本為 …，與程式預期不符」並停止。這時要清除資料庫，重新建立資料。

**步驟（在專案根目錄）**：

```bash
git pull origin stag                       # 1. 拉取最新程式
.venv/bin/pip install -r requirements.txt  # 2. 更新後端套件
cd frontend && npm install && cd ..        # 3. 更新前端套件
# 4. 停止正在執行的 uvicorn 與 vite（Ctrl+C）
rm data/app.db                             # 5. 清除舊資料庫（Windows：del data\app.db）
```

然後依「建立開發資料」重新建立資料。

## 建立開發資料

以下步驟的順序很重要，請照做。

```bash
# 1. 建立系統管理員（密碼只顯示一次，請記下來）
.venv/bin/python -m backend.features.accounts.seed --name 系統管理員 --email admin@example.com

# 2. 寫入種子資料：部門組別、測試人員、七個職缺（可重複執行，結果一致）
.venv/bin/python -m backend.seed load
```

`load` 會建立一位招募專員與四位用人主管（研發部、營運部、業務部、行政部）、七個職缺，以及 80 筆測試履歷（包含待指派、已封存、轉寄與備註）。新建立的帳號會印出初始密碼，只顯示一次。

履歷筆數可以調整：`--resumes 200`；不要履歷用 `--resumes 0`。內容固定，每台電腦產生的資料相同。

**移除種子履歷**（測試帳號、職缺、組別都保留，可以照常登入；之後再執行 `load` 會重新產生履歷）：

```bash
.venv/bin/python -m backend.seed clear
```

**完整移除種子資料**（另外移除種子職缺與組別，並停用測試帳號；資料庫其他內容保留）：

```bash
.venv/bin/python -m backend.seed clear --all
```

完整移除後，測試帳號會無法登入。重新執行 `load` 會啟用帳號，密碼沿用原本那組；要改密碼，先 `load` 再 `reset-password`。

**忘記管理員密碼**：

```bash
.venv/bin/python -m backend.features.accounts.seed reset-password --email admin@example.com
```

**履歷測試資料已併入種子資料**，不需要另外執行其他指令。`dev_seed` 只保留給效能測試使用，不要在有種子資料的資料庫上執行。

## 日常開發

開兩個終端機：

```bash
# 終端機 1：後端（本機是 http，所以要關閉 Secure Cookie）
# 測試用快速登入預設開啟（登入頁的三個按鈕）；不需要的話設 TL_DEV_QUICK_LOGIN=0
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

正式環境不使用 Vite 開發伺服器。建議由 Nginx 或同類反向代理在同一網域下提供前端靜態檔與 `/api`，並負責 HTTPS。部署步驟、uvicorn 與 Nginx 設定、上線前檢查清單見 [docs/DEPLOY.md](docs/DEPLOY.md)。

## 協作規則

- `stag` 是目前的共用分支。功能分支命名為 `feature/<模組>-<簡述>`。
- 不要提交 `.env`、資料庫檔案、原始信件或任何真實個資。測試資料一律使用合成資料。
- 修改分頁、角色、命名或分工，先更新 `docs/ARCHITECTURE.md`，再改程式碼。

## 工具

- 版本控制：GitHub
- 開發環境：VS Code（建議安裝 `.vscode/extensions.json` 內的擴充套件）
