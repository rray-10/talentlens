# TalentLens 需求對照與調整紀錄

> 給專案團隊閱讀。說明目前專案的需求來源、各模組的實作位置，以及 `feature/liuyu` 這一輪的調整內容。
> 規格以 [docs/ARCHITECTURE.md](ARCHITECTURE.md) 為準；本輪修正的細節見 [docs/changes-liuyu.md](changes-liuyu.md)；展示用資料見 [docs/demo-resume-scenarios.md](demo-resume-scenarios.md)。
> 狀態標示以程式碼與本機測試為依據。未在瀏覽器完整驗證的項目會註明。

---

## 1. 專案概要

系統自動收取招募信箱的應徵信、解析履歷；HR 在後台篩選履歷、管理職缺；首頁與週報提供統計。

| 層 | 技術 |
|---|---|
| 前端 | React 18、Vite、TypeScript（strict，不用 `any`）、Ant Design、TanStack Query、lucide-react |
| 後端 | FastAPI、SQLite（基準 `backend/schema.sql`，之後的變更只能用 `backend/migrations/` 的 SQL 檔）、bcrypt |

目前分支：`feature/liuyu`（以 `stag` 為共用分支，功能分支命名為 `feature/<模組>-<簡述>`）。

---

## 2. 需求來源

| 文件 | 內容 |
|---|---|
| `docs/ARCHITECTURE.md` | 全組共同規範：MVP 範圍、角色權限、頁面地圖、狀態流程、資料表合約、登入安全、分工 |
| `docs/changes-liuyu.md` | 這一輪與產品負責人確認的修正（A1–A15） |
| `docs/specs/歷史紀錄與外部API規劃.md` | 歷史紀錄匯入格式（11 欄）與外部 API 規劃 |
| `CLAUDE.md` | 硬性規則：權限在後端檢查、履歷可見範圍只用 `resume_scope`、錯誤格式、個資不顯示、存取紀錄、不提交資料庫等 |

衝突時以 ARCHITECTURE.md 為準（ARCHITECTURE.md 第 12 節列出目前採用的決定與待確認事項）。

---

## 3. MVP 模組對照

| 模組 | 內容 | 狀態 | 主要實作位置 | 負責 |
|---|---|---|---|---|
| M1 登入／登出 | 帳密登入、登出、閒置 30 分鐘登出、登入鎖定 | 已完成 | `backend/features/auth/`、`backend/core/` | 欣芮 |
| M2 履歷管理 | 收信、解析、列表、搜尋篩選、詳情、流程、批次、人工審核 | 已完成 | `backend/features/importer/`、`backend/features/resumes/`、`frontend/src/pages/resumes/`、`frontend/src/pages/resume-detail/` | Aiden（收信）、阿崴（列表詳情流程）|
| M2 待指派 | 找不到職缺的履歷進待指派佇列，人資指派職缺 | 已完成 | `backend/features/jobs/assign.py`、`GET /api/pending-assignments` | 欣芮（資料與規則）、阿崴（畫面）|
| M2 歷史紀錄匯入 | 依規格的 11 欄格式匯入，用於黑名單比對 | 已完成 | `backend/features/resumes/history_import.py`、`history_check.py` | — |
| M4 結案與還原 | 結案為獨立旗標，已結案不可改流程，可還原 | 已完成 | `backend/features/resumes/flow.py`、`referral.py` | 阿崴 |
| M5 首頁儀表板 | 即時卡片、收件趨勢、週報、匯出 PDF、匯出 Excel | 已完成 | `backend/features/dashboard/`、`frontend/src/pages/dashboard/` | 阿圭 |
| M6 權限管理 | 帳號管理（P06）、職缺與負責人（P07） | 已完成（組別管理畫面待做） | `backend/features/accounts/`、`backend/features/jobs/`、`frontend/src/pages/admin/` | 欣芮 |
| 存取紀錄 | 關鍵動作寫入 `access_logs`，不提供查詢頁 | 後端已完成 | `backend/core/` 的 `log_access()` | 欣芮 |

### 3.1 權限與可見範圍

| 角色 | 可見範圍 | 備註 |
|---|---|---|
| `admin` 系統管理員 | 全部履歷與職缺（含待指派） | 已知風險：可看全部個資，見第 5 節 |
| `recruiter` 招募專員 | 負責職缺的履歷（含已結案）；待指派 | 不能管理帳號 |
| `manager` 用人主管 | 自己是用人主管的職缺的履歷，唯讀 | 看不到待指派 |

- 權限在後端檢查，無權限回 403；前端隱藏只是體驗。
- 履歷可見範圍只用 `core` 的 `resume_scope`（`resume_visible`），不在各 API 自行寫條件。

### 3.2 履歷狀態

履歷由三個獨立欄位組成（不是單一狀態欄位）：

