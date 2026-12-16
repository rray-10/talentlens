# P04 履歷詳情 API（改版後）：內容、流程、信件、附件、備註、上一份／下一份與權限
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import db
from backend.features.resumes.detail import html_to_text

from .conftest import ADMIN, JOB_A, JOB_B, RECRUITER_A, RECRUITER_B, ResumeFactory, as_user


def get(client: TestClient, resume_id: int, user: int = ADMIN):
    return client.get(f"/api/resumes/{resume_id}", headers=as_user(user))


def add_email(conn: sqlite3.Connection, resume_id: int, **fields: object) -> int:
    row: dict[str, object] = {
        "resume_id": resume_id,
        "kind": "應徵",
        "subject": "應徵 Java 後端工程師",
        "sender": "applicant@example.com",
        "body_text": "您好，我想應徵。",
        "received_at": "2026-12-01 09:00:00",
        **fields,
    }
    cur = conn.execute(
        f"INSERT INTO emails ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})", list(row.values())
    )
    conn.commit()
    return int(cur.lastrowid or 0)


# ---------- 權限 ----------


# ---------- 內容 ----------


def test_detail_never_returns_hidden_personal_fields(client: TestClient, add_resume: ResumeFactory) -> None:
    resume = get(client, add_resume()).json()["resume"]
    for hidden in ("gender", "age", "birth_date", "height", "weight", "marital_status", "military_service"):
        assert hidden not in resume


# ---------- 信件 ----------


@pytest.mark.parametrize("plain_body", [None, "請使用支援 HTML 的郵件軟體檢視本信件。\n"])
def test_emails_original_first_and_html_is_text(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory, plain_body: str | None
) -> None:
    rid = add_resume()
    add_email(
        conn, rid, kind="追問", subject="Re: 想詢問進度", received_at="2026-12-04 09:00:00",
        body_text="請問進度？", body_html="<p>HTML 版本</p>",
    )
    add_email(
        conn,
        rid,
        body_text=plain_body,
        body_html="<p>您好</p><script>alert(1)</script><img src='http://evil/x.png'><a href='http://x'>連結</a>",
    )
    emails = get(client, rid).json()["emails"]
    assert [e["kind"] for e in emails] == ["應徵", "追問"]
    assert emails[0]["body"] == "您好\n連結"  # 段落換行保留；腳本、圖片、連結網址都去掉
    assert emails[1]["body"] == "請問進度？"
    assert emails[1]["is_read"] is False


