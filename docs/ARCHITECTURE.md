# 履歷信件篩選管理系統：架構與分頁說明（v3）

> 本文件是全組共同的規範。
> 依據：《需求規格書 v0.1》、《低保真線框圖》、《元件邏輯規格（工程實作版）》。
> 三份文件有出入時，以《元件邏輯規格》與 MVP 分工表為準，衝突處見第 12 節。
> 修改規範時，先在群組提出，確認後更新本文件，再改程式碼。

---

## 1. 系統說明

系統自動收取招募信箱的應徵信、解析履歷；HR 在後台篩選後轉寄用人主管；週報由系統自動產出。

## 2. MVP 範圍

| 模組 | 內容 | 本版 |
|---|---|---|
| M1 登入／登出 | 帳密登入、登出、閒置登出、登入鎖定（見第 17 節） | 要做 |
| M2 履歷管理 | 收信、解析、列表、搜尋篩選、詳情、狀態、批次操作 | 要做 |
| M3 信件轉寄 | 選用人主管、預覽、寄出 | 要做 |
| M4 已封存履歷 | 封存、查看、還原、永久刪除（僅管理員） | 要做 |
| M5 首頁儀表板 | 卡片、趨勢、週報、匯出 PDF | 要做 |
| M6 權限管理 | 帳號管理（P06）、職缺與負責人（P07） | 要做（兩個分頁） |
| 存取紀錄 | 後端寫入關鍵事件（第 17 節） | 簡易版要做；不做查詢頁（P08） |

## 3. 技術選擇

| 層 | 技術 | 版本（`frontend/package.json`） |
|---|---|---|
| 前端框架 | React | `^18.3.1`（react、react-dom） |
| 語言 | TypeScript（strict） | `^5.9.3`，不使用 `any` |
| 建置工具 | Vite | `^8.4.1`，`npm run build` 會先執行 `tsc --noEmit` |
| Vite 外掛 | @vitejs/plugin-react | `^6.3.1` |
| 路由 | React Router | `react-router-dom` `^6.30.6`，巢狀路由與 `<Outlet />` |
| UI | Ant Design | `antd` `^5.29.3`，繁中語系 `zh_TW` |
| 資料請求 | TanStack Query | `@tanstack/react-query` `^5.108.4` |
| 圖示 | Lucide | `lucide-react` `^1.87.0` |
| 字型 | Manrope、Noto Sans TC | `@fontsource-variable/manrope` `^5.3.0`、`@fontsource-variable/noto-sans-tc` `^5.3.1`（隨專案打包，不連外部字型服務） |
| 型別套件 | @types/react、@types/react-dom | `^18.3.32`、`^18.3.7`（開發依賴） |
| 後端 | FastAPI（Python） | 登入與權限開發中（`feature/auth`）；REST API，自動產生 OpenAPI |
| 密碼雜湊 | bcrypt | `bcrypt` 套件 |
| 資料庫 | SQLite | 以 `backend/schema.sql`（v2）為基準；之後表結構變更只能用 `backend/migrations/` 的 SQL 檔 |

深淺模式：色票集中在 `app/theme.ts`，切換與保存由 `app/ThemeModeProvider.tsx` 處理（`localStorage` 鍵 `talentlens-theme`，只存 `light`／`dark`，預設淺色）。元件內不寫死色碼。

安裝與檢查指令：

```powershell
cd frontend
npm install
npm run dev          # 開發伺服器
npm run typecheck    # 型別檢查
npm run build        # 型別檢查 + 打包
```

## 4. 專案結構

```
hr-homework/
├── docs/                          文件（本檔案）
├── config/jobs.yaml               職缺與必要條件
├── backend/
│   ├── main.py                    入口，只負責註冊路由
│   ├── core/                      設定、Session、密碼雜湊、權限檢查、存取紀錄（平台層，只有欣芮修改）
│   ├── migrations/                資料表變更的 SQL 檔，依編號順序執行，不改舊檔
│   ├── features/
│   │   ├── auth/                  登入、登出、目前使用者
│   │   ├── importer/              收信與解析
│   │   ├── resumes/               列表、詳情、狀態、轉寄、封存、還原、刪除
│   │   ├── dashboard/             首頁統計、週報、PDF
│   │   ├── accounts/              帳號管理（P06）
│   │   └── jobs/                  職缺與平台職缺名稱對照
│   └── tests/
└── frontend/
    └── src/
        ├── app/                   路由與選單設定、入口、落地頁規則
        ├── layout/                Header、側邊選單
        ├── auth/                  角色、登入狀態、角色守門
        ├── components/            共用元件（與業務無關）
        ├── features/              業務元件：彈窗、專屬表單
        ├── pages/                 頁面，一頁一個資料夾，只負責組裝
        ├── api/                   請求函式、錯誤處理、自動產生的型別
        └── lib/                   常數、格式化、URL 參數 hook
```

### 資料夾用途

| 資料夾 | 可以放 | 不可以放 |
|---|---|---|
| `app/` | 路由與選單設定、落地頁規則、入口 | 頁面內容 |
| `layout/` | Header、側邊選單、版面骨架 | 業務邏輯 |
| `auth/` | 角色、登入狀態、角色守門 | 登入表單（放在 `pages/login/`） |
| `components/` | 通用元件 | 寫死的業務欄位、API 呼叫 |
| `features/` | 彈窗、業務專屬表單與小元件 | 整頁內容 |
| `pages/` | 取資料、排版、組裝 features 與 components | 大量邏輯、可重用的元件 |
| `api/` | 請求函式、錯誤型別、型別定義 | 頁面狀態 |
| `lib/` | 常數、格式化、`useQueryState` | React 元件 |

判斷準則：與業務無關且會被多頁使用，放 `components/`；與某個業務功能有關，放 `features/`；整頁放 `pages/`。

## 5. 角色與權限

