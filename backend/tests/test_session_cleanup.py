from datetime import timedelta

from backend.core import clock
from backend.core.session import purge_expired_sessions


def _insert(conn, token_hash, user_id, last_seen, revoked_at=None, reason=None):
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, last_seen_at, revoked_at, revoke_reason)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (token_hash, user_id, last_seen, last_seen, revoked_at, reason),
    )


def test_purge_removes_only_sessions_past_retention(conn, make_user):
    uid = make_user("sess-clean@example.com", role="manager")
    old = clock.fmt(clock.now() - timedelta(days=30))     # 超過保留期間
    recent = clock.fmt(clock.now() - timedelta(hours=1))  # 仍在保留期間內
    _insert(conn, "old-revoked", uid, recent, revoked_at=old, reason="登出")
    _insert(conn, "old-idle", uid, old)
    _insert(conn, "recent-revoked", uid, recent, revoked_at=recent, reason="閒置逾時")
    _insert(conn, "recent-active", uid, recent)
    conn.commit()

    removed = purge_expired_sessions(conn)

    remaining = {r[0] for r in conn.execute("SELECT token_hash FROM sessions").fetchall()}
    assert removed == 2
    assert remaining == {"recent-revoked", "recent-active"}


def test_purge_keeps_user_accounts_and_access_logs(conn, make_user):
    uid = make_user("sess-keep@example.com", role="manager")
    _insert(conn, "to-delete", uid, clock.fmt(clock.now() - timedelta(days=60)))
    conn.commit()
    before = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    purge_expired_sessions(conn)
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == before