def test_followup_email_makes_resume_unread_and_read_endpoint(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume()
    get(client, rid)
    add_email(conn, rid, kind="追問")
    assert conn.execute("SELECT is_read FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == 0
    res = client.post(f"/api/resumes/{rid}/emails/read", headers=as_user(ADMIN))
    assert res.status_code == 204
    assert conn.execute("SELECT count(*) FROM emails WHERE resume_id = ? AND is_read = 0", (rid,)).fetchone()[0] == 0


def test_html_to_text() -> None:
    assert html_to_text("<div>第一行<br>第二行</div><style>p{}</style>&lt;b&gt;") == "第一行\n第二行\n<b>"
    assert html_to_text(
        "<table><tr><th>最高學歷</th>\n<td>世新大學</td></tr>"
        "<tr><td>就業狀態</td><td>在學中</td></tr></table>"
    ) == "最高學歷　世新大學\n就業狀態　在學中"


# ---------- 上一份／下一份 ----------


def neighbors(client: TestClient, resume_id: int, user: int = ADMIN, **params: object) -> tuple[object, object]:
    res = client.get(f"/api/resumes/{resume_id}/neighbors", params=params, headers=as_user(user))
    assert res.status_code == 200, res.text
    body = res.json()
    return body["prev_id"], body["next_id"]


def test_neighbors_follow_default_order_across_pages(client: TestClient, add_resume: ResumeFactory) -> None:
    ids = [add_resume(received_at=f"2026-11-{day:02d} 09:00:00") for day in range(1, 26)]
    newest_first = list(reversed(ids))
    assert neighbors(client, newest_first[0]) == (None, newest_first[1])
    assert neighbors(client, newest_first[19]) == (newest_first[18], newest_first[20])  # 第 1 頁最後一筆 → 第 2 頁
    assert neighbors(client, newest_first[-1]) == (newest_first[-2], None)


# ---------- 附件 ----------


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(db, "ROOT", tmp_path)
    (tmp_path / "data" / "attachments").mkdir(parents=True)
    return tmp_path / "data"


def add_attachment(conn: sqlite3.Connection, email_id: int, file_name: str, file_path: str) -> int:
    cur = conn.execute(
        "INSERT INTO attachments (email_id, file_name, file_path) VALUES (?, ?, ?)", (email_id, file_name, file_path)
    )
    conn.commit()
    return int(cur.lastrowid or 0)


def test_attachment_preview_and_download(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory, data_dir: Path
) -> None:
    rid = add_resume()
    email_id = add_email(conn, rid)
    (data_dir / "attachments" / "cv.pdf").write_bytes(b"%PDF-1.4 test")
    (data_dir / "attachments" / "cv.docx").write_bytes(b"PK docx")
    pdf = add_attachment(conn, email_id, "張志豪_履歷.pdf", "attachments/cv.pdf")
    docx = add_attachment(conn, email_id, "自傳.docx", "attachments/cv.docx")

    listed = get(client, rid).json()["attachments"]
    assert [a["file_name"] for a in listed] == ["張志豪_履歷.pdf", "自傳.docx"]
    assert "file_path" not in listed[0]  # 不外露存放路徑

    res = client.get(f"/api/resumes/{rid}/attachments/{pdf}", headers=as_user(ADMIN))
    assert res.status_code == 200 and res.content == b"%PDF-1.4 test"
    assert res.headers["content-type"] == "application/pdf"
    assert res.headers["content-disposition"].startswith("inline")
    forced = client.get(f"/api/resumes/{rid}/attachments/{pdf}?download=true", headers=as_user(ADMIN))
    assert forced.headers["content-disposition"].startswith("attachment")
    word = client.get(f"/api/resumes/{rid}/attachments/{docx}", headers=as_user(ADMIN))
    assert word.headers["content-disposition"].startswith("attachment")


def test_attachment_access_rules(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory, data_dir: Path, tmp_path: Path
) -> None:
    rid = add_resume()
    other = add_resume(job_id=JOB_B)
    (data_dir / "attachments" / "cv.pdf").write_bytes(b"%PDF")
    (tmp_path / "secret.pdf").write_bytes(b"secret")
    att = add_attachment(conn, add_email(conn, rid), "cv.pdf", "attachments/cv.pdf")
    escape = add_attachment(conn, add_email(conn, rid, message_id="m2"), "x.pdf", "../secret.pdf")
    missing = add_attachment(conn, add_email(conn, rid, message_id="m3"), "y.pdf", "attachments/none.pdf")
    other_att = add_attachment(conn, add_email(conn, other, message_id="m4"), "z.pdf", "attachments/cv.pdf")

    def status(resume_id: int, attachment_id: int, user: int = ADMIN) -> int:
        return client.get(f"/api/resumes/{resume_id}/attachments/{attachment_id}", headers=as_user(user)).status_code

    assert status(rid, att, RECRUITER_A) == 200
    assert status(other, other_att, RECRUITER_A) == 403  # 範圍外
    assert status(rid, other_att) == 404  # 附件不屬於這份履歷
    assert status(rid, escape) == 404  # data/ 以外的路徑一律拒絕
    assert status(rid, missing) == 404
    assert client.get(f"/api/resumes/{rid}/attachments/{att}").status_code == 401


# ---------- 備註 ----------


def post_note(client: TestClient, resume_id: int, content: str, user: int = ADMIN):
    return client.post(f"/api/resumes/{resume_id}/notes", json={"content": content}, headers=as_user(user))


def test_add_note(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    res = post_note(client, rid, "  技術背景符合  ", RECRUITER_A)
    assert res.status_code == 201
    note = res.json()
    assert (note["content"], note["author"]) == ("技術背景符合", "林佳慧")
    assert note["created_at"].endswith("+08:00")
    post_note(client, rid, "第二則")
    assert [n["content"] for n in get(client, rid).json()["notes"]] == ["第二則", "技術背景符合"]


def test_note_length_rules(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    assert post_note(client, rid, "   ").json()["code"] == "NOTE_EMPTY"
    assert post_note(client, rid, "字" * 501).json()["code"] == "NOTE_TOO_LONG"
    assert post_note(client, rid, "字" * 500).status_code == 201


def test_note_counts_characters_not_bytes(client: TestClient, add_resume: ResumeFactory) -> None:
    # 前端以 code point 計數，與後端 len() 一致：500 個 emoji 可送出、501 個不行
    rid = add_resume()
    assert post_note(client, rid, "😀" * 500).status_code == 201
    assert post_note(client, rid, "😀" * 501).json()["code"] == "NOTE_TOO_LONG"


# ---------- 權限與基本行為 ----------


def test_not_found_and_login(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    assert get(client, 999).status_code == 404
    assert client.get(f"/api/resumes/{rid}").status_code == 401


def test_recruiter_other_job_is_403(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_B)
    res = get(client, rid, RECRUITER_A)
    assert (res.status_code, res.json()["code"]) == (403, "FORBIDDEN")


def test_detail_content_and_marks_read(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume(
        name="張志豪",
        received_at="2026-12-03 08:47:00",
        applied_at="2026-12-03 08:40:00",
        platform_title="全職-Java後端工程師",
        school="國立中央大學",
        degree="碩士",
        experience_range="5~10年",
        completeness="完整",
        match_result="符合",
        stage="待聯繫",
        skills=("Java", "Spring Boot"),
    )
    conn.executemany(
        "INSERT INTO work_experiences (resume_id, company, title, start_month, end_month, is_current) VALUES (?,?,?,?,?,?)",
        [(rid, "舊公司", "工程師", "2019-07", "2021-02", 0), (rid, "○○科技", "資深後端工程師", "2021-03", None, 1)],
    )
    conn.execute(
        "INSERT INTO resume_languages (resume_id, language, listening, reading) VALUES (?, '英文', '中', '精通')", (rid,)
    )
    conn.commit()

    body = get(client, rid).json()
    resume = body["resume"]
    assert resume["name"] == "張志豪"
    assert resume["job_title"] == "Java 後端工程師"
    assert resume["match_result"] == "符合" and resume["stage"] == "待聯繫"
    assert resume["received_at"] == "2026-12-03T08:47:00+08:00"
    assert resume["applied_at"] == "2026-12-03T08:40:00+08:00"
    assert resume["english_name"] is None  # 未解析
    assert body["skills"] == ["Java", "Spring Boot"]
    assert [w["company"] for w in body["work_experiences"]] == ["○○科技", "舊公司"]  # 在職的排最前
    assert body["languages"] == [
        {"language": "英文", "listening": "中", "speaking": None, "reading": "精通", "writing": None}
    ]
    assert body["can_edit"] is True and body["closed"] is False
    assert body["allowed_stages"] == ["已聯繫", "已安排面試", "錄取", "未錄取"]
    assert body["notes"] == []
    assert conn.execute("SELECT is_read FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == 1


def test_detail_stage_timeline_and_history(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume(match_result="符合", stage="已聯繫")
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, changed_at)"
        " VALUES (?, '流程變更', '手動', ?, NULL, '待聯繫', '2026-12-07 09:20:00')", (rid, ADMIN),
    )
    conn.execute(
        "INSERT INTO status_history (resume_id, event, source, operator_id, old_value, new_value, changed_at)"
        " VALUES (?, '流程變更', '手動', ?, '待聯繫', '已聯繫', '2026-12-07 15:02:00')", (rid, ADMIN),
    )
    conn.commit()
    body = get(client, rid).json()
    timeline = {t["stage"]: t for t in body["stage_timeline"]}
    assert timeline["待聯繫"]["entered_at"] == "2026-12-07T09:20:00+08:00"
    assert timeline["已聯繫"]["source"] == "手動"
    assert timeline["已安排面試"]["entered_at"] is None
    flow = [h["new_value"] for h in body["status_history"] if h["event"] == "流程變更"]
    assert flow == ["已聯繫", "待聯繫"]  # 新到舊


def test_detail_closed_resume(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume(
        received_at="2026-12-03 09:00:00", match_result="符合", stage="未錄取",
        closed_at="2026-12-06 10:00:00", close_reason="未錄取", closed_by=ADMIN,
        pre_close_match_result="符合", pre_close_stage="已安排面試",
    )
    body = get(client, rid).json()
    assert body["closed"] is True
    assert body["allowed_stages"] == []  # 結案中不可改流程
    assert body["can_restore"] is True and body["can_close"] is False


def test_unclassified_resume_detail(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=None)
    body = get(client, rid).json()
    assert body["resume"]["job_title"] == "待指派"
    assert body["resume"]["match_result"] == "待確認"
    assert body["allowed_stages"] == []


def test_referred_resume_links_back_to_source(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    source = add_resume(job_id=JOB_A, match_result="不符合")
    target = add_resume(job_id=JOB_B, origin="轉介", referred_from_id=source, match_result="待確認")
    body = get(client, target).json()
    assert body["resume"]["origin"] == "轉介"
    assert body["referred_from"]["id"] == source and body["referred_from"]["accessible"] is True
    # 原履歷對招募專員 B 不可見 → 不給連結
    hidden = add_resume(job_id=JOB_A, match_result="不符合")
    hidden_target = add_resume(job_id=JOB_B, origin="轉介", referred_from_id=hidden, match_result="待確認")
    assert get(client, hidden_target, RECRUITER_B).json()["referred_from"]["accessible"] is False


def test_referral_contacts_only_for_recruiters(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume(match_result="不符合")
    target_job = JOB_B
    conn.execute(
        "INSERT INTO referrals (source_resume_id, target_job_id, status, created_by) VALUES (?, ?, '求職者同意', ?)",
        (rid, target_job, ADMIN),
    )
    referral = conn.execute("SELECT id FROM referrals WHERE source_resume_id = ?", (rid,)).fetchone()[0]
    conn.execute(
        "INSERT INTO referral_contacts (referral_id, channel, contacted_at, result, contacted_by)"
        " VALUES (?, '電話', '2026-12-07 10:00:00', '求職者同意', ?)",
        (referral, ADMIN),
    )
    conn.commit()
    body = get(client, rid).json()
    assert body["referrals"][0]["status"] == "求職者同意"
    assert body["referrals"][0]["contacts"][0]["result"] == "求職者同意"


# ---------- 上一份／下一份（改版後的篩選） ----------


def test_neighbors_respect_filters_and_sort(client: TestClient, add_resume: ResumeFactory) -> None:
    a = add_resume(match_result="符合", stage="已安排面試", experience_min_years=1)
    add_resume(match_result="待確認", experience_min_years=2)
    c = add_resume(match_result="符合", stage="已安排面試", experience_min_years=3)
    d = add_resume(match_result="符合", stage="已安排面試", experience_min_years=5)
    assert neighbors(client, c, received_from="2000-01-01", match_result=["符合"], sort="source", order="asc") == (a, d)


def test_neighbors_when_current_no_longer_matches_filter(client: TestClient, add_resume: ResumeFactory) -> None:
    a = add_resume(received_at="2026-12-03 09:00:00", match_result="待確認")
    changed = add_resume(received_at="2026-12-02 09:00:00", match_result="符合", stage="待聯繫")
    c = add_resume(received_at="2026-12-01 09:00:00", match_result="待確認")
    assert neighbors(client, changed, received_from="2000-01-01", match_result=["待確認"]) == (a, c)


def test_neighbors_stay_in_scope(client: TestClient, add_resume: ResumeFactory) -> None:
    a = add_resume(received_at="2026-12-03 09:00:00")
    add_resume(received_at="2026-12-02 09:00:00", job_id=JOB_B)
    c = add_resume(received_at="2026-12-01 09:00:00")
    assert neighbors(client, a, RECRUITER_A, received_from="2000-01-01") == (None, c)


def test_neighbors_closed_and_access(client: TestClient, add_resume: ResumeFactory) -> None:
    closed = add_resume(match_result="不符合", closed_at="2026-12-05 10:00:00", close_reason="其他",
                        closed_by=ADMIN, pre_close_match_result="不符合")
    other = add_resume(job_id=JOB_B)
    # 目前這份即使已結案（不在預設列表中），仍依同一排序定位；前一筆是管理員看得到的另一份
    assert neighbors(client, closed) == (other, None)
    assert client.get(f"/api/resumes/{other}/neighbors", headers=as_user(RECRUITER_A)).status_code == 403


# ---------- 敏感個資與備註權限 ----------


def test_nationality_column_is_removed(conn: sqlite3.Connection) -> None:
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(resumes)")}
    assert "nationality" not in columns


SENSITIVE_KEYS = (
    "nationality", "gender", "sex", "age", "birth_date", "birthday",
    "height", "weight", "marital_status", "military_service",
)


@pytest.mark.parametrize("user", [ADMIN, RECRUITER_A])
def test_detail_never_returns_sensitive_fields(client: TestClient, add_resume: ResumeFactory, user: int) -> None:
    rid = add_resume()
    res = get(client, rid, user)
    assert res.status_code == 200
    assert [k for k in SENSITIVE_KEYS if k in res.json()["resume"]] == []


def test_note_permissions(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    other = add_resume(job_id=JOB_B)
    assert post_note(client, other, "別人的", RECRUITER_A).status_code == 403
    assert post_note(client, 999, "不存在").status_code == 404


def test_missing_fields_follow_content_not_source() -> None:
    # 完整性（A10）：必要為姓名、最高學歷、應徵職缺；Email 與手機擇一。其他欄位不判斷
    from backend.features.resumes.detail import missing_fields

    full = {"name": "郭欣妤", "phone": "0912", "email": "a@example.com", "degree": "學士", "job_id": 1}
    assert missing_fields(full) == []
    assert missing_fields({**full, "phone": None, "email": None}) == ["Email 或手機"]
    assert missing_fields({**full, "phone": None, "email": None, "degree": ""}) == ["最高學歷", "Email 或手機"]
    assert missing_fields({**full, "job_id": None, "school": None, "major": ""}) == ["應徵職缺"]


def test_neighbors_follow_include_closed_like_the_list(client: TestClient, add_resume: ResumeFactory) -> None:
    # 前端網址用 include_closed=true：列表與上一份／下一份必須看到同一組履歷（已結案的也要算進去）
    open_a = add_resume(received_at="2026-12-03 09:00:00", match_result="符合", stage="待聯繫")
    closed_b = add_resume(
        received_at="2026-12-04 09:00:00", match_result="符合", stage="待聯繫", closed_at="2026-12-05 10:00:00",
        close_reason="未回覆", pre_close_match_result="符合", pre_close_stage="待聯繫",
    )
    open_c = add_resume(received_at="2026-12-05 09:00:00", match_result="符合", stage="待聯繫")
    params = {"include_closed": "true", "received_from": "2000-01-01"}
    # 預設排序為投遞日期新到舊：open_c（最新）→ closed_b（已結案，仍在列表中）→ open_a
    first = client.get(f"/api/resumes/{open_c}/neighbors", params=params, headers=as_user(ADMIN))
    assert first.json() == {"prev_id": None, "next_id": closed_b}
    middle = client.get(f"/api/resumes/{closed_b}/neighbors", params=params, headers=as_user(ADMIN))
    assert middle.json() == {"prev_id": open_c, "next_id": open_a}