| 角色 | 代碼 | 登入後落地頁 | 可見資料範圍 |
|---|---|---|---|
| 系統管理員 | `admin` | `/` 首頁 | 全部職缺，含「未分類」 |
| 招募專員 | `recruiter` | `/` 首頁 | 負責職缺的履歷（含已封存），看不到「未分類」 |
| 用人主管 | `manager` | `/resumes` 履歷列表 | 自己是用人主管的職缺的履歷，全部唯讀 |

- 資料範圍一律由後端過濾，前端隱藏只是體驗；直接呼叫 API 也要回 403。
- 更換職缺負責人後，可見範圍立即切換，不需重新登入。

### 權限矩陣

| 功能 | admin | recruiter | manager |
|---|---|---|---|
| 首頁與週報統計 | 全部 | 負責職缺 | — |
| 匯出統計 PDF | 全部 | 負責職缺 | — |
| 履歷列表與詳情 | 全部 | 負責職缺 | 自己是用人主管的職缺（唯讀） |
| 下載附件 | ✓ | ✓ | 自己是用人主管的職缺 |
| 變更狀態、加備註 | ✓ | ✓ | — |
| 轉寄給用人主管 | ✓ | ✓ | — |
| 封存、還原 | ✓ | ✓ | — |
| 永久刪除 | ✓ | — | — |
| 職缺與負責人 | ✓ | — | — |
| 帳號管理（新增、編輯、停用、重設密碼、解除鎖定） | ✓ | — | — |
| 待指派佇列（查看、指派職缺） | ✓ | ✓ | — |
| 組別管理（第 23 節，待確認） | ✓ | — | — |

## 6. 頁面地圖

路由、角色與選單只在 `frontend/src/app/routeConfig.ts` 登記一次。`routes.tsx`（守門）、`menu.ts`（側邊選單）、登入頁的 `next` 權限判斷都從它產生。頁面內不判斷角色。

| 編號 | 路徑 | 頁面 | 資料夾 | 可用角色 | 選單 | MVP |
|---|---|---|---|---|---|---|
| P01 | `/login` | 登入 | `pages/login/` | 未登入 | — | 做 |
| P02 | `/` | 首頁儀表板 | `pages/dashboard/` | admin、recruiter | 首頁 | 做 |
| P03 | `/resumes` | 履歷列表 | `pages/resumes/` | 全部 | 履歷 | 做 |
| P04 | `/resumes/:id` | 履歷詳情 | `pages/resume-detail/` | 全部（manager 限自己的） | — | 做 |
| P05 | `/archived` | 已封存履歷 | `pages/archived/` | admin、recruiter | 已封存履歷 | 做 |
| P06 | `/admin/accounts` | 帳號管理 | `pages/admin/accounts/` | admin | 權限管理（分頁） | 做 |
| P07 | `/admin/jobs` | 職缺與負責人 | `pages/admin/jobs/` | admin | 權限管理 | 做 |
| P08 | `/admin/logs` | 操作紀錄 | — | admin | — | 不做（後端照寫） |
| P09 | 任何路徑（權限不足時） | 無權限 | `pages/forbidden/` | 全部 | — | 做 |
| P10 | `*` | 找不到頁面 | `pages/not-found/` | 全部 | — | 做 |
| — | `/403` | 無權限（直接開啟時） | `pages/forbidden/` | 全部 | — | 做 |

`/403` 路由只供直接開啟時顯示。權限不足時，P09 直接渲染在原網址，不會導向 `/403`。

### P09、P10 頁面內容

| 頁面 | 顯示內容 | 按鈕 | 觸發來源 |
|---|---|---|---|
| P09 無權限 | 「你沒有權限查看此頁面」 | admin、recruiter 為「回到首頁」（`/`）；manager 為「回到履歷列表」（`/resumes`） | 路由守門判定角色不符；頁面 API 回 403；直接開啟 `/403` |
| P10 找不到頁面 | 「找不到此頁面」 | 同上 | 未定義的路徑；詳情 API 回 404（履歷不存在或已永久刪除） |

兩頁都在 `AppLayout` 內顯示，保留選單與 Header。

### 選單（`app/menu.ts`）

| 項目 | 路徑 | 角色 |
|---|---|---|
| 首頁 | `/` | admin、recruiter |
| 履歷 | `/resumes` | admin、recruiter、manager |
| 已封存履歷 | `/archived` | admin、recruiter |
| 權限管理 | `/admin/jobs` | admin |

- 不可見的選單直接不渲染，不用停用（disabled）顯示。
- 權限管理有兩個分頁（Tabs）：「帳號」（`/admin/accounts`）、「職缺與負責人」（`/admin/jobs`）。點選單預設進「帳號」。
- 表單有未儲存內容時切換分頁，先問「放棄未儲存的修改？」。
- 用人主管只會看到「履歷」，範圍為自己是用人主管的職缺的履歷（唯讀）。轉寄功能已移除，因此不再以轉寄紀錄決定可見範圍。

### 落地與跳轉規則（`app/homePath.ts`）

- 登入後：admin、recruiter 到 `/`；manager 到 `/resumes`。
- 已登入者進入 `/login`：直接轉到落地頁。（第一階段假資料版已實作）
- `/admin` 導向 `/admin/accounts`。
- 403 頁的按鈕：admin、recruiter 回 `/`；manager 回 `/resumes`。

## 7. 全站行為

