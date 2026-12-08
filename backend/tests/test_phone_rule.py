import sqlite3

import pytest

from backend.db import get_conn, init_db


@pytest.fixture
def conn(db_path):
    init_db(db_path)
    c = get_conn(db_path)
    yield c
    c.close()


@pytest.mark.parametrize("phone", ["0912345678", "0212345678", "037123456", "0288887777"])
def test_taiwan_mobile_and_landline_are_accepted(conn, phone):
    conn.execute("INSERT INTO resumes (received_at, phone) VALUES ('2026-12-08 10:00:00', ?)", (phone,))


@pytest.mark.parametrize("phone", ["0912-345678", "+886912345678", "12345", "09123456789", "abc1234567"])
def test_non_digit_foreign_or_bad_length_is_rejected(conn, phone):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO resumes (received_at, phone) VALUES ('2026-12-08 10:00:00', ?)", (phone,))
