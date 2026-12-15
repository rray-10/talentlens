-- 0014：投遞紀錄、條件判定、提醒標籤（ARCHITECTURE.md 第 9、22 節，改版後）
--
-- resume_deliveries：同一人、同一職缺的每一次投遞。一封應徵信對應一次投遞。
--   履歷內容以「最終版」為準（依投遞時間判定，不寫死為最後一次）；其他版本只供瀏覽比對，不覆蓋最終版。
--   parsed_snapshot：該次投遞的解析結果（JSON），供版本比對。最終版的內容仍以 resumes 為準。
-- resume_match_results：每個必要或加分條件一列，含判定理由與引用履歷段落（evidence）。
--   人工審核寫入同一列，is_manual = 1 並記錄審核人與時間。
-- resume_reminders：提醒標籤（通勤、到職日、期望薪資、年資不一致），不扣分、不淘汰、不用於排序；薪資單位不同時標示待確認。

CREATE TABLE resume_deliveries (
    id              INTEGER PRIMARY KEY,
    resume_id       INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    email_id        INTEGER NOT NULL UNIQUE REFERENCES emails(id) ON DELETE CASCADE,
    platform        TEXT NOT NULL CHECK (platform IN ('104','111','小雞上工','內推','自行投遞','其他（待確認）')),
    applied_at      TEXT,                                  -- 投遞時間（平台提供；無法取得時為 NULL）
    received_at     TEXT NOT NULL,                         -- 收信時間
    parsed_snapshot TEXT                                   -- JSON，見檔頭
);
CREATE INDEX idx_deliveries_resume ON resume_deliveries (resume_id, applied_at);

-- 既有應徵信回填為投遞紀錄（追問信不算投遞）
INSERT INTO resume_deliveries (resume_id, email_id, platform, applied_at, received_at)
SELECT e.resume_id, e.id,
       COALESCE(r.source, '其他（待確認）'),
       r.applied_at,
       e.received_at
FROM emails e
JOIN resumes r ON r.id = e.resume_id
WHERE e.kind = '應徵';

CREATE TABLE resume_match_results (
    id            INTEGER PRIMARY KEY,
    resume_id     INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    condition_id  INTEGER NOT NULL REFERENCES job_conditions(id),
    verdict       TEXT NOT NULL CHECK (verdict IN ('符合','不符合','待確認')),
    reason        TEXT NOT NULL,
    evidence      TEXT,                                    -- 引用的履歷段落
    is_manual     INTEGER NOT NULL DEFAULT 0 CHECK (is_manual IN (0,1)),
    reviewed_by   INTEGER REFERENCES users(id),
    reviewed_at   TEXT,
    rule_version  INTEGER NOT NULL DEFAULT 1 CHECK (rule_version >= 1),
    evaluated_at  TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    UNIQUE (resume_id, condition_id),
    CHECK ((is_manual = 1) = (reviewed_by IS NOT NULL)),
    CHECK ((is_manual = 1) = (reviewed_at IS NOT NULL))
);

CREATE TABLE resume_reminders (
    id        INTEGER PRIMARY KEY,
    resume_id INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    kind      TEXT NOT NULL CHECK (kind IN ('通勤','到職日','期望薪資','薪資單位不同','年資不一致')),
    detail    TEXT NOT NULL,
    evidence  TEXT,
    UNIQUE (resume_id, kind)
);
