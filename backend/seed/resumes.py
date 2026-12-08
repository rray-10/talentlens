# 履歷測試資料（種子資料的一部分）。由 backend.seed load 呼叫，所有人產生的內容相同。
# 原作：阿崴（ChengMingWei）的 dev_seed，已改為參數化：職缺、招募專員、用人主管由呼叫端提供。
# 隨機種子固定，時間以固定基準產生，因此在不同電腦上的資料一致。
from __future__ import annotations

import random
from datetime import datetime, timedelta

from backend import db

SOURCES = ["A 人力銀行", "B 人力銀行", "C 打工平台", "D 人才網", "內推", "自行投遞"]
SURNAMES = "陳林黃張李王吳劉蔡楊許鄭謝郭洪"
GIVEN = ["怡君", "志豪", "雅婷", "冠宇", "佳穎", "承恩", "宗翰", "欣妤", "柏翰", "詩涵", "家豪", "品妍"]
SCHOOLS = [("國立臺灣大學", "資訊工程系"), ("國立中央大學", "資訊管理系"), ("國立臺灣科技大學", "設計系"),
           ("國立成功大學", "電機工程系"), ("輔仁大學", "大眾傳播系")]
DEGREES = ["學士", "碩士"]
EXPERIENCE = [(0, "1年以下"), (1, "1~2年"), (3, "3~4年"), (5, "5~10年"), (10, "10年以上")]
SKILLS = ["Java", "Spring Boot", "MySQL", "React", "TypeScript", "Figma", "Python", "Docker"]
CITIES = ["台北市", "新北市", "桃園市", "台中市", "高雄市"]
COMPANIES = ["○○科技", "△△資訊", "□□數位", "◇◇網路", "☆☆系統"]
TITLES = ["後端工程師", "前端工程師", "UI 設計師", "軟體工程師", "資深工程師"]
NOTES = ["技術背景符合，建議轉寄主管評估", "電話聯絡未接，明天再撥", "與前一筆為同一人，從其他平台再投一次", "期望待遇偏高，需再確認"]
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


