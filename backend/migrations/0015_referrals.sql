-- 0015：轉介與聯繫紀錄（ARCHITECTURE.md 第 9、22 節，改版後）
--
-- 只有「不符合」的履歷可以轉介（資料庫強制）；轉介目標不得是原職缺。
-- 狀態：未回覆、求職者婉拒、求職者同意。只有「求職者同意」才能轉介成立（converted_resume_id 有值）。
-- 轉介成立時：原履歷改為已結案（已轉介），目標職缺新增一筆 origin = 轉介 的履歷（由服務層建立）。
-- referral_contacts：每次聯繫一列，同一轉介可多次記錄。

CREATE TABLE referrals (
    id                  INTEGER PRIMARY KEY,
    source_resume_id    INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
    target_job_id       INTEGER NOT NULL REFERENCES jobs(id),
    status              TEXT NOT NULL DEFAULT '未回覆'
                        CHECK (status IN ('未回覆','求職者婉拒','求職者同意')),
    converted_resume_id INTEGER UNIQUE REFERENCES resumes(id),
    converted_at        TEXT,
    created_by          INTEGER NOT NULL REFERENCES users(id),
    created_at          TEXT NOT NULL DEFAULT (datetime('now','+8 hours')),
    UNIQUE (source_resume_id, target_job_id),
    CHECK ((converted_resume_id IS NULL) = (converted_at IS NULL)),
    CHECK (converted_resume_id IS NULL OR status = '求職者同意')
);

CREATE TRIGGER referrals_source_must_fail BEFORE INSERT ON referrals
WHEN NOT EXISTS (SELECT 1 FROM resumes WHERE id = NEW.source_resume_id AND match_result = '不符合')
BEGIN SELECT RAISE(ABORT, '只有不符合的履歷可以轉介'); END;

CREATE TRIGGER referrals_target_not_source BEFORE INSERT ON referrals
WHEN NEW.target_job_id = (SELECT job_id FROM resumes WHERE id = NEW.source_resume_id)
BEGIN SELECT RAISE(ABORT, '轉介目標不可是原職缺'); END;

CREATE TABLE referral_contacts (
    id           INTEGER PRIMARY KEY,
    referral_id  INTEGER NOT NULL REFERENCES referrals(id) ON DELETE CASCADE,
    channel      TEXT NOT NULL CHECK (channel IN ('電話','Email','其他')),
    contacted_at TEXT NOT NULL,
    result       TEXT NOT NULL CHECK (result IN ('求職者同意','求職者婉拒','未回覆')),
    note         TEXT CHECK (note IS NULL OR length(note) <= 500),
    contacted_by INTEGER NOT NULL REFERENCES users(id),
    created_at   TEXT NOT NULL DEFAULT (datetime('now','+8 hours'))
);
CREATE INDEX idx_referral_contacts_referral ON referral_contacts (referral_id, contacted_at);
