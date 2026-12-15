# 履歷信件篩選管理系統

系統自動收取招募信箱的應徵信、解析履歷；HR 在後台篩選履歷；週報由系統自動產出。

> 目前狀態：**登入、Session、登入鎖定、帳號管理（P06）已接上後端**。履歷列表、首頁等功能尚未開始。

## 文件

| 文件 | 內容 |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 架構、頁面地圖、角色權限、登入安全、分工（**開發前必讀**） |
| [CLAUDE.md](CLAUDE.md) | 給 AI 開發助手讀的硬性規則與常用指令 |
| [docs/DEPLOY.md](docs/DEPLOY.md) | 部署：地端（Mac／Linux）、Render 示範版與發表版、執行模式 `TL_MODE`、上線檢查清單 |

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

## 設定 `.env`（每台電腦自己建立）

`.env` 放本機設定與金鑰。它已列入 `.gitignore`，**不會被提交，倉庫裡也沒有範本**，每台電腦都要在專案根目錄自己建立。不需要設定也能啟動：未設定 AI 時，自由格式的信會標記為待人工補填。

| 變數 | 說明 |
|---|---|
| `LLM_PROVIDER` | `ollama`（預設，地端）、`gemini`（僅供假資料測試）、`none`（關閉 AI）。其他值在匯入時會報錯 |
| `OLLAMA_MODEL` | 地端模型名稱，與 `ollama list` 相同。沒有設定時不使用 AI |
| `OLLAMA_URL` | 預設 `http://127.0.0.1:11434`，可省略 |
| `GEMINI_API_KEY` | 只有 `LLM_PROVIDER=gemini` 才需要。**只能用假資料測試，不要用於真實履歷** |
| `GEMINI_MODEL` | 可省略，預設為輕量模型 |

**注意**：上表的變數會從 `.env` 讀取。其他設定（`CLAMAV_ENABLED`、`CLAMD_HOST`、`CLAMD_PORT`、`CLAMD_SOCKET`、`TL_DEV_PARSE_LOG`、`TALENTLENS_MAIL_MODE`）**不會**讀取 `.env`，要在啟動後端的 shell 用 `export` 設定。

範例（只含非機密設定，金鑰請自行填入）：

```
LLM_PROVIDER=ollama
OLLAMA_MODEL=twil-8b-balanced:latest
OLLAMA_URL=http://127.0.0.1:11434
```

## 拉取 stag 之後要做的事

資料庫結構的變更以 migration 管理，**不需要刪除資料庫**。後端啟動時會自動套用尚未執行的 migration（`python -m backend.db` 也會做同樣的事）。

```bash
git pull origin stag                       # 1. 拉取最新程式
.venv/bin/pip install -r requirements.txt  # 2. 更新後端套件
cd frontend && npm install && cd ..        # 3. 更新前端套件（依賴有變時）
.venv/bin/python -m backend.db             # 4. 套用新的 migration，印出 OK 代表完成
```

只有啟動時出現「資料庫版本為 …，與程式預期不符」，才需要處理：

1. **先備份** `data/app.db`（裡面有個資，備份也要保密）。
2. 確認目前在哪個分支。版本比程式新，通常是切換過分支；切回對應分支即可。
3. 版本確定無誤、但仍無法啟動時，把完整錯誤訊息給開發者，不要直接刪除。要重建測試資料時，才依下方「建立開發資料」重新建立。

**給開發者的規則**：migration 檔名的編號必須唯一，只新增、不修改舊檔。編號重複時程式會略過後進的檔案，不會報錯。

## 地端 AI（Ollama）

自由格式的信（內推、自薦）與無法規則解析的內容，可以交給地端模型整理欄位。資料不會離開這台機器。

```bash
ollama list                                  # 確認模型已下載，例如 twil-8b-balanced:latest
export LLM_PROVIDER=ollama                   # 使用地端模型（預設值）
export OLLAMA_MODEL=twil-8b-balanced:latest  # 模型名稱（與 ollama list 相同）
export OLLAMA_URL=http://127.0.0.1:11434     # 預設值，可省略
```

這些也可以寫進專案根目錄的 `.env`（見上方「設定 `.env`」）。預設就是地端模型，不會使用雲端服務；`LLM_PROVIDER=none` 可以完全關閉 AI。

**規則**：migration 只能新增、不能修改已經套用過的檔案。要改掉舊的做法，請新增一個編號更大的 migration。

## 附件防毒（ClamAV，免費）

匯入的 PDF、DOCX 會先經過防毒掃描。ClamAV 是免費開源軟體，只在本機執行，不會把附件送到外部。沒有啟用時，附件仍會收下，但會標示「未經防毒掃描」；掃描服務連不上時，附件**不收**，請稍後重新匯入。

