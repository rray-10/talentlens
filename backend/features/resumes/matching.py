# 配對判定（ARCHITECTURE.md 第 9 節與媒合規格）
#
# 規則：
#   - 每個條件產生一筆判定（符合、不符合、待確認），含理由與引用的履歷段落（evidence）。
#   - 必要條件任一不符合 → 整體不符合；無不符合但有待確認 → 待確認；全部通過 → 符合。
#   - 加分條件只影響排序與摘要，不改變整體結果。
#   - 提醒標籤（通勤、到職日、期望薪資、薪資單位不同、年資不一致）只標示，不扣分、不淘汰。
#   - 年資：以履歷所載的年數判定（experience_min_years）。提醒「年資不一致」只比對經歷起訖，不用於判定。
#   - 人工審核過的履歷（有 is_manual 的判定）與已結案的履歷不會被重新判定。
#   - 只有待確認的履歷會被判定；判定為符合時進入「待聯繫」。
#
# 注意：這些函式不 commit，由呼叫端決定交易範圍。
from __future__ import annotations

import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime

RULE_VERSION = 1

YES, NO, PENDING = "符合", "不符合", "待確認"
EDUCATION_LEVELS = {"高中": 0, "高職": 0, "專科": 1, "學士": 2, "大學": 2, "碩士": 3, "博士": 4}
LANGUAGE_LEVELS = {"初": 1, "基礎": 1, "初級": 1, "中": 2, "中等": 2, "高": 3, "精通": 3, "流利": 3, "母語": 3}
NEGATIONS = ("不", "無法", "不行", "不可", "不能")


@dataclass(frozen=True)
class Condition:
    id: int
    type: str  # 必要／加分
    kind: str
    operator: str | None
    value: str
    unit: str | None
    raw_text: str


@dataclass
class Facts:
    """判定用的履歷事實（都來自履歷本身，沒有的欄位為 None）。"""

    degree: str | None
    skills: list[str]
    languages: list[tuple[str, int | None]]
    certificates: str | None
    experience_min_years: int | None
    shifts: str | None
    expected_amount: int | None
    texts: dict[str, str] = field(default_factory=dict)  # 自傳、求職信等，供關鍵字搜尋


@dataclass(frozen=True)
class Verdict:
    verdict: str
    reason: str
    evidence: str | None


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKC", text).lower().strip()


def education_level(text: str | None) -> int | None:
    if not text:
        return None
    for name in sorted(EDUCATION_LEVELS, key=len, reverse=True):
        if name in text:
            return EDUCATION_LEVELS[name]
    return None


def _split_keywords(value: str) -> list[str]:
    return [part for part in re.split(r"[、,，/／\s]+", value) if part]


