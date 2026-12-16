# 履歷測試資料（種子資料的一部分）。由 backend.seed load 呼叫，所有人產生的內容相同。
# 原作：阿崴（ChengMingWei）的 dev_seed，已改為參數化：職缺、招募專員、用人主管由呼叫端提供。
# 改版（migration 0010–0015）：配對結果、流程、結案、投遞紀錄；不再產生轉寄與封存資料。
# 隨機種子固定，時間以固定基準產生，因此在不同電腦上的資料一致。
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta

from backend import db

SOURCES = ["104", "111", "小雞上工", "內推", "自行投遞", "其他（待確認）"]
WORK_TYPES = ["正職", "兼職", "實習"]
OPEN_STAGES = ["待聯繫", "已聯繫", "已安排面試"]
MANUAL_CLOSE = ["求職者婉拒", "未回覆", "其他"]
NOT_MATCHED_CLOSE = ["不符資格", "非應徵信", "其他"]
SURNAMES = "陳林黃張李王吳劉蔡楊許鄭謝郭洪"
GIVEN = ["怡君", "志豪", "雅婷", "冠宇", "佳穎", "承恩", "宗翰", "欣妤", "柏翰", "詩涵", "家豪", "品妍"]
SCHOOLS = [("國立臺灣大學", "資訊工程系"), ("國立中央大學", "資訊管理系"), ("國立臺灣科技大學", "設計系"),
           ("國立成功大學", "電機工程系"), ("輔仁大學", "大眾傳播系")]
DEGREES = ["學士", "碩士"]
# 完整性與比對用：各職缺的必要條件（與 dataset.CONDITIONS 相同），產生履歷時據此讓結果符合目標比例
KEYWORDS = {"Java 後端工程師": ["Java"], "前端工程師": ["React", "TypeScript"], "行政專員": ["Excel"]}
DEGREE_NEED = {"Java 後端工程師": "大學", "前端工程師": "大學", "系統分析師": "大學", "行政專員": "專科", "業務專員": "高中"}
YEARS_NEED = {"系統分析師": 3}
# 產生的時間範圍（展示用，含到 2026/12/18）
START = datetime(2025, 7, 1, 8, 0, 0)
END = datetime(2026, 12, 18, 18, 0, 0)
# 結果比例：符合 60%、不符合 36%、不完整 4%（以履歷的判定結果為準，產生後會列出實際數字）
MATCH_SHARE = 0.60
NOMATCH_SHARE = 0.36
# 待確認（展示人工審核）：系統分析師的年資留空，年資是必要條件，無法判定，所以結果為待確認
PENDING_COUNT = 40
PENDING_TITLE = "系統分析師"
EXPERIENCE = [(0, "1年以下"), (1, "1~2年"), (3, "3~4年"), (5, "5~10年"), (10, "10年以上")]
SKILLS = ["Java", "Spring Boot", "MySQL", "React", "TypeScript", "Figma", "Python", "Docker", "Excel", "Photoshop"]
CITIES = ["台北市", "新北市", "桃園市", "台中市", "高雄市"]
COMPANIES = ["○○科技", "△△資訊", "□□數位", "◇◇網路", "☆☆系統"]
TITLES = ["後端工程師", "前端工程師", "UI 設計師", "軟體工程師", "資深工程師"]
NOTES = ["技術背景符合，建議請主管評估", "電話聯絡未接，明天再撥", "與前一筆為同一人，從其他平台再投一次", "期望待遇偏高，需再確認"]
# 開發用附件放在 data/emails/ 底下（已在 .gitignore 排除，不會進版控）
ATTACHMENT_DIR = "emails/dev-attachments"


def _tiny_pdf(text: str) -> bytes:
    """產生一頁只有一行英數文字的最小 PDF（只供附件預覽畫面測試）。"""
    stream = f"BT /F1 24 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def _clamp(when: datetime) -> datetime:
    """展示資料不超過 END（之後的日期會看起來像未來的紀錄）。"""
    return min(when, END)