```bash
brew install clamav                        # 1. 安裝（Mac；其他系統見官方文件）
freshclam                                  # 2. 下載病毒碼（需要網路，第一次較久）
# 3. 設定 clamd 接受本機 TCP 連線：在 clamd.conf 加入 TCPSocket 3310、TCPAddr 127.0.0.1
clamd                                      # 4. 啟動掃描服務
export CLAMAV_ENABLED=1                    # 5. 讓後端使用掃描（預設 127.0.0.1:3310，可用 CLAMD_HOST、CLAMD_PORT 改）
```

**注意**：病毒碼要定期更新（`freshclam`），否則新的病毒不會被偵測。

## 開發用：解析紀錄（上線前移除）

設定 `TL_DEV_PARSE_LOG=1` 後，每封信的解析器、AI 模型、耗時與結果會寫入 `dev_parse_runs`，並可在 `/dev/parse-log`（只給系統管理員）查看。不存 Message-ID 原文與信件內容。

**移除步驟**（上線前依序做）：

1. 拿掉環境變數 `TL_DEV_PARSE_LOG`。
2. 刪除 `backend/features/importer/dev_parse_log.py`。
3. 刪除 `backend/app.py` 中 `TL_DEV_PARSE_LOG` 的區塊。
4. 刪除 `frontend/src/pages/dev/parse-log/`、`frontend/src/api/devParseLog.ts`。
5. 刪除 `frontend/src/app/routeConfig.ts` 與 `routes.tsx` 中標示 `DEV-PARSE-LOG` 的行。
6. 刪除 `backend/features/importer/store.py` 中標示 `DEV-PARSE-LOG` 的程式（搜尋該字串即可找到全部位置）。
7. 新增 `backend/migrations/0010_drop_dev_parse_runs.sql`，內容為 `DROP TABLE dev_parse_runs;`（編號請接在目前最大的編號之後）。**不要**修改或刪除 `0008_dev_parse_runs.sql`。

搜尋 `DEV-PARSE-LOG` 應該找不到任何結果，才算移除完成。

## 建立開發資料

以下步驟的順序很重要，請照做。

```bash
# 寫入種子資料：示範帳號、五個職缺、履歷與歷史紀錄（可重複執行，結果一致）
.venv/bin/python -m backend.seed load
```

示範帳號（`@demo.local`）的密碼固定為 `demo-admin2026`，每次 `load` 都會還原；不會印出隨機密碼。要建立隨機密碼的管理員，用下面的 CLI（密碼只顯示一次）：

```bash
.venv/bin/python -m backend.features.accounts.seed --name 系統管理員 --email admin@example.com
```

`load` 會建立示範帳號（管理員、一位招募專員、三位用人主管）、五個職缺、200 筆測試履歷（包含待指派、解析失敗、已結案與備註）與 300 筆歷史紀錄。

履歷筆數可以調整：`--resumes 200`；不要履歷用 `--resumes 0`。內容固定，每台電腦產生的資料相同。

**移除種子履歷**（測試帳號、職缺、組別都保留，可以照常登入；之後再執行 `load` 會重新產生履歷）：

```bash
.venv/bin/python -m backend.seed clear
```

**完整移除種子資料**（另外移除種子職缺與組別，並停用測試帳號；資料庫其他內容保留）：

```bash
.venv/bin/python -m backend.seed clear --all
```

完整移除後，測試帳號會無法登入。重新執行 `load` 會啟用示範帳號，並把密碼還原為 `demo-admin2026`。

**忘記管理員密碼**：

```bash
.venv/bin/python -m backend.features.accounts.seed reset-password --email admin@example.com
```

**履歷測試資料已併入種子資料**，不需要另外執行其他指令。`dev_seed` 只保留給效能測試使用，不要在有種子資料的資料庫上執行。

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

正式環境不使用 Vite 開發伺服器，前端與後端由同一個 Docker 映像提供。同一份程式碼靠環境變數 `TL_MODE` 切換三種模式：`company`（公司版，預設）、`demo`（公開示範版，含示範登入按鈕）、`presentation`（發表版，手動輸入帳密）。

```bash
docker build -t talentlens .
docker run -p 8000:8000 -e TL_COOKIE_SECURE=0 -e TL_MODE=demo -v "$PWD/data:/app/data" talentlens   # 本機測試；正式環境 TL_COOKIE_SECURE=1
```

部署步驟（Render、地端）、三種模式的差異、環境變數與上線前檢查清單見 [docs/DEPLOY.md](docs/DEPLOY.md)。示範版的資料皆為虛構，會定期重置。

## 協作規則

- `stag` 是目前的共用分支。功能分支命名為 `feature/<模組>-<簡述>`。
- 不要提交 `.env`、資料庫檔案、原始信件或任何真實個資。測試資料一律使用合成資料。
- 修改分頁、角色、命名或分工，先更新 `docs/ARCHITECTURE.md`，再改程式碼。

## 工具

- 版本控制：GitHub
- 開發環境：VS Code（建議安裝 `.vscode/extensions.json` 內的擴充套件）