def judge(cond: Condition, facts: Facts) -> Verdict:
    """單一條件的判定。無法判定時回傳「待確認」並說明原因。"""
    kind = cond.kind
    if kind == "學歷":
        need = education_level(cond.value)
        have = education_level(facts.degree)
        if need is None:
            return Verdict(PENDING, "條件的學歷無法判讀，需人工判定", None)
        if have is None:
            return Verdict(PENDING, "履歷未解析出學歷", None)
        if have >= need:
            return Verdict(YES, f"學歷符合（{facts.degree}）", facts.degree)
        return Verdict(NO, f"學歷不足：需要 {cond.value}，履歷為 {facts.degree}", facts.degree)

    if kind == "技能關鍵字":
        keywords = _split_keywords(cond.value)
        if not keywords:
            return Verdict(PENDING, "條件沒有關鍵字，需人工判定", None)
        for skill in facts.skills:
            if any(_norm(k) in _norm(skill) for k in keywords):
                return Verdict(YES, f"技能包含 {cond.value}", skill)
        for label, text in facts.texts.items():
            for keyword in keywords:
                if text and _norm(keyword) in _norm(text):
                    return Verdict(YES, f"{label}提到 {keyword}", _snippet(text, keyword))
        if not facts.skills and not any(facts.texts.values()):
            return Verdict(PENDING, "履歷未解析出技能", None)
        return Verdict(NO, f"履歷中沒有 {cond.value}", ", ".join(facts.skills) or None)

    if kind == "語言":
        name, _, level_text = cond.value.partition(" ")
        need = LANGUAGE_LEVELS.get(level_text.strip()) if level_text.strip() else None
        if not facts.languages:
            return Verdict(PENDING, "履歷未解析出語文能力", None)
        match = next((lv for lang, lv in facts.languages if _norm(name) in _norm(lang)), "missing")
        if match == "missing":
            return Verdict(NO, f"履歷沒有 {name}", ", ".join(lang for lang, _ in facts.languages))
        if need is None or match is None or match >= need:
            return Verdict(YES, f"語文符合（{name}）", name)
        return Verdict(NO, f"{name} 程度不足：需要 {level_text}", name)

    if kind == "證照":
        if facts.certificates is None or not facts.certificates.strip():
            return Verdict(PENDING, "履歷未解析出證照", None)
        if _norm(cond.value) in _norm(facts.certificates):
            return Verdict(YES, f"持有 {cond.value}", facts.certificates)
        return Verdict(NO, f"沒有 {cond.value}", facts.certificates)

    if kind == "工作年資":
        try:
            need = float(cond.value)
        except ValueError:
            return Verdict(PENDING, "條件的年資無法判讀，需人工判定", None)
        if facts.experience_min_years is None:
            return Verdict(PENDING, "履歷未解析出年資", None)
        have = facts.experience_min_years
        if have >= need:
            return Verdict(YES, f"年資 {have} 年，符合 {need:g} 年以上", f"{have} 年")
        return Verdict(NO, f"年資 {have} 年，未達 {need:g} 年", f"{have} 年")

    if kind == "期望薪資":
        try:
            cap = int(float(cond.value))
        except ValueError:
            return Verdict(PENDING, "條件的薪資上限無法判讀，需人工判定", None)
        if facts.expected_amount is None:
            return Verdict(PENDING, "履歷未解析出期望薪資", None)
        if facts.expected_amount <= cap:
            return Verdict(YES, f"期望薪資 {facts.expected_amount:,} 元，在 {cap:,} 元以內", str(facts.expected_amount))
        return Verdict(NO, f"期望薪資 {facts.expected_amount:,} 元，超過 {cap:,} 元", str(facts.expected_amount))

    if kind == "可配合排班":
        # 排班多為自由文字（例如「週末可、平日晚上不行」），只在明確包含且沒有否定時判為符合
        if not facts.shifts:
            return Verdict(PENDING, "履歷未解析出可配合時段", None)
        text = _norm(facts.shifts)
        if _norm(cond.value) in text and not any(n in text for n in NEGATIONS):
            return Verdict(YES, f"可配合 {cond.value}", facts.shifts)
        return Verdict(PENDING, "可配合時段為自由文字，需人工判定", facts.shifts)

    return Verdict(PENDING, "自由文字條件，需人工判定", None)