| 情況 | 規則 |
|---|---|
| API 回 401 | 清除前端使用者狀態，導向 `/login?next=原網址`，登入後回原網址。第一階段假資料版已實作：收到 401 時清除登入狀態，由 `RequireAuth` 導向登入頁 |
| 頁面層級 403 | 顯示 P09，網址保持原路徑，不改寫 |
| 按鈕層級 403 | 顯示「你沒有權限執行此操作」 |
| 頁面層級 404 | 顯示 P10 |
| 未定義路徑 | 顯示 P10 |
| 登出後按上一頁 | Session 已失效，重新請求得 401，不可顯示履歷內容 |
| 載入中 | 表格或卡片顯示「載入中」；送出中按鈕 disabled，防止重複送出 |
| 空狀態 | 表格無資料顯示「沒有符合條件的履歷」；有篩選時加「清除篩選」 |
| API 失敗 | 顯示錯誤訊息與「重試」；表單保留已輸入內容 |
| 彈窗關閉 | 「取消」、右上 ×、Esc 都關閉且不送出；送出成功才關閉；失敗留在彈窗內顯示錯誤 |
| 解析不到的欄位 | 顯示「未解析」，不留白 |
| 系統值為空 | 顯示「—」（例：未分類履歷的負責 HR） |
| 日期時間 | 台北時間，顯示 `YYYY/MM/DD HH:mm`；日期選擇器為 `YYYY/MM/DD` |
| 不顯示欄位 | 性別、年齡、出生日期、身高體重、婚姻、兵役、國籍，不出現在任何列表、詳情、搜尋、統計，也不用於評分。匯入時保存在 `email_raw_fields`（`is_sensitive = 1`），不回傳給用人主管 |
| 信件內容 | 一律當純文字（跳脫 HTML），不執行其中的連結、腳本或指示 |
| 閒置登出 | 閒置 30 分鐘（最後一次 API 請求起算）後 Session 失效；API 回 401（錯誤碼 `SESSION_IDLE_TIMEOUT`），前端導到 `/login?reason=idle`，顯示「閒置過久，已自動登出」。不跳提醒彈窗 |
| 登入鎖定 | 同一帳號連續失敗 5 次鎖定 15 分鐘；同一 IP 10 分鐘內失敗 20 次暫停登入，直到這 10 分鐘內的失敗次數低於 20 次。見第 17 節 |

## 8. URL 與列表狀態

- 列表的搜尋、篩選、排序、頁碼都寫進 query string。
- 好處：首頁卡片可帶篩選跳轉；詳情頁可依同一組條件算上一份／下一份；重新整理不遺失。
- 共用 hook：`lib/query-state.ts` 的 `useQueryState`。
  - 任一篩選條件變更時，頁碼重設為 1；換頁與排序不重設。
  - 預設值不寫進網址。

## 9. 履歷狀態流程

履歷有 5 個狀態。「封存」是獨立旗標 `is_archived`，不是狀態；還原時回到封存前的狀態。

| 目前狀態 | 進入方式 | 下拉選單可選 |
|---|---|---|
| 待篩選 | 收信後系統自動建立 | 未錄取（「已轉寄主管」只能經轉寄產生） |
| 已轉寄主管 | 轉寄成功後自動變更 | 面試中、未錄取 |
| 面試中 | HR 手動 | 已錄取、未錄取 |
| 已錄取 | HR 手動 | 無（結案，可封存） |
| 未錄取 | HR 手動 | 無（結案，可封存） |

- 任何狀態都可封存；已轉寄主管的履歷可再轉寄給其他主管。
- 後端驗證狀態轉換是否合法，不合法回 400。前端選單只是體驗。

### 共用常數（`lib/constants.ts`）

- `RESUME_STATUS`：5 個狀態與顏色對應，給 `StatusTag` 使用。
- `ARCHIVE_REASONS`：不符資格、已錄取、已婉拒、重複投遞、非應徵信、其他。
- `SOURCE_CHANNELS`：A 人力銀行、B 人力銀行、C 打工平台、D 人才網、內推、自行投遞。

## 10. 共用元件（`components/`）

| 元件 | 用途 | 主要 props |
|---|---|---|
| `PageHeader` | 頁面標題與右側操作區 | `title`、`extra?` |
| `DataTable` | 包裝 Ant Design Table，支援伺服器端分頁與排序 | `columns`、`dataSource`、`loading`、`rowKey`、`pagination`、`sort`、`onRowClick?` |
| `StatusTag` | 狀態標籤 | `status` |
| `ConfirmDialog` | 確認視窗，危險操作用紅色 | `open`、`title`、`content?`、`danger?`、`confirmText`、`onConfirm`、`onCancel` |
| `ReasonModal` | 必選原因（封存用） | `open`、`title`、`options`、`onSubmit(reason)`、`onCancel`、`errorMessage?` |
| `EmptyState` | 空狀態 | `description`、`action?` |
| `ErrorPanel` | 錯誤與重試 | `message`、`onRetry?` |
| `LoadingBlock` | 載入中的統一外觀 | — |

## 11. 彈窗與業務元件（`features/`）

以下一律用彈窗，不另開頁面。

| 彈窗 | 放在 | 使用頁面 | 負責模組 |
|---|---|---|---|
| 轉寄（收件人、主旨、內文、附件） | `features/resumes/ForwardModal.tsx` | P03、P04 | 阿圭 |
| 轉寄確認 | `features/resumes/ForwardConfirmModal.tsx` | P04 | 阿圭 |
| 封存原因 | `features/resumes/ArchiveModal.tsx`（內部用 `ReasonModal`） | P03、P04 | 阿崴 |
| 永久刪除確認 | `features/resumes/PermanentDeleteModal.tsx` | P05 | 欣芮 |
| 職缺表單（含平台職缺名稱對照） | `features/admin/jobs/JobForm.tsx` | P07 | 欣芮 |
| 帳號表單、新密碼顯示彈窗、重設密碼確認 | `features/admin/accounts/` | P06 | 欣芮 |

- `features/admin/` 對應「權限管理」模組，與 `pages/admin/` 結構一致：`pages/admin/jobs/` 對應 `features/admin/jobs/`。之後的帳號管理（P06）與操作紀錄（P08）也放在 `features/admin/` 下。
- 閒置登出不跳提醒，因此不建立提醒彈窗檔案。

## 12. 需求文件之間的衝突

目前採用的做法如下，「待確認」欄需要 PM 或組長確認。

