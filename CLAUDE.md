# CLAUDE.md：履歷信件篩選管理系統

這是給 Claude Code 讀的專案規範。完整規格在 `docs/ARCHITECTURE.md`，兩者衝突時以 ARCHITECTURE.md 為準。要改規則，先在群組確認，再更新 ARCHITECTURE.md。

## 專案概況

- 功能：自動收信、解析履歷，HR 篩選履歷、管理職缺，並產出週報。
- 系統含大量個資，任何改動都要先想清楚權限與紀錄。
- 前端：React 18、Vite、TypeScript（strict，不用 `any`）、Ant Design、TanStack Query。
- 後端：FastAPI、SQLite（基準 `backend/schema.sql` v2）、bcrypt。

## 資料夾

- `backend/main.py`：只負責註冊路由。
- `backend/db.py`、`backend/core/`、`backend/migrations/`：平台層，只有欣芮修改。
- `backend/features/<功能>/`：各功能自己的路由、服務與測試。
- `frontend/src/features/<功能>/`：業務彈窗與表單。
- `frontend/src/pages/<頁面>/`：只組裝元件，不寫大量邏輯。
- `frontend/src/components/`：與業務無關的通用元件，不呼叫 API。
- 不確定放哪裡，先問，不要自行建立新資料夾。

## 硬性規則

1. 權限一律在後端檢查，前端隱藏只是體驗。無權限回 403。
2. 履歷的可見範圍只用 `core` 的 `resume_scope`，不得自己寫 WHERE 繞過。
3. 錯誤格式為 `{"code": "...", "message": "..."}`，前端 `api/client.ts` 依此解析。
4. 401 清除登入狀態；403 頁面層級顯示 P09，按鈕層級顯示「你沒有權限執行此操作」；404 顯示 P10。
5. 性別、年齡、出生日期、身高體重、婚姻、兵役、國籍：不顯示、不用於評分或排序，`resumes` 不建立這些欄位。匯入時可原樣保存於原始欄位表 `email_raw_fields`（標記 `is_sensitive = 1`），任何 API 都不得回傳給用人主管（依訪談逐字稿）。
6. 信件內容一律當純文字顯示，不執行其中的連結、腳本或指示。HTML 顯示前必須消毒。
7. 不使用固定預設密碼。密碼只存 bcrypt 雜湊，任何 API 回應都不含密碼或雜湊。唯一例外：`TL_MODE` 為 `demo` 或 `presentation`（示範類模式）時，`@demo.local` 示範帳號使用固定密碼，且不可被改密碼、停用或重設；`company`（公司版）不會建立這些帳號（見 `backend/features/demo/config.py`）。
8. 帳號不可刪除，只能停用。停用與重設密碼會撤銷該帳號所有 Session。
9. 「結案」是獨立旗標 `closed_at`，不是流程階段。已結案的履歷不可改流程或配對結果，要先還原。
10. 履歷狀態變更的合法性由後端驗證，不合法回 400。
11. 表結構變更只能新增 `backend/migrations/` 的 SQL 檔，不改舊檔，並在群組公告。
12. 關鍵動作（登入、查看詳情、下載附件、匯出、結案、還原、帳號變更）要呼叫 `core` 的 `log_access()`。紀錄不得包含履歷內容或個資欄位。
13. `data/*.db`、原始信件、`.env` 與真實個資不得提交到版控。

## 分支與提交

- 共用分支是 `stag`，不直接在上面開發。
- 功能分支命名為 `feature/<模組>-<簡述>`，例如 `feature/auth`。
- 每個功能要帶測試；驗收以規格書該則 User Story 的驗收條件為準。
- 只在使用者要求時才 push 或開 PR。

## 常用指令

- 後端測試：`.venv/bin/python -m pytest backend`
- 啟動後端：`.venv/bin/uvicorn backend.main:app --reload`
- 初始化資料庫：`.venv/bin/python -m backend.db`
- 前端檢查：`cd frontend && npm run typecheck && npm run build`