def _add_deliveries(conn, rng: random.Random, resume_id: int, row: dict, received: datetime, name: str,
                    parse_failed: bool) -> None:
    """應徵信與投遞紀錄。約 15% 的履歷會有第二次投遞（較晚、不同平台），最終版依投遞時間判定。"""
    received_text = received.strftime("%Y-%m-%d %H:%M:%S")
    sender = row["email"] or "unknown@example.com"
    body = (
        "（信件格式無法辨識）\n=?UTF-8?B?5bGl5q23?= ……"
        if parse_failed
        else f"您好，我是{name}，應徵貴公司職缺，履歷如附件。\n\n聯絡方式請見履歷，謝謝。"
    )
    first_applied = (received - timedelta(minutes=7)).strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.execute(
        "INSERT INTO emails (resume_id, kind, message_id, subject, sender, body_text, received_at, is_read)"
        " VALUES (?, '應徵', ?, ?, ?, ?, ?, 1)",
        (resume_id, f"<dev-{resume_id}@example.com>", f"應徵－{name}", sender, body, received_text),
    )
    email_id = cur.lastrowid
    conn.execute(
        "INSERT INTO resume_deliveries (resume_id, email_id, platform, applied_at, received_at) VALUES (?, ?, ?, ?, ?)",
        (resume_id, email_id, row["source"], first_applied, received_text),
    )
    latest_applied = first_applied
    if not parse_failed and rng.random() < 0.15:
        later = received + timedelta(days=2)
        later_text = later.strftime("%Y-%m-%d %H:%M:%S")
        other = rng.choice([p for p in SOURCES if p != row["source"]])
        cur = conn.execute(
            "INSERT INTO emails (resume_id, kind, message_id, subject, sender, body_text, received_at, is_read)"
            " VALUES (?, '應徵', ?, ?, ?, ?, ?, 0)",
            (resume_id, f"<dev-{resume_id}-2@example.com>", f"應徵－{name}（再次投遞）", sender,
             f"您好，這是我在{other}重新投遞的履歷，內容與先前相同。", later_text),
        )
        later_applied = (later - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "INSERT INTO resume_deliveries (resume_id, email_id, platform, applied_at, received_at) VALUES (?, ?, ?, ?, ?)",
            (resume_id, cur.lastrowid, other, later_applied, later_text),
        )
        latest_applied = later_applied
    conn.execute("UPDATE resumes SET applied_at = ? WHERE id = ?", (latest_applied, resume_id))