| 項目 | 舊版文件 | 目前採用 | 待確認 |
|---|---|---|---|
| 已封存路徑 | `/archive` | `/archived` | — |
| 權限管理 | 三個分頁 | 兩個分頁：「帳號」「職缺與負責人」 | — |
| 閒置登出 | 做 | 做（30 分鐘，不跳提醒） | — |
| 403 行為 | 導向 `/403` | 保留原網址顯示 P09 | — |
| 登入落點 | US-01 寫「履歷列表」 | admin、recruiter 到 `/`，manager 到 `/resumes` | 修正 US-01 文字 |
| 轉寄後狀態 | 未定義 | 只有「待篩選」時改為「已轉寄主管」；其他狀態只記轉寄紀錄 | 待 PM 確認 |
| 週報「收到履歷數」 | 未定義 | 不含系統自動封存的非應徵信 | 待 PM 確認 |
| recruiter 打開他人職缺的履歷 | 規格寫 403 | 依規格回 403；若要不透露編號存在則改 404，前後端需一致 | 待 PM 確認 |
| 平台職缺名稱對照變更 | 未定義 | 儲存時重新比對「待指派」履歷（不再歸類「未分類」） | 待 PM 確認 |
| 找不到職缺的履歷 | 歸「未分類」，招募專員看不到 | 進「待指派」佇列，人資（系統管理員、招募專員）可看與指派；不可略過或刪除 | 已決定，需同步修改規格書 |
| 組織結構 | 規格與分工表以部門為單位 | 兩層：部門 →（可選）組別；職缺與主管以組別／部門對應，用人主管由職缺指定 | 已決定 |
| 封存與還原的負責人 | 手冊寫欣芮 | 阿崴：封存 API、還原 API、封存原因彈窗、P03/P04 封存鈕；欣芮：P05 頁面、永久刪除 | 已同意 |
| 存取紀錄 | 操作紀錄 P08 移出 MVP | 後端簡易版寫入關鍵事件，不做查詢頁；保留兩年 | 已決定 |
| 帳號初始密碼 | 未定義 | 系統產生隨機密碼，只顯示一次；不用固定預設密碼。例外：`TL_MODE` 為 `demo` 或 `presentation` 時，`@demo.local` 示範帳號使用固定密碼並鎖定，只存在示範類環境 | 已決定：隨機；示範例外已決定（群組確認後修訂規則 7） |
| 登入鎖定的錯誤訊息 | 未定義 | 鎖定中顯示「登入失敗次數過多，請 15 分鐘後再試」。只代表帳號存在且被鎖定，不透露密碼是否正確 | 已決定：顯示 |

## 13. 分工

依第二版分工表（以人名為準）。前後端由同一人負責該功能。

| 負責人 | 範圍 | 可直接修改 |
|---|---|---|
| 欣芮 | 平台底層、登入與權限、存取紀錄、帳號管理、職缺與負責人、P00、P01、P05 頁面、永久刪除、P06、P07、P09、P10、部署 | `backend/db.py`、`backend/migrations/`、`backend/core/`、`backend/features/auth/`、`backend/features/accounts/`、`backend/features/jobs/`、`frontend/src/auth/`、`frontend/src/layout/`、`frontend/src/app/`、`frontend/src/components/`、`frontend/src/pages/login/`、`frontend/src/pages/archived/`、`frontend/src/pages/admin/`、`frontend/src/pages/forbidden/`、`frontend/src/pages/not-found/`、`frontend/src/features/admin/` |
| 阿崴 | 履歷列表與詳情、封存與還原（API、封存原因彈窗、P03／P04 封存鈕） | `backend/features/resumes/`、`frontend/src/pages/resumes/`、`frontend/src/pages/resume-detail/`、`frontend/src/features/resumes/`（封存相關） |
| 阿圭 | 首頁儀表板、轉寄、轉寄紀錄、週報、PDF、PM | `backend/features/dashboard/`、`frontend/src/pages/dashboard/`、`frontend/src/features/resumes/`（轉寄相關，資料夾待確認） |
| Aiden | 收信、解析、匯入信件 | `backend/features/importer/`、P03 匯入彈窗 |

實際人員名單以 PM 的分工表為準。上表若與分工表不同，以分工表為準。

### 共用檔案規則

- `app/routeConfig.ts`、`backend/main.py` 的路由註冊：每人只能新增自己的那一行。
- `components/`、`auth/`、`layout/`、`app/`、`lib/constants.ts`：只有欣芮修改，其他人需要時先提出。
- `backend/core/`、`backend/db.py`、`backend/migrations/`：只有欣芮修改。
- 資料表變更只能透過 migration，並在群組公告。

## 14. 命名規範

| 類別 | 規則 | 範例 |
|---|---|---|
| 資料夾 | 小寫，多字用連字號 | `resume-detail/`、`archived/` |
| 元件檔 | PascalCase，檔名與元件同名 | `ForwardModal.tsx`、`Header.tsx` |
| 頁面入口 | 一律 `index.tsx` | `pages/resumes/index.tsx` |
| Hook | `use` 開頭，檔名與 hook 同名 | `auth/useCurrentUser.ts` |
| `app/`、`auth/` 的工具檔 | camelCase | `app/homePath.ts` |
| `lib/` 的工具檔 | 單字或小寫連字號，不以函式名命名 | `lib/format.ts`、`lib/constants.ts`、`lib/query-state.ts`（匯出 `useQueryState`，已定案保留） |
| 路由 | 小寫，多字用連字號 | `/resumes/:id`、`/admin/jobs` |
| 型別 | PascalCase | `CurrentUser`、`Role` |
| 常數 | UPPER_SNAKE_CASE | `RESUME_STATUS` |
| 後端模組 | 小寫、底線 | `features/importer/`、`dedup_service.py` |

## 15. 新增頁面的步驟

1. 在 `frontend/src/pages/<頁面名稱>/` 建立 `index.tsx`，只組裝元件。
2. 業務彈窗與表單放在 `frontend/src/features/<模組>/`。
3. 在 `app/routeConfig.ts` 的 `RouteKey` 與 `ROUTE_CONFIG` 各新增一行，設定路徑與允許的角色；需要出現在選單時加上 `menu`。
4. 在 `app/routes.tsx` 接上頁面元件，使用 `guarded(key, <Page />)`。選單與權限不需另外登記。
5. 不修改其他頁面或共用元件；需要時先提出。

