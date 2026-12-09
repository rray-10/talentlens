# P04 履歷詳情 API（US-07、US-09 備註）
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import db
from backend.features.resumes.detail import html_to_text

from .conftest import ADMIN, JOB_B, MANAGER_A, MANAGER_B, RECRUITER_A, ResumeFactory, as_user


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


def test_not_found_and_login(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume()
    assert get(client, 999).status_code == 404
    assert get(client, 999).json()["code"] == "NOT_FOUND"
    assert client.get(f"/api/resumes/{rid}").status_code == 401


def test_recruiter_other_job_is_403(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=JOB_B)
    res = get(client, rid, RECRUITER_A)
    assert (res.status_code, res.json()["code"]) == (403, "FORBIDDEN")


def test_manager_only_forwarded_to_self(client: TestClient, add_resume: ResumeFactory, forward) -> None:
    mine = add_resume()
    not_mine = add_resume()
    forward(mine, MANAGER_A)
    forward(not_mine, MANAGER_B)
    assert get(client, mine, MANAGER_A).status_code == 200
    assert get(client, not_mine, MANAGER_A).status_code == 403


# ---------- 內容 ----------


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
    assert resume["recruiter"] == "林佳慧"
    assert resume["received_at"] == "2026-12-03T08:47:00+08:00"
    assert resume["applied_at"] == "2026-12-03T08:40:00+08:00"
    assert resume["parse_failed"] is False
    assert resume["english_name"] is None  # 未解析
    assert body["skills"] == ["Java", "Spring Boot"]
    assert [w["company"] for w in body["work_experiences"]] == ["○○科技", "舊公司"]  # 在職的排最前
    assert body["work_experiences"][0]["is_current"] is True
    assert body["languages"] == [
        {"language": "英文", "listening": "中", "speaking": None, "reading": "精通", "writing": None}
    ]
    assert body["can_edit"] is True
    assert body["next_statuses"] == ["未錄取"]
    assert body["notes"] == []
    assert conn.execute("SELECT is_read FROM resumes WHERE id = ?", (rid,)).fetchone()[0] == 1


def test_detail_never_returns_hidden_personal_fields(client: TestClient, add_resume: ResumeFactory) -> None:
    resume = get(client, add_resume()).json()["resume"]
    for hidden in ("gender", "age", "birth_date", "height", "weight", "marital_status", "military_service"):
        assert hidden not in resume


def test_unclassified_and_archived(client: TestClient, add_resume: ResumeFactory) -> None:
    rid = add_resume(job_id=None, archived_at="2026-12-05 10:00:00", archive_reason="不符資格", archived_by=ADMIN)
    body = get(client, rid).json()
    assert body["resume"]["job_title"] == "待指派"
    assert body["resume"]["recruiter"] is None
    assert body["resume"]["archive_reason"] == "不符資格"
    assert body["resume"]["archived_at"] == "2026-12-05T10:00:00+08:00"
    assert body["next_statuses"] == []  # 已封存不能變更狀態


def test_manager_view_is_read_only(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory, forward
) -> None:
    rid = add_resume(status="已轉寄主管")
    forward(rid, MANAGER_A)
    forward(rid, MANAGER_B)
    conn.execute("INSERT INTO notes (resume_id, author_id, content) VALUES (?, ?, '內部備註')", (rid, RECRUITER_A))
    conn.commit()
    body = get(client, rid, MANAGER_A).json()
    assert body["can_edit"] is False
    assert body["next_statuses"] == []
    assert body["notes"] is None  # 備註整塊不給用人主管
    assert [f["recipient"] for f in body["forwards"]] == ["黃建宏"]  # 只看到轉寄給自己的


def test_duplicate_link_only_when_accessible(client: TestClient, add_resume: ResumeFactory) -> None:
    visible_prev = add_resume()
    hidden_prev = add_resume(job_id=JOB_B)
    a = add_resume(duplicate_of=visible_prev)
    b = add_resume(duplicate_of=hidden_prev)
    assert get(client, a, RECRUITER_A).json()["duplicate_accessible"] is True
    body = get(client, b, RECRUITER_A).json()
    assert body["resume"]["duplicate_of"] == hidden_prev
    assert body["duplicate_accessible"] is False


def test_status_history_newest_first_with_operator(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory
) -> None:
    rid = add_resume()
    conn.execute(
        "UPDATE resumes SET status = '已轉寄主管', updated_by = NULL WHERE id = ?", (rid,)
    )
    conn.execute(
        "UPDATE status_history SET changed_at = '2026-12-03 10:02:00' WHERE resume_id = ? AND event = '狀態變更'", (rid,)
    )
    conn.execute(
        "UPDATE status_history SET changed_at = '2026-12-03 08:47:00' WHERE resume_id = ? AND event = '建立'", (rid,)
    )
    conn.commit()
    history = get(client, rid).json()["status_history"]
    assert [(h["event"], h["operator"], h["old_status"], h["new_status"]) for h in history] == [
        ("狀態變更", None, "待篩選", "已轉寄主管"),  # None＝系統
        ("建立", None, None, "待篩選"),
    ]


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


def test_neighbors_respect_filters_and_sort(client: TestClient, add_resume: ResumeFactory) -> None:
    a = add_resume(status="面試中", experience_min_years=1)
    add_resume(status="待篩選", experience_min_years=2)
    c = add_resume(status="面試中", experience_min_years=3)
    d = add_resume(status="面試中", experience_min_years=5)
    assert neighbors(client, c, status="面試中", sort="experience", order="asc") == (a, d)


def test_neighbors_when_current_no_longer_matches_filter(client: TestClient, add_resume: ResumeFactory) -> None:
    a = add_resume(received_at="2026-12-03 09:00:00")
    changed = add_resume(received_at="2026-12-02 09:00:00", status="未錄取")
    c = add_resume(received_at="2026-12-01 09:00:00")
    assert neighbors(client, changed, status="待篩選") == (a, c)


def test_neighbors_stay_in_scope(client: TestClient, add_resume: ResumeFactory) -> None:
    a = add_resume(received_at="2026-12-03 09:00:00")
    add_resume(received_at="2026-12-02 09:00:00", job_id=JOB_B)
    c = add_resume(received_at="2026-12-01 09:00:00")
    assert neighbors(client, a, RECRUITER_A) == (None, c)


def test_neighbors_archived_and_access(client: TestClient, add_resume: ResumeFactory) -> None:
    archived = add_resume(archived_at="2026-12-05 10:00:00", archive_reason="其他", archived_by=ADMIN)
    other = add_resume(job_id=JOB_B)
    assert neighbors(client, archived) == (None, None)
    assert client.get(f"/api/resumes/{other}/neighbors", headers=as_user(RECRUITER_A)).status_code == 403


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


def test_note_permissions(client: TestClient, add_resume: ResumeFactory, forward) -> None:
    rid = add_resume()
    forward(rid, MANAGER_A)
    other = add_resume(job_id=JOB_B)
    assert post_note(client, rid, "主管想留言", MANAGER_A).status_code == 403
    assert post_note(client, other, "別人的", RECRUITER_A).status_code == 403
    assert post_note(client, 999, "不存在").status_code == 404


def test_note_counts_characters_not_bytes(client: TestClient, add_resume: ResumeFactory) -> None:
    # 前端以 code point 計數，與後端 len() 一致：500 個 emoji 可送出、501 個不行
    rid = add_resume()
    assert post_note(client, rid, "😀" * 500).status_code == 201
    assert post_note(client, rid, "😀" * 501).json()["code"] == "NOTE_TOO_LONG"


# ---------- 用人主管：只看轉寄給自己的，全部唯讀 ----------


def test_manager_scope_across_detail_apis(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory, forward, data_dir: Path
) -> None:
    newest = add_resume(status="已轉寄主管", received_at="2026-12-03 09:00:00")
    middle = add_resume(status="已轉寄主管", received_at="2026-12-02 09:00:00", job_id=JOB_B)
    oldest = add_resume(status="面試中", received_at="2026-12-01 09:00:00")
    failed = add_resume(status="待篩選", received_at="2026-12-01 08:00:00")
    forward(newest, MANAGER_A)
    forward(middle, MANAGER_B)  # 轉給別的主管
    forward(oldest, MANAGER_A)
    forward(failed, MANAGER_A, "失敗")  # 寄送失敗不算

    # 上一份／下一份只在自己看得到的範圍裡移動，跳過轉給別人的
    assert neighbors(client, newest, MANAGER_A) == (None, oldest)
    assert neighbors(client, oldest, MANAGER_A) == (newest, None)
    for rid in (middle, failed):
        assert get(client, rid, MANAGER_A).status_code == 403
        assert client.get(f"/api/resumes/{rid}/neighbors", headers=as_user(MANAGER_A)).status_code == 403

    # 附件：自己的可以預覽，別人的 403
    (data_dir / "attachments" / "cv.pdf").write_bytes(b"%PDF")
    mine = add_attachment(conn, add_email(conn, newest), "cv.pdf", "attachments/cv.pdf")
    theirs = add_attachment(conn, add_email(conn, middle, message_id="m2"), "cv.pdf", "attachments/cv.pdf")
    assert client.get(f"/api/resumes/{newest}/attachments/{mine}", headers=as_user(MANAGER_A)).status_code == 200
    assert client.get(f"/api/resumes/{middle}/attachments/{theirs}", headers=as_user(MANAGER_A)).status_code == 403

    # 標記信件已讀不算修改，主管可以；但不能碰別人的
    assert client.post(f"/api/resumes/{newest}/emails/read", headers=as_user(MANAGER_A)).status_code == 204
    assert client.post(f"/api/resumes/{middle}/emails/read", headers=as_user(MANAGER_A)).status_code == 403


def test_manager_cannot_write_even_own_resume(client: TestClient, add_resume: ResumeFactory, forward) -> None:
    rid = add_resume(status="已轉寄主管")
    forward(rid, MANAGER_A)
    headers = as_user(MANAGER_A)
    writes = [
        client.patch(f"/api/resumes/{rid}/status", json={"status": "面試中"}, headers=headers),
        client.post("/api/resumes/batch-status", json={"ids": [rid], "status": "面試中"}, headers=headers),
        client.post(f"/api/resumes/{rid}/notes", json={"content": "留言"}, headers=headers),
    ]
    assert [res.status_code for res in writes] == [403, 403, 403]
    assert get(client, rid).json()["resume"]["status"] == "已轉寄主管"


# ---------- 敏感個資（CLAUDE.md 規則 5） ----------

SENSITIVE_KEYS = (
    "nationality", "gender", "sex", "age", "birth_date", "birthday",
    "height", "weight", "marital_status", "military_service",
)


@pytest.mark.parametrize("user", [ADMIN, RECRUITER_A, MANAGER_A])
def test_detail_never_returns_sensitive_fields(
    client: TestClient, conn: sqlite3.Connection, add_resume: ResumeFactory, forward, user: int
) -> None:
    rid = add_resume()
    conn.execute("UPDATE resumes SET nationality = ? WHERE id = ?", ("中華民國", rid))
    conn.commit()
    forward(rid, MANAGER_A)
    res = get(client, rid, user)
    assert res.status_code == 200
    resume = res.json()["resume"]
    assert [k for k in SENSITIVE_KEYS if k in resume] == []
    assert "中華民國" not in res.text
