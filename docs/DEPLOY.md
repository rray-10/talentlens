# 部署說明（正式環境）

對應 docs/ARCHITECTURE.md 第 19 節「上線前檢查」。這份文件是部署時的操作依據，變更設定請同步更新。

## 架構

```
使用者瀏覽器 ──HTTPS──> Nginx（同一網域）
                          ├─ /        → frontend/dist（前端靜態檔）
                          └─ /api/    → 127.0.0.1:8000（uvicorn，FastAPI）──> data/app.db
```

後端只監聽 127.0.0.1，不對外開放 8000 埠。

## 1. 後端（uvicorn）

```bash
TL_COOKIE_SECURE=1 .venv/bin/uvicorn backend.main:app \
  --host 127.0.0.1 --port 8000 \
  --proxy-headers --forwarded-allow-ips=127.0.0.1 \
  --no-server-header
```

- `TL_COOKIE_SECURE=1`：Session Cookie 只經由 HTTPS 送出（預設即為 1，請勿設為 0）。
- `--proxy-headers --forwarded-allow-ips=127.0.0.1`：只信任來自本機 Nginx 的 `X-Forwarded-For`。若不設定，所有使用者會被視為同一個 IP，登入 IP 限制會互相影響。
- 不加 `--reload`。

## 2. Nginx

```nginx
server {
    listen 443 ssl;
    server_name hr.example.com;              # 換成實際網域
    ssl_certificate     /etc/ssl/certs/hr.pem;
    ssl_certificate_key /etc/ssl/private/hr.key;

    root /opt/talentlens/frontend/dist;      # npm run build 的產物
    index index.html;

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        client_max_body_size 60m;            # 配合 .eml 匯入上限（待 Aiden 確認）
    }

    location / {
        try_files $uri /index.html;          # 直接開啟 /resumes/1024 等網址時回到前端
    }
}

server {
    listen 80;
    server_name hr.example.com;
    return 301 https://$host$request_uri;
}
```

## 3. 日誌

- 後端已設定：uvicorn 的存取日誌不記錄網址中的查詢字串（搜尋關鍵字與個資不會進入日誌）。
- Nginx 的存取日誌預設會記錄完整網址。請在 `http {}` 區塊設定不記錄查詢字串，或關閉該站台的 access_log：

```nginx
map $request_uri $loggable_uri {
    ~^(?<path>[^?]*) $path;
}
log_format no_query '$remote_addr - [$time_local] "$request_method $loggable_uri $server_protocol" $status';
access_log /var/log/nginx/talentlens.access.log no_query;
```

## 4. 資料庫檔案

- 新建立的 `data/app.db` 權限自動設為 600（只有執行服務的帳號可讀寫）。
- 既有的檔案請手動確認：`chmod 600 data/app.db`。
- 備份必須加密，且備份檔的權限同樣為 600。
- 資料目錄 `data/` 與 `data/emails/` 不進版控（已在 .gitignore）。

## 5. 收信信箱與每日同步

P03「同步信件」按鈕與每日排程使用同一個流程（`backend/features/importer/sync.py`）：抓最近 3 天收到的信，已處理過的信以 Message-ID 去重，不會重複建立履歷。只讀取信件，不標記已讀、不搬移。

**信箱設定**（寫在專案根目錄的 `.env`，不進版控）：

| 設定 | 說明 |
|---|---|
| `TL_MAILBOX` | `local`（本機資料夾，開發與示範用）或 `graph`（Outlook／Microsoft 365）。未設定時按鈕會顯示「尚未設定收信信箱」 |
| `TL_MAILBOX_DIR` | `local` 用，預設 `data/mailbox`；把 `.eml` 放進去就等於收到信 |
| `TL_GRAPH_TENANT_ID`、`TL_GRAPH_CLIENT_ID`、`TL_GRAPH_CLIENT_SECRET` | `graph` 用，由公司 IT 在 Microsoft Entra ID 註冊應用程式後提供（應用程式權限 `Mail.Read`，需管理員同意；建議以 Application Access Policy 限制只能讀招募信箱） |
| `TL_GRAPH_MAILBOX` | `graph` 用，招募信箱地址 |

> Outlook（Graph）的連線尚未以真實信箱驗證。拿到授權後，先執行 `.venv/bin/python -m backend.features.importer.sync --dry-run`，確認能列出信件再啟用排程。

**每日 09:00 排程**（cron，台北時間）：

```cron
CRON_TZ=Asia/Taipei
0 9 * * * cd /srv/talentlens && .venv/bin/python -m backend.features.importer.sync >> logs/mailbox-sync.log 2>&1
```

- 路徑換成實際部署目錄；`logs/` 需先建立。日誌只記數量與錯誤原因，不記主旨或寄件人。
- 同一時間只會有一個同步：排程執行時有人按「同步信件」，會顯示「正在同步信件，請稍後再試」。
- 單次最多處理 100 封新信，超過的部分下次同步繼續；要補抓較早的信可加 `--days 14`。

## 6. 上線前檢查清單

- [ ] HTTPS 已啟用，HTTP 會轉向 HTTPS
- [ ] uvicorn 使用 `--proxy-headers --forwarded-allow-ips=127.0.0.1`
- [ ] `TL_COOKIE_SECURE` 為 1（或未設定）
- [ ] Nginx 日誌不記錄查詢字串
- [ ] `data/app.db` 權限為 600，備份已加密
- [ ] 地端版**不設定** `TL_DEMO_MODE`（示範帳號與示範按鈕都不會出現）
- [ ] 系統管理員由伺服器本機建立（`features.accounts.seed`），密碼只顯示一次
- [ ] 永久刪除會同時刪除附件與 `.eml` 檔案（履歷功能完成後確認）
- [ ] 部門清單、履歷保存期限已由 PM 確認
- [ ] 前端以 `npm run build` 產生 dist，並在正式網址實際登入測試
- [ ] 收信信箱已設定（`TL_MAILBOX`），`sync --dry-run` 成功，每日 09:00 排程已建立

## 7. 示範版（公開，Render）與地端版的分流

同一份程式碼與同一個 Dockerfile，只靠環境變數區分：

| 環境變數 | 示範版（Render） | 地端版（企業） |
|---|---|---|
| `TL_DEMO_MODE` | `1` | 不設定 |
| `TL_DEMO_RESET_TOKEN` | 設定（Secret），給每日重置用 | 不設定 |
| `TL_COOKIE_SECURE` | `1` | `1`（http 測試才設 `0`） |
| `TL_MAILBOX` | 不設定 | 設定 |
| `TL_DEV_PARSE_LOG` | 不設定 | 不設定 |

- 示範模式：啟動時若沒有種子資料會自動寫入；示範帳號（`@demo.local`）固定密碼、不可修改；匯入與匯出停用；登入頁顯示示範按鈕。
- 每日重置：`POST /api/demo/reset`，標頭 `X-Demo-Reset-Token: <TL_DEMO_RESET_TOKEN>`，清空履歷、歷史、職缺後重新寫入種子資料。排程可用 GitHub Actions 或 Render Cron Job 每日呼叫。
- 地端版的 Docker 執行方式：`docker run -p 8000:8000 -v <資料夾>:/app/data --env-file .env <映像>`，資料留在該資料夾。