def _snippet(text: str, keyword: str, width: int = 24) -> str:
    index = _norm(text).find(_norm(keyword))
    if index < 0:
        return keyword
    start = max(0, index - width // 2)
    return text[start:start + width + len(keyword)].strip()


def overall(verdicts: list[tuple[str, str]]) -> str:
    """verdicts：(類型, 判定) 的清單。只看必要條件。"""
    required = [v for t, v in verdicts if t == "必要"]
    if not required:
        return PENDING
    if NO in required:
        return NO
    if PENDING in required:
        return PENDING
    return YES


# ---------------------------------------------------------------------------
# 資料庫層：讀取履歷事實、寫入判定與提醒
# ---------------------------------------------------------------------------
def _facts(conn: sqlite3.Connection, resume_id: int) -> Facts:
    r = conn.execute(
        "SELECT degree, certificates, experience_min_years, available_shifts, expected_salary_amount,"
        " cover_letter, autobiography FROM resumes WHERE id = ?",
        (resume_id,),
    ).fetchone()
    skills = [row[0] for row in conn.execute(
        "SELECT skill FROM resume_skills WHERE resume_id = ? ORDER BY rowid", (resume_id,))]
    languages = [
        (row["language"], max((LANGUAGE_LEVELS.get(x) for x in (row["listening"], row["speaking"], row["reading"], row["writing"])
                               if x in LANGUAGE_LEVELS), default=None))
        for row in conn.execute("SELECT language, listening, speaking, reading, writing FROM resume_languages WHERE resume_id = ?",
                                (resume_id,))
    ]
    return Facts(
        degree=r["degree"],
        skills=skills,
        languages=languages,
        certificates=r["certificates"],
        experience_min_years=r["experience_min_years"],
        shifts=r["available_shifts"],
        expected_amount=r["expected_salary_amount"],
        texts={"自傳": r["autobiography"] or "", "求職信": r["cover_letter"] or ""},
    )


def _conditions(conn: sqlite3.Connection, job_id: int) -> list[Condition]:
    return [
        Condition(row["id"], row["type"], row["kind"], row["operator"], row["value"], row["unit"], row["raw_text"])
        for row in conn.execute(
            "SELECT id, type, kind, operator, value, unit, raw_text FROM job_conditions"
            " WHERE job_id = ? AND is_active = 1 ORDER BY id",
            (job_id,),
        )
    ]


def evaluate_resume(conn: sqlite3.Connection, resume_id: int, now: str | None = None,
                    reevaluate: bool = False, *, record_entry: bool = True) -> str | None:
    """判定一份履歷，寫入每個條件的判定與提醒。回傳整體結果；不需要或不能判定時回傳 None。

    預設只判定待確認的履歷。reevaluate=True（職缺條件重新匯入時）也會判定已符合、不符合的履歷，
    但已進入流程的履歷（有階段）保留目前的配對結果與流程，只更新條件判定與提醒。
    跳過：已結案、已有人工審核、職缺沒有條件或沒有職缺（待指派）。
    """
    row = conn.execute(
        "SELECT job_id, match_result, closed_at, stage FROM resumes WHERE id = ?", (resume_id,)
    ).fetchone()
    if row is None or row["closed_at"] is not None or row["job_id"] is None:
        return None
    if not reevaluate and row["match_result"] != PENDING:
        return None
    # 完整性未齊（姓名、最高學歷、應徵職缺、Email 或手機）不進入比對（A10）
    from backend.features.resumes.detail import missing_fields

    full = conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    if missing_fields(dict(full)):
        # 尚未進入流程者的舊判定一併撤回，回到待確認；人工審核的紀錄保留
        if full["stage"] is None:
            conn.execute("UPDATE resumes SET match_result = ? WHERE id = ?", (PENDING, resume_id))
            conn.execute("DELETE FROM resume_match_results WHERE resume_id = ? AND is_manual = 0", (resume_id,))
        return None
    manual = conn.execute(
        "SELECT 1 FROM resume_match_results WHERE resume_id = ? AND is_manual = 1 LIMIT 1", (resume_id,)
    ).fetchone()
    if manual is not None:
        return None
    conditions = _conditions(conn, row["job_id"])
    if not conditions:
        return None

    facts = _facts(conn, resume_id)
    results: list[tuple[str, str]] = []
    for cond in conditions:
        v = judge(cond, facts)
        results.append((cond.type, v.verdict))
        conn.execute(
            "INSERT INTO resume_match_results (resume_id, condition_id, verdict, reason, evidence, rule_version, evaluated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, COALESCE(?, datetime('now','+8 hours')))"
            " ON CONFLICT(resume_id, condition_id) DO UPDATE SET verdict = excluded.verdict, reason = excluded.reason,"
            " evidence = excluded.evidence, rule_version = excluded.rule_version, evaluated_at = excluded.evaluated_at"
            " WHERE resume_match_results.is_manual = 0",
            (resume_id, cond.id, v.verdict, v.reason, v.evidence, RULE_VERSION, now),
        )
    # 已不在目前條件中的舊判定（條件被停用）一併移除，人工審核的不動
    active_ids = [c.id for c in conditions]
    marks = ",".join("?" for _ in active_ids)
    conn.execute(
        f"DELETE FROM resume_match_results WHERE resume_id = ? AND is_manual = 0 AND condition_id NOT IN ({marks})",
        (resume_id, *active_ids),
    )

    # A9：黑名單是比對的必要條件之一（自動查詢，只有「是」「否」）。命中即不符合。
    results.append(("必要", NO if is_blacklisted(conn, resume_id) else YES))

    result = overall(results)
    in_flow = row["stage"] is not None
    if not in_flow:
        apply_result(conn, resume_id, result, now, record_entry=record_entry)
    _evaluate_reminders(conn, resume_id, row["job_id"], facts)
    return result


def apply_result(conn: sqlite3.Connection, resume_id: int, result: str, now: str | None = None,
                 *, record_entry: bool = True) -> None:
    """把整體結果寫回履歷：符合者進入「待聯繫」（並寫入歷程，時間為判定時間）；待確認不動。"""
    if result == NO:
        conn.execute("UPDATE resumes SET match_result = '不符合' WHERE id = ?", (resume_id,))
    elif result == YES:
        entered = conn.execute("SELECT stage FROM resumes WHERE id = ?", (resume_id,)).fetchone()["stage"] is None
        conn.execute(
            "UPDATE resumes SET match_result = '符合', stage = COALESCE(stage, '待聯繫') WHERE id = ?", (resume_id,)
        )
        if entered and record_entry:
            # 符合即進入流程：歷程記錄「待聯繫」的時間（與判定同一時間）
            conn.execute(
                "INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, changed_at)"
                " VALUES (?, '流程變更', '系統', NULL, NULL, '待聯繫', COALESCE(?, datetime('now','+8 hours')))",
                (resume_id, now),
            )
    elif result == PENDING:
        conn.execute("UPDATE resumes SET match_result = '待確認' WHERE id = ? AND stage IS NULL", (resume_id,))


def review_condition(conn: sqlite3.Connection, resume_id: int, condition_id: int, verdict: str, reason: str,
                     operator_id: int) -> dict:
    """人工審核單一條件：寫入判定（is_manual = 1）與理由，並依所有必要條件的結果更新履歷。

    由 router 先檢查權限與資料範圍；這裡只管規則。找不到判定、已結案、理由空白回傳錯誤碼。
    """
    if verdict not in (YES, NO):
        raise ValueError("INVALID_VERDICT")
    if not reason.strip():
        raise ValueError("REASON_REQUIRED")
    row = conn.execute(
        "SELECT r.closed_at, r.match_result, m.verdict FROM resumes r"
        " JOIN resume_match_results m ON m.resume_id = r.id WHERE r.id = ? AND m.condition_id = ?",
        (resume_id, condition_id),
    ).fetchone()
    if row is None:
        raise ValueError("NOT_FOUND")
    if row["closed_at"] is not None:
        raise ValueError("RESUME_CLOSED")
    now = conn.execute("SELECT datetime('now','+8 hours')").fetchone()[0]
    conn.execute(
        "UPDATE resume_match_results SET verdict = ?, reason = ?, is_manual = 1, reviewed_by = ?, reviewed_at = ?"
        " WHERE resume_id = ? AND condition_id = ?",
        (verdict, reason.strip(), operator_id, now, resume_id, condition_id),
    )
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, note, changed_at)"
        " VALUES (?, '人工審核', '手動', ?, ?, ?, ?, ?)",
        (resume_id, operator_id, row["verdict"], verdict, reason.strip(), now),
    )
    # 所有必要條件都已判定，才更新整體結果（待確認的履歷才會被更新）
    results = [(r["type"], r["verdict"]) for r in conn.execute(
        "SELECT c.type, m.verdict FROM resume_match_results m JOIN job_conditions c ON c.id = m.condition_id"
        " WHERE m.resume_id = ?", (resume_id,))]
    current = conn.execute("SELECT match_result, stage FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    pending_required = any(t == "必要" and v == PENDING for t, v in results)
    if current["match_result"] == PENDING and current["stage"] is None:
        if NO in [v for t, v in results if t == "必要"]:
            apply_result(conn, resume_id, NO, now)
        elif not pending_required:
            apply_result(conn, resume_id, overall(results), now)
    current = conn.execute("SELECT match_result, stage FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    return {"condition_id": condition_id, "verdict": verdict, "match_result": current["match_result"],
            "stage": current["stage"], "pending_conditions": sum(1 for _, v in results if v == PENDING)}


def _evaluate_reminders(conn: sqlite3.Connection, resume_id: int, job_id: int, facts: Facts) -> None:
    """提醒標籤：只標示，不扣分、不淘汰。每種提醒最多一筆。"""
    job = conn.execute(
        "SELECT work_location, salary_min, salary_max, salary_unit FROM jobs WHERE id = ?", (job_id,)
    ).fetchone()
    resume = conn.execute(
        "SELECT residence, desired_location, available_date, received_at, expected_salary_amount, experience_range"
        " FROM resumes WHERE id = ?",
        (resume_id,),
    ).fetchone()
    found: dict[str, tuple[str, str | None]] = {}

    # 通勤：職缺上班地點與希望工作地點／居住地的縣市不同
    place = resume["desired_location"] or resume["residence"]
    if job["work_location"] and place and job["work_location"][:2] != place[:2]:
        found["通勤"] = (f"職缺在 {job['work_location']}，履歷希望 {place}", None)

    # 到職日超過一個月（可上班日 vs 送件日）
    if resume["available_date"]:
        try:
            available = date.fromisoformat(resume["available_date"][:10])
            received = datetime.strptime(resume["received_at"][:10], "%Y-%m-%d").date()
            if (available - received).days > 30:
                found["到職日"] = (f"可上班日 {available.isoformat()}，距送件超過一個月", resume["available_date"])
        except ValueError:
            pass

    # 期望薪資：單位不同只標示待確認，不比較；同為月薪且超過職缺上限才提醒
    amount = resume["expected_salary_amount"]
    if amount is not None and job["salary_max"] is not None:
        if job["salary_unit"] == "時":
            found["薪資單位不同"] = ("職缺為時薪，履歷為月薪，單位不同，待確認", None)
        elif amount > job["salary_max"]:
            found["期望薪資"] = (f"期望 {amount:,} 元，超過職缺範圍上限 {job['salary_max']:,} 元", str(amount))

    # 年資不一致：履歷所載年數與經歷起訖加總相差超過 1 年
    stated = _stated_range(resume["experience_range"])
    total = _work_total_years(conn, resume_id)
    if stated is not None and total is not None:
        low, high = stated
        if total < low - 1 or total > high + 1:
            found["年資不一致"] = (f"履歷自述 {resume['experience_range']}，經歷合計約 {total:g} 年", None)

    for kind, (detail, evidence) in found.items():
        conn.execute(
            "INSERT INTO resume_reminders (resume_id, kind, detail, evidence) VALUES (?, ?, ?, ?)"
            " ON CONFLICT(resume_id, kind) DO UPDATE SET detail = excluded.detail, evidence = excluded.evidence",
            (resume_id, kind, detail, evidence),
        )
    marks = ",".join("?" for _ in found) or "''"
    conn.execute(
        f"DELETE FROM resume_reminders WHERE resume_id = ? AND kind NOT IN ({marks})",
        (resume_id, *found.keys()),
    )


def _stated_range(text: str | None) -> tuple[float, float] | None:
    if not text:
        return None
    t = _norm(text).replace("年", "")
    m = re.match(r"^(\d+)\s*[~～-]\s*(\d+)$", t)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.match(r"^(\d+)\s*以下$", t)
    if m:
        return 0.0, float(m.group(1))
    m = re.match(r"^(\d+)\s*以上$", t)
    if m:
        return float(m.group(1)), 99.0
    return None


def _work_total_years(conn: sqlite3.Connection, resume_id: int) -> float | None:
    """經歷起訖（YYYY-MM）合併後的總年數；重疊只算一次。沒有起訖資料時回傳 None。"""
    spans = []
    today = datetime.now().date()
    for row in conn.execute(
        "SELECT start_month, end_month, is_current FROM work_experiences WHERE resume_id = ?", (resume_id,)
    ):
        try:
            start = datetime.strptime(row["start_month"], "%Y-%m").date()
        except (TypeError, ValueError):
            continue
        if row["is_current"]:
            end = today
        else:
            try:
                end = datetime.strptime(row["end_month"], "%Y-%m").date()
            except (TypeError, ValueError):
                continue
        if end >= start:
            spans.append((start, end))
    if not spans:
        return None
    spans.sort()
    months = 0
    cur_start, cur_end = spans[0]
    for start, end in spans[1:]:
        if start <= cur_end:
            cur_end = max(cur_end, end)
        else:
            months += _month_diff(cur_start, cur_end)
            cur_start, cur_end = start, end
    months += _month_diff(cur_start, cur_end)
    return round(months / 12, 1)


def _month_diff(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month) + 1


def evaluate_job(conn: sqlite3.Connection, job_id: int) -> int:
    """職缺條件重新匯入後，重新判定這個職缺所有未結案的履歷（含已符合、不符合者）。回傳處理的筆數。"""
    ids = [row[0] for row in conn.execute(
        "SELECT id FROM resumes WHERE job_id = ? AND closed_at IS NULL ORDER BY id", (job_id,))]
    for resume_id in ids:
        evaluate_resume(conn, resume_id, reevaluate=True)
    return len(ids)


def is_blacklisted(conn: sqlite3.Connection, resume_id: int) -> bool:
    """依 Email 或手機（任一相符即同一人）查歷史資料；只要同一人有任一列黑名單即命中。
    歷史資料為空或履歷沒有聯絡方式時，回傳否。"""
    person = conn.execute("SELECT email, phone FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    if person is None:
        return False
    email, phone = person["email"], person["phone"]
    if email is None and phone is None:
        return False
    hit = conn.execute(
        "SELECT 1 FROM candidate_history WHERE blacklisted = 1"
        " AND ((? IS NOT NULL AND email = ?) OR (? IS NOT NULL AND phone = ?)) LIMIT 1",
        (email, email, phone, phone),
    ).fetchone()
    return hit is not None


def referrable_ids(conn: sqlite3.Connection, resume_ids: list[int]) -> list[int]:
    """可轉介的履歷：未結案（A12：所有結果都可轉介）、未命中黑名單（A9），且有其他開放職缺的必要條件全部符合。

    只用履歷本身的事實與職缺條件判定，不寫入任何資料。
    """
    if not resume_ids:
        return []
    jobs = [row["id"] for row in conn.execute("SELECT id FROM jobs WHERE is_open = 1 ORDER BY id")]
    required = {job_id: [c for c in _conditions(conn, job_id) if c.type == "必要"] for job_id in jobs}
    out: list[int] = []
    for resume_id in resume_ids:
        row = conn.execute(
            "SELECT job_id, match_result, closed_at FROM resumes WHERE id = ?", (resume_id,)
        ).fetchone()
        if row is None or row["closed_at"] is not None or is_blacklisted(conn, resume_id):
            continue
        facts = _facts(conn, resume_id)
        for job_id in jobs:
            if job_id == row["job_id"] or not required[job_id]:
                continue
            if all(judge(c, facts).verdict == YES for c in required[job_id]):
                out.append(resume_id)
                break
    return out