| 欄位 | 值 | 說明 |
|---|---|---|
| 配對結果 `match_result` | 待確認、符合、不符合 | 判定引擎依職缺條件產生；待確認可人工審核 |
| 流程 `stage` | 待聯繫、已聯繫、已安排面試、錄取、未錄取 | 只有符合的履歷有流程；符合時自動進入待聯繫 |
| 結案 `closed_at`、`close_reason` | 已錄取、未錄取、不符資格、未回覆、求職者婉拒、非應徵信、已轉介、其他 | 獨立旗標；結案後不可改流程，要先還原 |

流程與結案的合法性由後端驗證（不合法回 400，已結案回 409）。

---

## 4. 本分支（feature/liuyu）調整內容

對應 `docs/changes-liuyu.md` 的編號。已提交的部分列出 commit；未提交的部分標示為「工作區」。

### 4.1 已提交

| commit | 內容 |
|---|---|
| `5a3cc01` | 履歷排序、週報排序與種子資料更新（見下方各項） |
| `7e0c28c` | 新增展示用履歷範例說明 `docs/demo-resume-scenarios.md` |

### 4.2 各項調整

| 編號 | 需求 | 調整內容 | 實作位置 |
|---|---|---|---|
| A1 | 「今日新進」改名 | 首頁卡片改為「今日收到履歷」，計算不變 | `frontend/src/features/dashboard/StatCards.tsx` |
| A3 | 移除「即時工作概況」標題 | 首頁不顯示該區塊標題 | `frontend/src/pages/dashboard/` |
| A5 | 隱藏「待處理天數」欄 | 前端隱藏；後端的 `sort=waiting` 保留 | `frontend/src/features/resumes/ResumeTable.tsx` |
| A6 | 流程區塊補充說明 | 詳情頁流程區加上「結案僅表示無須再追蹤」的說明文字 | `frontend/src/features/resumes/` |
| A7 | 「面試率」改「邀約成功率」，「面試中」改「已安排面試」 | 名詞統一；公式不變 | 首頁卡片、週報、交叉分析、漏斗、PDF |
| A8 | 轉介規則 | 轉介產生新履歷，依符合或不符合繼承流程、備註、投遞紀錄、操作紀錄；新履歷依目標職缺重新判定，不符合則 409 並回滾 | `backend/features/resumes/referral.py` |
| A9 | 黑名單成為比對條件 | 比對時自動查歷史資料，命中即「不符合」，不顯示可轉介；詳情頁第一列顯示「黑名單」（即時查詢，不寫入判定表） | `backend/features/resumes/matching.py`、`detail.py` |
| A10 | 「解析失敗」改「履歷資料不完整」 | 判定規則：必要（姓名、最高學歷、應徵職缺）＋ Email 或手機擇一；不完整不進入比對；匯入、編輯、指派時重新計算；首頁卡片附提示 | `backend/features/resumes/detail.py`（`missing_fields`）、`edit.py`（`refresh_completeness`）、`frontend/src/features/resumes/ParsedFields.tsx`、`ResumeEditForm.tsx` |
| A11 | 週報匯出 Excel | 與 PDF 同範圍（目前篩選），所有區塊放在同一工作表 | `backend/features/dashboard/excel.py`（新增） |
| A12 | 所有履歷都可轉介 | 原本只有不符合可轉介，改為完整且已判定的履歷（符合、不符合）都可轉介；命中黑名單者仍不可 | `backend/migrations/0022_referrals_allow_complete_resumes.sql`、`referral.py` |
| A14 | 解析失敗履歷可選應徵職缺 | 編輯表單新增「應徵職缺」下拉（開放中的職缺）；儲存時先指派職缺 | `frontend/src/features/resumes/ResumeEditForm.tsx`、`frontend/src/api/resumes.ts`（`assignResumeJob`） |
| A15 | 職缺已關閉 | 符合且職缺已關閉者加「職缺已關閉」標籤；篩選器新增選項；不自動結案 | `backend/features/resumes/repo.py`、前端篩選列 |

### 4.3 本輪補充（列表與排序）

| 項目 | 規則 | 實作位置 |
|---|---|---|
| 配對結果排序 | 第一層固定：待確認 → 不符合 → 符合；第二層為標籤數量（配對結果、職缺已關閉、可轉介）；同數量時可轉介排前；降冪數量多的在前 | `backend/features/resumes/repo.py`（`match_sorted`），列表、上一份／下一份、匯出共用 |
| 各職缺比較排序（週報） | 收到、符合、已安排面試、已錄取、三個率欄可排序；點三次為循環（降冪、升冪、取消）；「—」排最後；總計列固定 | `frontend/src/features/dashboard/WeeklyReport.tsx` |
| 詳情必要標籤 | 必要：姓名、最高學歷、應徵職缺；Email 或手機為「擇一」；工作經歷與技能不標必要 | `frontend/src/features/resumes/ParsedFields.tsx` |

### 4.4 本輪補充（首頁與趨勢圖）

