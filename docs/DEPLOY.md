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

## 5. 上線前檢查清單

- [ ] HTTPS 已啟用，HTTP 會轉向 HTTPS
- [ ] uvicorn 使用 `--proxy-headers --forwarded-allow-ips=127.0.0.1`
- [ ] `TL_COOKIE_SECURE` 為 1（或未設定）
- [ ] Nginx 日誌不記錄查詢字串
- [ ] `data/app.db` 權限為 600，備份已加密
- [ ] 所有開發帳號（example.com、demo）已停用或刪除密碼；系統管理員密碼已更換
- [ ] 永久刪除會同時刪除附件與 `.eml` 檔案（履歷功能完成後確認）
- [ ] 部門清單、履歷保存期限已由 PM 確認
- [ ] 前端以 `npm run build` 產生 dist，並在正式網址實際登入測試