## 16. 目前狀態（骨架階段）

- 已完成：版面、路由、選單、角色守門、共用元件與常數；登入與 Session（含閒置登出、登入鎖定、失效原因提示）；存取紀錄（保留兩年）；帳號管理（P06，含管理員重設密碼、解除鎖定、部門下拉選單）；SQLite schema v2 與 migration 0001–0003；前端改接 API。
- 進行中（`feature/auth`，欣芮）：P07 職缺與負責人（後端與前端）。
- 之後：轉寄收件人清單（阿圭使用 `GET /api/lookup/managers`）、履歷列表與詳情（阿崴）、首頁與轉寄（阿圭）、收信與匯入（Aiden）。
- 之後接真正 API 時，只改 `auth/authConfig.ts` 的 `AUTH_MODE` 與 `auth/authService.ts` 內部。
- 尚未做：操作紀錄查詢頁（P08）、使用者自行改密碼、密碼找回。

## 17. 登入安全、密碼與存取紀錄（MVP）

以下為企業內部後台常見做法，數字依 OWASP 建議與一般企業系統預設值訂定。

### 17.1 登入鎖定

| 項目 | 規則 |
|---|---|
| 帳號鎖定 | 同一帳號連續失敗 5 次，鎖定 15 分鐘。鎖定期間即使密碼正確也拒絕登入 |
| 解除 | 15 分鐘後自動解除；登入成功即清除失敗計數；管理員可在 P06 手動解除 |
| IP 限制 | 同一 IP 10 分鐘內登入失敗 20 次，暫停該 IP 登入，直到這 10 分鐘內的失敗次數低於 20 次。被限制的嘗試不計入失敗次數。防止大量試探帳號（包含不存在的帳號） |
| 錯誤訊息 | 帳號不存在、密碼錯誤、帳號停用，一律「帳號或密碼錯誤」。鎖定中顯示「登入失敗次數過多，請 15 分鐘後再試」（已決定：顯示，不說明密碼是否正確） |
| 紀錄 | 登入失敗、帳號鎖定、解除鎖定寫入存取紀錄 |

### 17.2 密碼

- MVP 不提供使用者自行修改密碼。
- 新增帳號或重設密碼時，系統產生隨機密碼，只顯示一次，不使用固定預設密碼。
- 例外（僅 `TL_MODE` 為 `demo` 或 `presentation`）：`@demo.local` 示範帳號使用固定密碼；這些帳號不可改密碼、停用、改名或重設（403）。啟動與每日重置時會把密碼還原為固定值。
- 密碼至少 12 碼，含英文與數字。資料庫只存 bcrypt 雜湊，任何 API 回應都不含密碼或雜湊。
- 重設密碼後，該帳號所有 Session 立即失效。
- 密碼交付方式待確認（由管理員私下告知）。

### 17.3 存取紀錄（簡易版）

- 寫入 `access_logs` 表，只能新增，不提供修改與刪除的 API。
- 各功能 API 在關鍵動作時呼叫 `core` 的 `log_access()`。
- 記錄事件：登入成功、登入失敗、帳號鎖定、登出、閒置登出、查看履歷詳情、下載附件、匯出 PDF、封存、還原、永久刪除、帳號新增、停用、重設密碼、解除鎖定。
- 只記「誰、何時、做了什麼、對象編號、來源 IP」，不記履歷內容或個資欄位。
- MVP 不做查詢頁，需要時由管理員查資料庫。
- 保留兩年。超過兩年的紀錄由系統於啟動時清除；兩年內的紀錄資料庫層禁止刪除。
- 負責人：欣芮提供寫入函式與資料表；各功能負責人在自己的 API 呼叫。

- Session 保留：已撤銷或最後活動超過 7 天的 Session 會於啟動時清除（`purge_expired_sessions`）。保留期間內仍可顯示閒置登出等提示。

### 17.4 部門、登入失效提示與轉寄清單

- **部門是固定清單**，存於 `departments` 表，`users.department_id` 與 `jobs.department_id` 為外鍵（migration 0004）。用人主管與職缺都只能從清單中選擇；停用的部門不能再指派。新增部門以新的 migration 加入，不開放一般介面新增。
- **登入失效提示**：Session 被撤銷時，後端依原因回傳錯誤碼，登入頁顯示對應文字。
  - 閒置逾時（`SESSION_IDLE_TIMEOUT`）：「閒置過久，已自動登出，請重新登入」
  - 管理員重設密碼（`SESSION_PASSWORD_RESET`）：「密碼已被重設，請使用新密碼重新登入」
  - 帳號停用（`SESSION_DISABLED`）：「此帳號已停用，請聯絡系統管理員」
  - 其他撤銷原因回到一般的「請重新登入」，不顯示額外提示。
- **轉寄收件人清單**：`GET /api/lookup/managers` 只給系統管理員與招募專員，回傳啟用中的用人主管（姓名、部門）。用人主管本身回 403。停用的主管不會出現在清單中。

## 18. 修改方式

- 修改分頁、角色、命名或分工：先在群組提出，確認後更新本文件，再改程式碼。
- 程式碼與本文件不一致時，以本文件為準，並修正程式碼或提出修訂。


## 19. 上線前檢查

以下項目在對應功能完成或部署前必須處理。標示「必須」的未完成，不得上線。