| 項目 | 規則 | 狀態 |
|---|---|---|
| 「待處理轉介」卡片 | 點擊帶入「可轉介」篩選，依投遞日期由舊到新 | 已提交於工作區，見第 5 節待決定事項 |
| 「符合・待聯繫」卡片 | 點擊帶入 `match_result=符合&status=待聯繫`（原本誤用 `stage` 參數，列表不認得） | 工作區 |
| 收件趨勢比對期間 | X 軸下方顯示比對期間的日期，以虛線圖示標示（與比較期折線樣式一致） | 工作區 |

卡片與清單的條件一致；列表預設只顯示近三個月的投遞（`_default_since`），卡片計入全部，所以「符合・待聯繫」卡片的 74 筆與點進去的 68 筆不同。這是目前接受的差異。

### 4.5 種子與展示資料

| 項目 | 內容 | 說明 |
|---|---|---|
| 種子程式 | `python -m backend.seed load --resumes 2000 --history 300` | 版本 v4；程式已提交，資料庫不進版控 |
| 歷史紀錄 | 560 列，120 人；80 人有 3 列應徵、其中 20 人有任職列 | `backend/seed/history.py` |
| 活動資料 | 轉介、聯繫紀錄、人工修改 | `backend/seed/activity.py`（新增） |
| 展示資料調整（本機） | 資料不完整 79 → 7（保留 7 種代表狀況）；符合・待聯繫 310 → 74；今日收到 69 | 只改本機 `data/app.db`，**不在版控**；重新載入種子後需重做 |

展示用的履歷編號與狀況見 [docs/demo-resume-scenarios.md](demo-resume-scenarios.md)。重新載入資料後編號會改變。

### 4.6 已撤回

- 履歷列表翻頁跳回第 1 頁的修正（`frontend/src/pages/resumes/index.tsx`）：已依指示丟棄，未保留在分支上。原因是換頁時 `keepPreviousData` 的暫時資料會觸發頁碼同步，把頁碼改回第 1 頁。若要保留，需要重新套用。

---

## 5. 待決定與已知差異

| 項目 | 目前狀況 | 需要誰確認 |
|---|---|---|
| 首頁「待處理轉介」卡片數字 | 卡片顯示 85（待處理的轉介，定義為有轉介但尚未成立），點進去的可轉介清單有 255 筆（未結案） | 產品負責人：卡片要改成可轉介總數，還是清單改為只列出 85 筆 |
| 列表預設近三個月 | 卡片計入全部，清單預設近三個月；差異 74 vs 68 | 已確認：條件一致即可，月份範圍不調整 |
| 組別管理畫面 | 資料表與查詢已就緒，畫面未做（ARCHITECTURE 第 23 節） | 權限是否僅系統管理員 |
| 系統管理員看全部個資 | ARCHITECTURE 第 23.2 節記錄的已知風險 | PM 決定是否分開「系統維運」與「看履歷內容」 |
| 週報「收到履歷數」定義 | 目前不含結案原因為「非應徵信」者 | PM 確認（ARCHITECTURE 第 12 節） |
| 信件內容與附件 | 依 CLAUDE.md，信件一律當純文字顯示，HTML 需消毒 | 已在後端與前端實作，需在新功能中持續遵守 |

### 5.1 文件與程式不一致（需修正文件）

| 文件位置 | 文件寫法 | 程式實際 |
|---|---|---|
| ARCHITECTURE §22.2 `status_history` | 欄位 `old_status`、`new_status` | 資料表為 `old_value`、`new_value` |
| ARCHITECTURE §22.3 列舉 | 履歷狀態：待篩選、面試中、未錄取、已錄取；應徵來源：A 人力銀行…D 人才網 | 程式使用配對結果與流程（見第 3.2 節）；來源為 104、111、小雞上工、內推、自行投遞、其他（待確認） |
| ARCHITECTURE §22.2 `resumes` 欄位 | 列出 `duplicate_of` 等欄位 | 以 `backend/schema.sql` 與 migration 為準，請逐一對照 |

---

## 6. 驗證狀態

| 項目 | 結果 | 備註 |
|---|---|---|
| 後端履歷測試 `backend/tests/resumes` | 188 passed | 最近一次執行（後端未再修改後的結果） |
| 後端完整測試 | 464 passed、15 skipped（先前一次） | 此後有調整，建議重新執行 `.venv/bin/python -m pytest backend` |
| 前端 `npm run typecheck`、`npm run build` | 通過 | 最近一次 |
| 瀏覽器實際操作 | 未完整驗證 | 排序箭頭、各職缺比較排序、詳情標籤、趨勢圖比對軸、首頁卡片連結，需在瀏覽器中確認 |

---

## 7. 不在版控的內容

以下內容不得提交（CLAUDE.md 第 13 條）：

- `data/*.db`（本機資料庫，含種子資料與管理員帳號）
- 原始信件、`.env`、真實個資
- `backend/seed` 產生的資料；需要時請各自執行種子指令產生

管理員密碼只存在本機資料庫的雜湊值中，不寫入任何檔案。
