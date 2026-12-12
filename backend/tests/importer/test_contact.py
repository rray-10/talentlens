# 聯絡方式格式驗證（ARCHITECTURE 第 25 節）
from __future__ import annotations

import pytest

from backend.features.importer.contact import normalize_email, normalize_phone


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Ming.Wang@Example.com", "ming.wang@example.com"),
        ("  ａｂｃ@example.com ", "abc@example.com"),
        ("first.last+tag@sub.example.co.uk", "first.last+tag@sub.example.co.uk"),
    ],
)
def test_valid_email_is_normalized(raw: str, expected: str) -> None:
    assert normalize_email(raw) == (expected, None)


@pytest.mark.parametrize("raw", ["not-an-email", "a@b", "a..b@example.com", ".a@example.com", "a@-x.com", "a b@x.com", "a@x..com"])
def test_invalid_email_is_refused_with_reason(raw: str) -> None:
    value, reason = normalize_email(raw)
    assert value is None and reason and "Email" in reason


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0912-345-678", "0912345678"),
        ("0912 345 678", "0912345678"),
        ("+886 912-345-678", "0912345678"),
        ("(02) 2345-6789", "0223456789"),
        ("02-23456789", "0223456789"),
    ],
)
def test_valid_phone_is_digits_only(raw: str, expected: str) -> None:
    assert normalize_phone(raw) == (expected, None)


@pytest.mark.parametrize("raw", ["12345678", "0912345", "091234567890", "09123456789", "abc", "0912-345-67x"])
def test_invalid_phone_is_refused_with_reason(raw: str) -> None:
    value, reason = normalize_phone(raw)
    assert value is None and reason


def test_empty_values_are_none_without_reason() -> None:
    assert normalize_email("  ") == (None, None)
    assert normalize_phone(None) == (None, None)