def _add_details(conn, rng: random.Random, resume_id: int, row: dict, received: datetime, parse_failed: bool, author_id: int) -> None:
    """P04 詳情用的內容：解析欄位、工作經歷、語文、原始信件與追問、附件、備註。"""
    received_text = received.strftime("%Y-%m-%d %H:%M:%S")
    name = row["name"] or "應徵者"
    if not parse_failed:
        conn.execute(
            """UPDATE resumes SET phone = ?, residence = ?, employment_status = ?, work_type = ?,
                   expected_salary = ?, available_date = ?, desired_location = ?, contact_time = ?,
                   graduation_year = ?, platform_title = ?, applied_at = ?, platform_code = ?,
                   driving_license = ?, links = ?, cover_letter = ?, autobiography = ?
               WHERE id = ?""",
            (
                f"09{rng.randint(10000000, 99999999)}",
                rng.choice(CITIES),
                rng.choice(["仍在職", "待業中"]),
                "全職",
                rng.choice(["面議", "月薪 50,000 元以上", "月薪 65,000 元以上"]),
                rng.choice(["一個月內", "兩週內", "隨時"]),
                rng.choice(CITIES),
                "平日 18:00 後",
                rng.randint(2010, 2024),
                "全職-" + rng.choice(TITLES) + "｜" + rng.choice(CITIES),
                (received - timedelta(minutes=7)).strftime("%Y-%m-%d %H:%M:%S"),
                f"{row['source'][0]}-{rng.randint(1000000, 9999999)}",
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

    # 原始應徵信；解析失敗的信本文雜亂
    body = (
        "（信件格式無法辨識）\n=?UTF-8?B?5bGl5q23?= ……"
        if parse_failed
        else f"您好，我是{name}，應徵貴公司職缺，履歷如附件。\n\n聯絡方式請見履歷，謝謝。"
    )
    cur = conn.execute(
        "INSERT INTO emails (resume_id, kind, message_id, subject, sender, body_text, received_at, is_read)"
        " VALUES (?, '應徵', ?, ?, ?, ?, ?, 1)",
        (resume_id, f"<dev-{resume_id}@example.com>", f"應徵－{name}", row["email"] or "unknown@example.com",
         body, received_text),
    )
    email_id = cur.lastrowid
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
        # 追問信：觸發器會把履歷改回未讀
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


def add_resumes(
    conn,
    count: int,
    *,
    jobs: list,
    recruiter_id: int,
    seed: int = 42,
    now: datetime = datetime(2026, 12, 7, 10, 0, 0),
) -> int:
    """寫入 count 筆履歷。jobs 為 [{"id": 職缺 id, "manager_id": 用人主管 id}, ...]。回傳寫入筆數。"""
    rng = random.Random(seed)
    job_manager = {j["id"]: j["manager_id"] for j in jobs}
    written = 0
    for i in range(count):
        written += 1
        received = now - timedelta(minutes=rng.randint(0, 60 * 24 * 40))
        source = rng.choice(SOURCES)
        parse_failed = rng.random() < 0.05
        # 解析失敗：職缺對不到（未分類），還停在待篩選，也不會被轉寄
        job_id = None if parse_failed or rng.random() < 0.08 else rng.choice(jobs)["id"]
        school, major = rng.choice(SCHOOLS)
        exp_min, exp_range = rng.choice(EXPERIENCE)
        status = (
            "待篩選"
            if parse_failed
            else rng.choices(["待篩選", "已轉寄主管", "面試中", "已錄取", "未錄取"], [50, 20, 12, 5, 13])[0]
        )
        if job_id is None and status != "待篩選":
            status = "待篩選"  # 待指派的履歷尚未對應職缺，不會進入轉寄流程
        # 讓面試中的一部分直接成為已錄取（不改動上面的隨機抽取，資料其餘部分維持不變）
        if status == "面試中" and i % 3 == 0:
            status = "已錄取"
        archived = rng.random() < 0.1
        row = {
            "job_id": job_id,
            "status": status,
            "parse_failed": int(parse_failed),
            "needs_manual_fill": int(source == "自行投遞" and not parse_failed),
            "completeness": None if parse_failed else ("部分" if source in ("C 打工平台", "D 人才網") else "完整"),
            "is_read": int(rng.random() < 0.6),
            "received_at": received.strftime("%Y-%m-%d %H:%M:%S"),
            "source": source,
            "name": None if parse_failed else rng.choice(SURNAMES) + rng.choice(GIVEN),
            "email": None if parse_failed else f"dev{i + 1}@example.com",
            "school": None if parse_failed else school,
            "major": None if parse_failed else major,
            "degree": None if parse_failed else rng.choice(DEGREES),
            "experience_range": None if parse_failed or rng.random() < 0.1 else exp_range,
            "archived_at": (received + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S") if archived else None,
            "archive_reason": rng.choice(["不符資格", "已婉拒", "其他"]) if archived else None,
            "archived_by": recruiter_id if archived else None,
        }
        row["experience_min_years"] = exp_min if row["experience_range"] else None
        cols = ", ".join(row)
        cur = conn.execute(f"INSERT INTO resumes ({cols}) VALUES ({', '.join('?' for _ in row)})", list(row.values()))
        resume_id = cur.lastrowid
        # 狀態歷程的「建立」時間與收件時間一致（觸發器預設為寫入當下），週報的漏斗才會落在正確的週
        conn.execute("UPDATE status_history SET changed_at = ? WHERE resume_id = ?", (row["received_at"], resume_id))
        _add_details(conn, rng, resume_id, row, received, parse_failed, recruiter_id)
        if not parse_failed:
            conn.executemany(
                "INSERT INTO resume_skills (resume_id, skill) VALUES (?, ?)",
                [(resume_id, s) for s in rng.sample(SKILLS, 3)],
            )
        # 轉寄過的履歷狀態至少是「已轉寄主管」；未錄取的有一部分是轉寄後才被刷掉
        if status in ("已轉寄主管", "面試中", "已錄取") or (status == "未錄取" and rng.random() < 0.3):
            # 轉寄給該職缺的用人主管（職缺指定的預設收件人）
            manager = job_manager[job_id]
            # 轉寄時間緊接在收件之後（預設會是種子資料產生的當下，會讓過去各週的轉寄數都是 0）
            sent_at = (received + timedelta(hours=6)).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                "INSERT INTO forwards (batch_id, resume_id, sender_id, recipient_id, subject, result, sent_at)"
                " VALUES (?, ?, ?, ?, '[履歷推薦]', '成功', ?)",
                (f"dev-{resume_id}", resume_id, recruiter_id, manager, sent_at),
            )
    return written