| 項目 | 何時必須完成 | 說明 |
|---|---|---|
| 永久刪除時同時刪除 `.eml` 與附件檔案 | 必須：P05 永久刪除功能完成前 | 資料庫級聯只刪列，磁碟上的檔案要另外刪除，並寫入存取紀錄 |
| 反向代理傳遞 `X-Forwarded-For`，uvicorn 信任代理 | 必須：部署到 Nginx 之前 | 否則所有使用者共用同一 IP，登入 IP 限制會互相影響。uvicorn 需加 `--proxy-headers --forwarded-allow-ips=<代理位址>` |
| 存取日誌不記錄 query string | 必須：部署之前 | 搜尋關鍵字與個資可能出現在網址中 |
| `data/app.db` 權限設為 600；磁碟與備份加密 | 必須：放入真實資料之前 | 資料庫含所有履歷 |
| 正式環境 Cookie 維持 `Secure` | 必須：部署之前 | 不設 `TL_COOKIE_SECURE=0` |
| 開發與測試不使用真實個資 | 持續 | 測試資料一律為合成資料 |
| 部門清單由 PM 確認完整 | 必須：正式使用前 | 目前只有規格書出現的「研發部」「營運部」 |
| 履歷保存期限由 PM 與法務決定 | 必須：正式使用前 | 目前只有存取紀錄有保存規則 |

## 20. 響應式版面

- **支援寬度**：筆電（1280px 起）與桌機（1920px 以上）。1024px 以上可正常操作；低於 1024px 不支援，整頁以水平捲動呈現。
- **不做手機版面**。履歷篩選、多欄表格與多欄表單不適合手機操作。
- **側邊選單**：寬度小於 1200px 時自動收合成圖示，可手動展開。
- **內容間距**：1280px 以下 24px，1440px 以上 32px，1920px 以上 40px／56px（左右）。
- **表格**：欄位多時在表格內水平捲動，不讓整頁捲動。
- **標題列**：寬度小於 1280px 時隱藏品牌副標題，保留使用者資訊與登出。
- **登入頁**：寬度小於 1024px 時品牌區塊收起。

## 21. 部門清單與資料設計

### 21.1 為什麼用外鍵，不用文字

| 比較 | 文字欄位 | 外鍵 `department_id`（採用） |
|---|---|---|
| 錯字 | 可能存入「研發部」「研發」 | 不可能，只能選清單 |
| 部門改名 | 歷史資料要逐筆改 | 只改部門表一筆 |
| 停用部門 | 要靠觸發器與文字比對 | 以 `is_active` 控制新指派 |
| 報表分組 | 文字比對，容易出錯 | 以 id 分組 |

### 21.2 部門清單與來源

| 部門 | 來源 | 狀態 |
|---|---|---|
| 研發部 | 規格書截圖（職缺與負責人、帳號） | 已確認 |
| 營運部 | 規格書截圖（門市兼職人員） | 已確認 |
| 人資部 | 訪談逐字稿（招募專員所在部門） | 已確認 |
| 業務部 | 職缺說明（業務專員） | 推論，待 PM 確認 |
| 行政部 | 職缺說明（行政專員） | 推論，待 PM 確認 |
| 財務部、法務部、總經理室 | 一般企業常見，資料中未出現 | 未加入，待 PM 決定 |

- 目前沒有可用的既有履歷：`data/emails/` 為空，履歷本身也沒有部門欄位。部門清單只能從上表的來源整理。
- 上表「待 PM 確認」的部門若不屬於公司，請停用（`is_active = 0`），不要刪除，因為既有關聯會受影響。
- 新增部門：以新的 migration 寫入 `departments`。

### 21.3 組織結構與用人主管

- **兩層**：部門（固定清單）→ 組別（可選，屬於部門）。公司沒有組別時，組別表為空，職缺與主管只指定部門。
- **人事歸屬與用人決定分開**：部門／組別決定人隸屬哪裡；**用人主管由每個職缺指定**（`jobs.hiring_manager_id`），轉寄的預設收件人是該職缺的用人主管，不從部門推測。這樣前端職缺的履歷不會因為同屬研發部而寄給後端主管。
- 組別的建立與管理尚未設計畫面，待確認（見第 23 節）。

## 22. 資料表合約（v3）

本節是資料庫的對外合約。欄位名稱、列舉值與外鍵以 `backend/schema.sql`（v3 基準）為準；文件與 schema 不一致時，以 schema 為準並修正文件。

### 22.1 共通規則

- 表名與欄位名：小寫英文，多字以底線分隔。主鍵為 `id INTEGER PRIMARY KEY`；外鍵欄位為 `<被參照的表單數>_id`（例如 `department_id`）。
- 時間：TEXT `YYYY-MM-DD HH:MM:SS`，台北時間。
- 布林：INTEGER，0 或 1，欄位以 `is_` 開頭。
- 列舉值使用規格書的中文；角色代碼為英文 `admin`、`recruiter`、`manager`。
- 停用以 `is_active` 表示。帳號不刪除；部門、組別在有關聯時不刪除，只停用。
- 結構變更只能新增 `backend/migrations/` 的檔案，編號從 0004 開始，不改 schema.sql。

### 22.2 資料表

