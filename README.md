# 履歷信件篩選管理系統

系統自動收取招募信箱的應徵信、解析履歷；HR 在後台篩選後轉寄用人主管；週報由系統自動產出。

> 目前狀態：**第一階段假資料登入已完成**（前端，尚未接後端 API）。已完成前端大框架與假資料登入。

## 文件

| 文件 | 內容 |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 架構、頁面地圖、角色權限、命名規範、分工（**開發前必讀**） |
| [docs/PROMPT_SKELETON.md](docs/PROMPT_SKELETON.md) | 大框架的 AI prompt（已完成，保留作為紀錄） |

## 技術

| 層 | 技術 |
|---|---|
| 前端 | React 18、Vite 8、TypeScript 5（strict）、React Router 6、Ant Design 5、TanStack Query 5 |
| 後端 | FastAPI（Python），尚未開始 |
| 資料庫 | 待定案 |

## 專案結構

```
hr-homework/
├── docs/          架構與 prompt 文件
├── config/        jobs.yaml（職缺與必要條件，待補）
├── backend/       FastAPI（目前為佔位檔）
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

## 啟動後端（尚未實作）

```powershell
pip install -r requirements.txt
uvicorn backend.main:app --reload
```

目前 `backend/main.py` 仍是佔位檔，這個指令還不會啟動任何 API。

## 協作規則

- `main` 分支必須隨時可以執行。
- 每個功能開 `feature/<模組>-<簡述>` 分支，透過 Pull Request 合併。
- 不要提交 `.env`、資料庫檔案、原始信件或任何真實個資。
- 修改分頁、角色、命名或分工，先更新 `docs/ARCHITECTURE.md`，再改程式碼。

## 工具

- 版本控制：GitHub
- 開發環境：VS Code（建議安裝 `.vscode/extensions.json` 內的擴充套件）
