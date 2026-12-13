-- 0012：平台職缺名稱對照的來源改為 104／111／小雞上工／其他（待確認）（對應 resumes 的來源，見 0011）
-- CHECK 只能重建資料表。舊來源依對應表轉換；若轉換後 (source, platform_title) 重複，整批會失敗並回滾，需人工處理。

CREATE TABLE job_aliases_new (
    id               INTEGER PRIMARY KEY,
    job_id           INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    source           TEXT NOT NULL CHECK (source IN ('104','111','小雞上工','內推','自行投遞','其他（待確認）')),
    platform_title   TEXT NOT NULL CHECK (platform_title = trim(platform_title) AND platform_title <> ''),
    normalized_title TEXT NOT NULL,
    UNIQUE (source, platform_title)
);

INSERT INTO job_aliases_new (id, job_id, source, platform_title, normalized_title)
SELECT id, job_id,
       CASE source
            WHEN 'A 人力銀行' THEN '104'
            WHEN 'B 人力銀行' THEN '111'
            WHEN 'C 打工平台' THEN '小雞上工'
            WHEN '內推' THEN '內推'
            WHEN '自行投遞' THEN '自行投遞'
            ELSE '其他（待確認）'
       END,
       platform_title, normalized_title
FROM job_aliases;

DROP TABLE job_aliases;
ALTER TABLE job_aliases_new RENAME TO job_aliases;
CREATE INDEX idx_job_aliases_norm ON job_aliases (normalized_title);