| 表 | 用途 | 主要欄位 | 外鍵 | 規則 |
|---|---|---|---|---|
| `departments` | 部門（固定清單） | `name`（唯一）、`is_active` | — | 停用後不能再指派；既有關聯保留 |
| `teams` | 組別（可選） | `department_id`、`name`、`is_active` | `department_id` → departments | `(department_id, name)` 唯一 |
| `users` | 帳號 | `name`、`email`（唯一，不分大小寫）、`password_hash`、`role`、`department_id`、`team_id`、`is_active`、`last_login_at`、`failed_login_count`、`locked_until` | `department_id`、`team_id` | 用人主管必填部門；非主管的部門與組別為空；組別須屬於該部門；不可刪除，只能停用 |
| `sessions` | 登入 Session | `token_hash`、`user_id`、`last_seen_at`、`revoked_at`、`revoke_reason` | `user_id` | 閒置 30 分鐘失效；停用與重設密碼由觸發器撤銷 |
| `access_logs` | 存取紀錄 | `occurred_at`、`action`、`user_id`、`target_type`、`target_id`、`ip` | `user_id` | 只能新增；保留兩年 |
| `jobs` | 職缺 | `title`（唯一，1–50 字）、`department_id`、`team_id`、`recruiter_id`、`hiring_manager_id`、`is_open` | `department_id`、`team_id`、`recruiter_id`、`hiring_manager_id` | `recruiter_id` 須為啟用中的招募專員；`hiring_manager_id` 須為啟用中的用人主管；組別須屬於職缺的部門 |
| `job_aliases` | 平台職缺名稱對照 | `job_id`、`source`、`platform_title`（原文）、`normalized_title` | `job_id` → jobs（刪除職缺時一併刪除） | `(source, platform_title)` 唯一；`normalized_title` 依第 22.4 節產生 |
| `resumes` | 履歷 | `job_id`（NULL = 待指派）、`suggested_job_id`、`job_assigned_by`、`job_assigned_at`、`status`、`archived_at`、`archive_reason`、`archived_by`、`is_read`、`parse_failed`、`needs_manual_fill`、`completeness`、`source`、`platform_title`、`received_at`、`imported_by`、`imported_at`、`updated_by`、`duplicate_of`，以及規格書第 7 節的解析欄位 | `job_id`、`suggested_job_id`、`archived_by`、`updated_by`、`imported_by`、`job_assigned_by`、`duplicate_of` | 封存為獨立旗標，不改狀態；已封存不可改狀態；`job_id` 為 NULL 即待指派 |
| `emails` | 信件（應徵與追問） | `resume_id`、`kind`、`message_id`（唯一）、`subject`、`sender`、`body_text`、`body_html`、`raw_path`、`received_at` | `resume_id` | 追問信進來時履歷改回未讀 |
| `attachments` | 附件 | `email_id`、`file_name`、`file_path`、`file_size` | `email_id` | 單檔 10 MB；只能 PDF 或 DOCX；經需登入的 API 下載 |
| `notes` | 備註 | `resume_id`、`author_id`、`content`（1–500 字） | `resume_id`、`author_id` | 不可編輯、刪除 |
| `status_history` | 履歷歷程 | `resume_id`、`event`、`operator_id`、`old_status`、`new_status`、`note` | `resume_id`、`operator_id` | 由觸發器產生；`operator_id` 為 NULL 表示系統 |
| `forwards` | 轉寄紀錄 | `batch_id`、`resume_id`、`sender_id`、`recipient_id`、`subject`、`body`、`include_attachment`、`result`、`error_message` | `resume_id`、`sender_id`、`recipient_id` | 收件人必須是啟用中的用人主管；一位收件人一列 |
| `processed_messages` | 收信去重與重試 | `message_id`（主鍵）、`kind`、`resume_id`、`via`、`imported_by`、`retry_count`、`last_error` | `resume_id`、`imported_by` | 所有信件（含非應徵信）都記錄；重試最多 3 次 |
| `resume_field_edits` | 解析欄位修改紀錄（P1） | `resume_id`、`field`、`old_value`、`new_value`、`editor_id` | `resume_id`、`editor_id` | — |
| `work_experiences`、`resume_skills`、`resume_languages` | 履歷的經歷、技能、語言 | 見 schema | `resume_id` | 隨履歷刪除 |

### 22.3 列舉值

| 項目 | 值 |
|---|---|
| 角色 | `admin`（系統管理員）、`recruiter`（招募專員）、`manager`（用人主管） |
| 履歷狀態 | 待篩選、已轉寄主管、面試中、未錄取、已錄取 |
| 應徵來源 | A 人力銀行、B 人力銀行、C 打工平台、D 人才網、內推、自行投遞 |
| 封存原因 | 不符資格、已錄取、已婉拒、重複投遞、非應徵信、其他 |
| Session 撤銷原因 | 登出、閒置逾時、停用、重設密碼 |
| 履歷歷程事件 | 建立、狀態變更、封存、還原、指派 |
| 轉寄結果 | 成功、失敗 |
| 存取紀錄動作 | 見 schema（登入、登出、閒置登出、查看詳情、下載附件、匯出、封存、還原、永久刪除、指派職缺、帳號新增／編輯／停用、重設密碼、解除鎖定） |

### 22.4 職缺名稱比對（平台名稱不同時）

同一個職缺在不同來源的名稱可能不同（例如 104 的「全職-Java後端工程師｜台北」與個人信件的「Java 後端工程師」）。比對流程：

1. **正規化**（程式產生 `normalized_title`，職缺別名與履歷原文都使用同一規則）：
   - Unicode NFKC（全形轉半形）；英文轉小寫；去除前後與中間的空白。
   - 只保留「｜」或「|」之前的第一段，去掉地點與補充說明。
   - 去掉開頭的「全職」「兼職」「實習」「徵」「招募」「-」「－」。
   - 去掉括號與其中的內容（如「（台北）」）。
2. **比對順序**：
   - 同來源、原文相同 → 直接對應。
   - 不同來源、`normalized_title` 相同，且只對應到一個職缺 → 對應。
   - 其他情況（找不到，或同時對到多個職缺）→ 進待指派（見 22.5）。
3. **自行投遞**沒有平台職缺名稱，只能使用信件主旨或內文中的職缺名稱，以正規化後比對；找不到就進待指派。

### 22.5 待指派

- **條件**：依 22.4 找不到唯一職缺。`job_id` 為 NULL，`suggested_job_id` 可以放系統猜測的職缺（相似度最高者，僅供參考）。
- **不可略過**：待指派的履歷不得因找不到職缺而刪除或隱藏。
- **可見**：系統管理員與招募專員（見第 23 節）。用人主管看不到。
- **指派**：人資選擇職缺後，寫入 `job_id`、`job_assigned_by`、`job_assigned_at`，並在歷程寫入「指派」。可選擇「記住此名稱」，把原文加入 `job_aliases`，之後同名信件自動對應。
- **改派**：已對應的履歷也可以改派，會再寫一筆歷程。

### 22.6 觸發器保護（由資料庫強制）

