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
- [ ] 公司版 `TL_MODE` 為 `company`（或不設定）：示範帳號與示範按鈕都不會出現
- [ ] 系統管理員由伺服器本機建立（`features.accounts.seed`），密碼只顯示一次
- [ ] 部門清單、履歷保存期限已由 PM 確認
- [ ] 前端以 `npm run build` 產生 dist，並在正式網址實際登入測試
- [ ] 收信信箱已設定（`TL_MAILBOX`），`sync --dry-run` 成功，每日 09:00 排程已建立

## 7. 執行模式（TL_MODE）

同一份程式碼、同一個 Dockerfile，靠環境變數 `TL_MODE` 切換：

| `TL_MODE` | 用途 | 示範帳號 | 登入頁按鈕 | 每日重置 | 匯入／匯出 |
|---|---|---|---|---|---|
| `company`（預設） | 公司版（地端） | 無 | 無 | 404 | 開放 |
| `demo` | 公開示範版（Render，作品集） | `@demo.local`，固定密碼 | 五個示範帳號按鈕 | 可用 | 停用 |
| `presentation` | 發表版（Render，上台用） | `@demo.local`，固定密碼 | 無，手動輸入帳密 | 可用 | 停用 |

- 示範帳號（`@demo.local`）：管理員、招募專員、三位用人主管（研發、業務、行政）。固定密碼 `demo-admin2026`，不可改密碼、停用、改名、改角色（403），每次啟動與重置會還原密碼。
- `demo` 與 `presentation` 用的是**同一組帳號與密碼**，差別只在登入頁是否顯示按鈕。密碼寫在程式碼裡（`backend/features/demo/config.py`、`frontend/src/features/demo/demoAccounts.ts`），不是環境變數，要改密碼就要改程式碼並重新部署。
- 五個示範帳號看到的範圍不同：管理員與招募專員看全部履歷；三位主管各自只看自己負責的職缺。
- 示範類模式啟動時，若資料庫沒有種子資料會自動寫入；`POST /api/demo/reset` 可清空後重新寫入。
- `TL_MODE` 設成其他值時，程式啟動就會停止。

### 環境變數

| 變數 | `company`（地端） | `demo` / `presentation`（Render） |
|---|---|---|
| `TL_MODE` | `company` 或不設定 | `demo` 或 `presentation` |
| `TL_COOKIE_SECURE` | `1` | `1` |
| `TL_DEMO_RESET_TOKEN` | 不設定 | 設定為 Secret（每日重置用） |
| `TL_MAILBOX` | 設定（真實信箱） | 不設定 |
| `TL_DEV_PARSE_LOG` | 不設定 | 不設定 |

### 地端（公司版）

先建立資料夾並設定權限（資料庫含個資，只有執行的帳號可讀寫）。路徑依作業系統不同：

| 系統 | 資料夾 | 注意 |
|---|---|---|
| Mac（Docker Desktop） | `$HOME/talentlens-data` | Docker Desktop 只會分享家目錄底下的資料夾，`/srv/...` 會被拒絕（mounts denied） |
| Linux 伺服器 | `/srv/talentlens/data` | 直接在主機上建立 |

**Mac**（本機測試，埠號用 8100，因為 8000 常被開發伺服器占用）：

```bash
mkdir -p "$HOME/talentlens-data" && chmod 700 "$HOME/talentlens-data"
docker build -t talentlens .
docker run -d -p 8100:8000 -e TL_COOKIE_SECURE=0 -v "$HOME/talentlens-data:/app/data" talentlens
```

**Linux**（正式環境，前面要有 HTTPS 反向代理）：

```bash
sudo mkdir -p /srv/talentlens/data && sudo chmod 700 /srv/talentlens/data
docker build -t talentlens .
docker run -d -p 8000:8000 -e TL_COOKIE_SECURE=1 -v /srv/talentlens/data:/app/data talentlens
```

第一個管理員用同一個映像的 CLI 建立（密碼隨機、只顯示一次）。把資料夾路徑換成上面對應的那一個：

```bash
# Mac
docker run --rm -v "$HOME/talentlens-data:/app/data" talentlens python -m backend.features.accounts.seed --name 管理員 --email 信箱
# Linux
docker run --rm -v /srv/talentlens/data:/app/data talentlens python -m backend.features.accounts.seed --name 管理員 --email 信箱
```

其他人員登入後由管理員在「權限管理 → 帳號」新增。

**第一個管理員的密碼**：
- 密碼由系統隨機產生（16 字元，英文加數字），**只顯示一次**，之後無法再查看。
- 看到密碼後立即交給該管理員本人；不要寫在聊天、文件或 Notion 裡，也要清除終端機畫面紀錄。
- 忘記密碼時，在伺服器上重新產生（會讓該帳號所有登入失效）：

```bash
# Mac
docker run --rm -v "$HOME/talentlens-data:/app/data" talentlens python -m backend.features.accounts.seed reset-password --email 管理員信箱
# Linux
docker run --rm -v /srv/talentlens/data:/app/data talentlens python -m backend.features.accounts.seed reset-password --email 管理員信箱
```

這個指令只能在伺服器本機執行，遠端的使用者無法重設別人的密碼。

### Render（一個 Web Service，用 `TL_MODE` 切換）

只需要一個 Web Service。要切換示範版與發表版，改 `TL_MODE` 即可（會觸發重新部署，資料重置）。

**建立服務**

1. **New → Web Service**，連結 GitHub 倉庫 `rray-10/talentlens`。
2. **Branch**：`deploy/demo`。
3. **Language／Runtime**：選 **Docker**（不要選 Python）。
4. **Root Directory**：留空。**Dockerfile Path**：留空或填 `Dockerfile`。
5. **Region**：任選（例如 Singapore）。**Instance type**：Free。

**環境變數**（可以逐一加入，也可以用 Render 的 **Add from .env** 貼上）：

| Key | Value | 說明 |
|---|---|---|
| `TL_MODE` | `demo` | 發表時改成 `presentation` |
| `TL_COOKIE_SECURE` | `1` | 必須 |
| `TL_DEMO_RESET_TOKEN` | 用 `openssl rand -hex 32` 產生 | 設為 **Secret** |

**使用 Add from .env 的注意事項**：
- 這個檔案只存在你的電腦上（`.env` 已在 `.gitignore`），**不要提交到 GitHub**，也不要貼到聊天或文件裡。
- 只放 Render 需要的變數，不要把本機的 `TL_MAILBOX` 或其他金鑰放進去。

部署完成後，開啟 Render 給的網址，應該看到登入頁與示範按鈕（`demo`）。

**每日重置**：排程每天呼叫一次：
```bash
curl -X POST -H "X-Demo-Reset-Token: $TL_DEMO_RESET_TOKEN" https://<網址>/api/demo/reset
```
排程可以用 Render Cron Job（先確認費用），或外部 cron 服務。GitHub Actions 的 schedule 只會在預設分支（`master`）執行，不適用於 `deploy/demo`。

Render 免費方案會在閒置後休眠，檔案系統在重新部署或重啟時會清空；資料靠啟動種子與每日重置還原。

示範版的 README 與作品集說明必須寫清楚：資料皆為虛構、會定期重置、示範帳號與密碼的用途。
