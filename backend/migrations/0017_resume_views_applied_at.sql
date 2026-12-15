-- 0017：列表視圖加入投遞時間（applied_at）。列表只顯示「投遞日期」（有投遞時間者用投遞時間，否則用收信時間），
--       篩選與排序都以此為準。只重建視圖，不改資料表。

DROP VIEW IF EXISTS v_pending_assignment;
DROP VIEW IF EXISTS v_resume_list;
DROP VIEW IF EXISTS v_resume_base;

CREATE VIEW v_resume_base AS
SELECT r.id, r.received_at, r.applied_at, r.name, r.email, r.job_id,
       COALESCE(j.title, '待指派') AS job_title,
       j.department_id, j.hiring_manager_id,
       r.suggested_job_id, r.source, r.origin, r.referred_from_id,
       r.school, r.major, r.degree, r.experience_range, r.experience_min_years,
       r.match_result, r.stage, r.closed_at, r.close_reason,
       j.recruiter_id, u.name AS recruiter,
       r.completeness, r.parse_failed, r.needs_manual_fill, r.is_read,
       (SELECT group_concat(s.skill, ' ') FROM resume_skills s WHERE s.resume_id = r.id) AS skills
FROM resumes r
LEFT JOIN jobs  j ON j.id = r.job_id
LEFT JOIN users u ON u.id = j.recruiter_id;

CREATE VIEW v_resume_list AS
SELECT * FROM v_resume_base WHERE closed_at IS NULL;

CREATE VIEW v_pending_assignment AS
SELECT * FROM v_resume_base WHERE closed_at IS NULL AND job_id IS NULL;