- 職缺的招募負責人必須是啟用中的招募專員；用人主管必須是啟用中的用人主管。
- 職缺與用人主管的部門、組別必須啟用，且組別屬於職缺的部門。
- 仍負責職缺的招募專員、仍是職缺用人主管的主管，不可停用或改角色。
- 至少保留一位啟用中的系統管理員。
- 停用與重設密碼會撤銷該帳號所有 Session。
- 轉寄收件人必須是啟用中的用人主管。
- 履歷狀態轉換、封存後不可改狀態、存取紀錄不可修改或刪除（保留期內）。

## 23. 權限管理現況檢查（與目前規則比對）

| 項目 | 規則（規格與本次決定） | 目前實作 | 結果 |
|---|---|---|---|
| 帳號管理（P06） | 只有系統管理員 | 後端已實作，403 驗證 | ✓ |
| 停用帳號 | 不能停用自己；至少保留一位管理員；仍負責職缺的招募專員不可停用 | 已實作（409 與資料庫觸發器） | ✓ |
| 停用主管 | 仍是職缺用人主管的主管不可停用 | 已實作（409 `HIRING_MANAGER_HAS_JOBS`，資料庫亦擋住） | ✓（本次補上） |
| 角色與部門即時生效 | 更換負責人或角色後不需重新登入 | 每次請求都從資料庫讀取角色與範圍 | ✓ |
| 登入失效提示 | 閒置、密碼重設、停用各有提示 | 已實作 | ✓ |
| 職缺與負責人（P07） | 只有系統管理員 | API 與畫面已實作 | ✓ |
| 履歷列表與詳情 | 系統管理員全部；招募專員負責職缺；用人主管看自己是用人主管的職缺（唯讀） | 範圍過濾已實作（`core/permissions.py` 的 `resume_scope`，列表與詳情共用） | 已決定（轉寄移除後改為職缺用人主管） |
| 待指派佇列 | 人資（系統管理員、招募專員）可看與指派；用人主管看不到 | 已實作（`GET /api/pending-assignments`，`resume_visible` 規則） | ✓（與舊規格「招募看不到未分類」不同，已決定） |
| 指派職缺 | 人資（系統管理員、招募專員）可指派任何職缺；已對應的履歷可改派 | API 已實作（`POST /api/resumes/{id}/assign-job`）；已封存不可指派；可勾選記住別名 | ✓（招募專員可指派給他人負責的職缺，已決定） |
| 轉寄收件人清單 | 只列啟用中的用人主管；系統管理員與招募專員可用 | 已實作（`GET /api/lookup/managers`） | ✓ |
| 轉寄預設收件人 | 預設為職缺的用人主管 | 資料已就緒（`jobs.hiring_manager_id`），轉寄功能由阿圭實作 | 待實作（阿圭） |
| 組別管理 | 建議只有系統管理員 | 資料表與查詢清單已就緒（`GET /api/lookup/teams`），管理畫面尚未實作 | 待實作（待確認權限） |
| 部門與組別停用 | 停用後不可再指派；既有關聯保留 | 部門已實作；組別觸發器已實作 | ✓（組別畫面待做） |
| 存取紀錄查詢 | MVP 不做查詢頁 | 後端寫入已實作 | ✓ |

**結論**：三個角色的權限符合目前決定。待指派的權限已在 `resume_visible` 另設規則（因為待指派的履歷沒有職缺，無法用「負責職缺」判斷）。

### 23.1 待指派的責任分工

| 項目 | 負責人 | 說明 |
|---|---|---|
| 待指派的資料與規則（資料表、可見範圍、指派 API、別名記住與重新比對） | 欣芮 | 與職缺、別名、權限相關 |
| 待指派的畫面（佇列列表、指派彈窗） | 阿崴 | 屬於履歷列表（P03）的一部分，沿用其元件 |
| 找不到職缺的判定（信件匯入時的比對） | Aiden | 收信與解析流程 |

### 23.2 角色定位

- **系統管理員（admin）**：系統維運與主管理權限，管理帳號、部門、組別、職缺；資料範圍為全部。已知風險：系統管理員能看到全部個資，且能永久刪除。建議由人資主管擔任，或另行確認是否要把「系統維運」與「看履歷內容」分開（尚未決定）。
- **招募專員（recruiter）**：即人資招募人員（HR），負責自己的職缺，並可指派待指派履歷。資料範圍為負責職缺，不能永久刪除、不能管理帳號。
- **用人主管（manager）**：只看自己是用人主管的職缺的履歷，全部唯讀，不能指派或查看待指派。

## 24. 開發種子資料

目的：讓每位開發者用同一版資料開始，包含部門、組別、測試人員與七個職缺（對應職缺說明 J01–J07）。

- 版本：`backend/seed/dataset.py` 的 `SEED_VERSION`（目前 v1）。資料內容改動時，提升版本號並在群組公告。
- 寫入：`.venv/bin/python -m backend.seed load`。可重複執行；已存在的組別、帳號、職缺會對齊成種子內容，不會重複建立。新建立的帳號會印出初始密碼（只顯示一次）。
- 清除：`.venv/bin/python -m backend.seed clear` 只移除種子履歷（含附件），帳號、職缺與組別保留。`clear --all` 另外移除種子的職缺與組別，並停用種子帳號（帳號不可刪除，只能停用）。
- 不會被清除的情況：職缺已有履歷、組別仍被其他資料使用、帳號仍是其他職缺的負責人或用人主管。這些會列在「略過」中，不會強制刪除。
- 待確認：客服系統導入顧問的部門（目前放業務部）；業務部與行政部主管為示意帳號。

## 25. 電話規則

- 只存數字，不含符號（例如 0912345678，不是 0912-345678）。
- 手機：09 開頭，10 碼。市話：0 開頭，9–10 碼（含區碼）。
- 國外號碼暫不支援。匯入時應先移除符號與空白再寫入。
- 規則已寫入 resumes.phone 的 CHECK（backend/schema.sql，v3 交接前修訂；尚無任何環境使用舊規則）。