def _add_details(conn, rng: random.Random, resume_id: int, row: dict, received: datetime, parse_failed: bool, author_id: int) -> None:
    """P04 詳情用的內容：解析欄位、工作經歷、語文、原始信件與追問、附件、備註。"""
    name = row["name"] or "應徵者"
    if not parse_failed:
        conn.execute(
            """UPDATE resumes SET phone = ?, residence = ?, employment_status = ?,
                   expected_salary = ?, available_date = ?, desired_location = ?, contact_time = ?,
                   graduation_year = ?, platform_title = ?, platform_code = ?,
                   driving_license = ?, links = ?, cover_letter = ?, autobiography = ?
               WHERE id = ?""",
            (
                f"09{rng.randint(10000000, 99999999)}",
                rng.choice(CITIES),
                rng.choice(["仍在職", "待業中"]),
                rng.choice(["面議", "月薪 50,000 元以上", "月薪 65,000 元以上"]),
                rng.choice(["一個月內", "兩週內", "隨時"]),
                rng.choice(CITIES),
                "平日 18:00 後",
                rng.randint(2010, 2024),
                "全職-" + rng.choice(TITLES) + "｜" + rng.choice(CITIES),
                f"{row['source'][:1]}-{rng.randint(1000000, 9999999)}",
                rng.choice([None, "普通小型車"]),
                rng.choice([None, f"github.com/dev{resume_id}", f"https://portfolio.example.com/{resume_id}"]),
                "您好，我對貴公司的職缺很有興趣，具備相關經驗，希望有機會面談。",
                "我畢業後投入軟體開發。\n曾參與多個專案，負責需求分析與實作。\n喜歡與團隊合作解決問題。\n"
                "近年專注在系統效能與可維護性。\n期望能在貴公司持續成長。",
                resume_id,
            ),
        )
        for index in range(rng.randint(1, 3)):
            current = index == 0 and rng.random() < 0.6
            start_year = 2024 - index * 3
            conn.execute(
                "INSERT INTO work_experiences (resume_id, company, title, start_month, end_month, is_current,"
                " industry, company_size, description) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    resume_id, rng.choice(COMPANIES), rng.choice(TITLES), f"{start_year - 2}-03",
                    None if current else f"{start_year}-02", int(current), "軟體及網路相關業",
                    rng.choice(["30~100人", "100~500人", "500人以上"]), "負責系統開發與維護。",
                ),
            )
        conn.execute(
            "INSERT INTO resume_languages (resume_id, language, listening, speaking, reading, writing)"
            " VALUES (?, '英文', '中等', '中等', '精通', '中等')",
            (resume_id,),
        )

    _add_deliveries(conn, rng, resume_id, row, received, name, parse_failed)
    email_row = conn.execute(
        "SELECT id FROM emails WHERE resume_id = ? AND kind = '應徵' ORDER BY id LIMIT 1", (resume_id,)
    ).fetchone()
    email_id = email_row["id"]
    if not parse_failed and rng.random() < 0.25:
        file_name = f"{name}_履歷.pdf"
        relative = f"{ATTACHMENT_DIR}/resume-{resume_id}.pdf"
        target = db.ROOT / "data" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_tiny_pdf(f"Dev resume #{resume_id}"))
        conn.execute(
            "INSERT INTO attachments (email_id, file_name, file_path, mime_type, file_size) VALUES (?,?,?,?,?)",
            (email_id, file_name, relative, "application/pdf", target.stat().st_size),
        )
    if rng.random() < 0.15:
        # 追問信：觸發器會把履歷改回未讀；追問不算投遞
        conn.execute(
            "INSERT INTO emails (resume_id, kind, message_id, subject, sender, body_text, received_at)"
            " VALUES (?, '追問', ?, ?, ?, ?, ?)",
            (resume_id, f"<dev-{resume_id}-re@example.com>", f"Re: 應徵－{name}", row["email"] or "unknown@example.com",
             "您好，想詢問目前的審核進度，謝謝。", (received + timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")),
        )
    if not parse_failed and rng.random() < 0.3:
        conn.execute(
            "INSERT INTO notes (resume_id, author_id, content, created_at) VALUES (?, ?, ?, ?)",
            (resume_id, author_id, rng.choice(NOTES), (received + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S")),
        )


def _snapshot_older_versions(conn, resume_id: int) -> None:
    """有兩次投遞時，較早的那次保存內容快照（與匯入時的做法相同），供版本比對。"""
    deliveries = conn.execute(
        "SELECT id FROM resume_deliveries WHERE resume_id = ? ORDER BY COALESCE(applied_at, received_at) DESC, id DESC",
        (resume_id,),
    ).fetchall()
    if len(deliveries) < 2:
        return
    content = conn.execute(
        "SELECT name, email, school, major, degree, experience_range, source, platform_title FROM resumes WHERE id = ?",
        (resume_id,),
    ).fetchone()
    snapshot = json.dumps(dict(content), ensure_ascii=False)
    for older in deliveries[1:]:
        conn.execute("UPDATE resume_deliveries SET parsed_snapshot = ? WHERE id = ?", (snapshot, older["id"]))


def _outcomes(rng: random.Random, count: int) -> list[str]:
    """依比例精確分配目標結果（不是逐筆抽籤），再隨機打亂順序。待確認從符合中扣除。"""
    incomplete = round(count * (1 - MATCH_SHARE - NOMATCH_SHARE))
    nomatch = round(count * NOMATCH_SHARE)
    pending = PENDING_COUNT
    match = count - incomplete - nomatch - pending
    outcomes = ["incomplete"] * incomplete + ["nomatch"] * nomatch + ["pending"] * pending + ["match"] * match
    rng.shuffle(outcomes)
    return outcomes


def _plan(rng: random.Random, jobs: list, outcome: str) -> dict:
    """決定一筆履歷的必要條件的值，讓配對引擎判定為目標結果（符合／不符合）。不完整者只回傳結果。"""
    if outcome == "incomplete":
        return {"outcome": "incomplete"}
    if outcome == "pending":
        job = next((j for j in jobs if j.get("title") == PENDING_TITLE), jobs[0])
        skills = list(KEYWORDS.get(job.get("title", ""), [])) + rng.sample(SKILLS, 2)
        return {"outcome": "pending", "job": job, "degree": rng.choice(DEGREES), "skills": skills[:3], "years": (None, None)}
    # 不符合：業務專員的條件（高中以上）幾乎都會符合，改選其他職缺
    pool = [j for j in jobs if outcome == "match" or j.get("title") != "業務專員"]
    job = rng.choice(pool)
    title = job.get("title", "")
    keywords = KEYWORDS.get(title, [])
    degree_need = DEGREE_NEED.get(title)
    years_need = YEARS_NEED.get(title)
    breaks = []
    if outcome == "nomatch":
        if degree_need:
            breaks.append("degree")
        if keywords:
            breaks.append("skill")
        if years_need:
            breaks.append("years")
        # 沒有必要條件可以改變的職缺（例如測試用的職缺）：只能產生符合
        if not breaks:
            outcome = "match"
        else:
            breaks = [rng.choice(breaks)]
    degree = rng.choice(DEGREES)
    if degree_need and "degree" in breaks:
        degree = "高中職"
    skill_pool = [x for x in SKILLS if x not in keywords] if "skill" in breaks else SKILLS
    skills = list(keywords) if "skill" not in breaks and keywords else []
    skills += rng.sample([x for x in skill_pool if x not in skills], 3 - len(skills))
    if years_need is not None:
        years = (0, "1年以下") if "years" in breaks else rng.choice([(3, "3~4年"), (5, "5~10年")])
    else:
        years = rng.choice(EXPERIENCE[1:])
    return {"outcome": outcome, "job": job, "degree": degree, "skills": skills, "years": years}


def add_resumes(
    conn,
    count: int,
    *,
    jobs: list,
    recruiter_id: int,
    seed: int = 42,
    now: datetime = END,
) -> int:
    """寫入 count 筆履歷。jobs 為 [{"id", "title", "manager_id"}, ...]。回傳寫入筆數。
    收件時間平均分布在 START 到 now 之間；結果比例由 _plan 控制（真正的判定仍由配對引擎決定）。"""
    rng = random.Random(seed)
    written = 0
    span = int((min(now, END) - START).total_seconds())
    outcomes = _outcomes(rng, count)
    for i in range(count):
        written += 1
        plan = _plan(rng, jobs, outcomes[i])
        received = START + timedelta(seconds=rng.randint(0, span))
        source = rng.choice(SOURCES)
        parse_failed = plan["outcome"] == "incomplete"
        job_id = None if parse_failed else plan["job"]["id"]
        school, major = rng.choice(SCHOOLS)
        exp_min, exp_range = (0, None) if parse_failed else plan["years"]
        # 解析失敗指履歷內容讀不出來（附件、正文欄位），信件主旨與寄件人仍有姓名與信箱，所以姓名不留空
        name = rng.choice(SURNAMES) + rng.choice(GIVEN)
        row = {
            "job_id": job_id,
            "origin": "應徵",
            "match_result": "待確認",
            "parse_failed": int(parse_failed),
            "needs_manual_fill": int(source == "自行投遞" and not parse_failed),
            "completeness": None if parse_failed else ("部分" if source in ("小雞上工", "其他（待確認）") else "完整"),
            "is_read": int(rng.random() < 0.6),
            "received_at": received.strftime("%Y-%m-%d %H:%M:%S"),
            "source": source,
            "referrer": f"{rng.choice(SURNAMES)}{rng.choice(GIVEN)}（{rng.choice(['研發部', '營運部'])}）" if source == "內推" else None,
            "name": name,
            "email": f"dev{i + 1}@example.com",  # 解析失敗也保留寄件人信箱（真實信件一定有寄件人）
            "school": None if parse_failed else school,
            "major": None if parse_failed else major,
            "degree": None if parse_failed else plan["degree"],
            "work_type": rng.choice(WORK_TYPES),
            "experience_range": exp_range,
        }
        row["experience_min_years"] = exp_min if exp_range else None
        cols = ", ".join(row)
        cur = conn.execute(f"INSERT INTO resumes ({cols}) VALUES ({', '.join('?' for _ in row)})", list(row.values()))
        resume_id = cur.lastrowid
        # 歷程的時間與收件時間一致（觸發器預設為寫入當下），才會落在正確的週
        conn.execute("UPDATE status_history SET changed_at = ? WHERE resume_id = ?", (row["received_at"], resume_id))
        _add_details(conn, rng, resume_id, row, received, parse_failed, recruiter_id)
        _snapshot_older_versions(conn, resume_id)
        if not parse_failed:
            conn.executemany(
                "INSERT INTO resume_skills (resume_id, skill) VALUES (?, ?)",
                [(resume_id, s) for s in plan["skills"]],
            )
    return written


def advance_flows(conn, seed: int = 42) -> dict[str, int]:
    """依判定結果推進流程（種子資料用）：符合者進入待聯繫後往前推進或結案；不符合者部分結案。
    所有時間依收件時間推算，寫入歷程（手動），結果每次執行都相同。"""
    rng = random.Random(seed + 7)
    counts = {"流程推進": 0, "結案": 0}
    rows = conn.execute(
        "SELECT id, received_at, match_result, stage, job_id FROM resumes"
        " WHERE closed_at IS NULL AND match_result IN ('符合', '不符合') ORDER BY id"
    ).fetchall()
    recruiter = conn.execute("SELECT id FROM users WHERE role = 'recruiter' ORDER BY id LIMIT 1").fetchone()[0]
    for row in rows:
        received = datetime.strptime(row["received_at"], "%Y-%m-%d %H:%M:%S")
        if row["match_result"] == "不符合":
            if rng.random() < 0.4:
                _close(conn, row["id"], rng.choice(NOT_MATCHED_CLOSE), received + timedelta(days=2), recruiter, "不符合", None)
                counts["結案"] += 1
            continue
        # 符合：判定引擎已放入「待聯繫」，這裡補上歷程並推進
        _history(conn, row["id"], "流程變更", None, "待聯繫", received + timedelta(hours=1), recruiter)
        target = rng.choices(OPEN_STAGES + ["錄取", "未錄取"], [30, 20, 20, 15, 15])[0]
        if target == "待聯繫":
            if rng.random() < 0.1:
                _close(conn, row["id"], rng.choice(MANUAL_CLOSE), received + timedelta(days=2), recruiter, "符合", "待聯繫")
                counts["結案"] += 1
            continue
        if target in OPEN_STAGES:
            conn.execute("UPDATE resumes SET stage = ?, updated_by = ? WHERE id = ?", (target, recruiter, row["id"]))
            _history(conn, row["id"], "流程變更", "待聯繫", target, received + timedelta(days=1), recruiter)
            counts["流程推進"] += 1
            if rng.random() < 0.1:
                _close(conn, row["id"], rng.choice(MANUAL_CLOSE), received + timedelta(days=3), recruiter, "符合", target)
                counts["結案"] += 1
            continue
        # 錄取／未錄取：先到已安排面試，再結案
        _history(conn, row["id"], "流程變更", "待聯繫", "已安排面試", received + timedelta(days=1), recruiter)
        closed_at = _clamp(received + timedelta(days=3))
        reason = "已錄取" if target == "錄取" else "未錄取"
        conn.execute(
            "UPDATE resumes SET stage = ?, closed_at = ?, close_reason = ?, closed_by = ?, updated_by = ?,"
            " pre_close_match_result = '符合', pre_close_stage = '已安排面試' WHERE id = ?",
            (target, closed_at.strftime("%Y-%m-%d %H:%M:%S"), reason, recruiter, recruiter, row["id"]),
        )
        _history(conn, row["id"], "流程變更", "已安排面試", target, closed_at, recruiter)
        _history(conn, row["id"], "結案", None, reason, closed_at, recruiter)
        counts["流程推進"] += 1
        counts["結案"] += 1
    return counts


def _history(conn, resume_id: int, event: str, old, new, when: datetime, operator: int) -> None:
    when = _clamp(when)
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, changed_at)"
        " VALUES (?, ?, '手動', ?, ?, ?, ?)",
        (resume_id, event, operator, old, new, when.strftime("%Y-%m-%d %H:%M:%S")),
    )


def _close(conn, resume_id: int, reason: str, when: datetime, operator: int, match: str, stage) -> None:
    when = _clamp(when)
    conn.execute(
        "UPDATE resumes SET closed_at = ?, close_reason = ?, closed_by = ?, updated_by = ?,"
        " pre_close_match_result = ?, pre_close_stage = ? WHERE id = ?",
        (when.strftime("%Y-%m-%d %H:%M:%S"), reason, operator, operator, match, stage, resume_id),
    )
    _history(conn, resume_id, "結案", None, reason, when, operator)
