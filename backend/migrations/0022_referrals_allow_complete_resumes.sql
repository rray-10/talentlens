-- 轉介來源規則改為：所有「完整」的履歷（符合或不符合）都可以轉介（A12）。
-- 履歷資料不完整（parse_failed = 1）不算履歷，不可轉介。原本的規則只允許不符合者，已放寬。
DROP TRIGGER IF EXISTS referrals_source_must_fail;

CREATE TRIGGER referrals_source_must_be_complete BEFORE INSERT ON referrals
WHEN NOT EXISTS (
    SELECT 1 FROM resumes
    WHERE id = NEW.source_resume_id AND match_result IN ('符合', '不符合') AND parse_failed = 0
)
BEGIN SELECT RAISE(ABORT, '只有完整且已判定的履歷可以轉介'); END;
