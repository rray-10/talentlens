# 密碼與權杖工具（平台層，只有欣芮修改）
import hashlib
import secrets
import string
from functools import lru_cache

import bcrypt

BCRYPT_ROUNDS = 12
# bcrypt 只使用前 72 bytes；超過的密碼一律視為錯誤，避免被截斷後誤判
MAX_PASSWORD_BYTES = 72
MIN_PASSWORD_LENGTH = 12


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    encoded = password.encode("utf-8")
    if len(encoded) > MAX_PASSWORD_BYTES:
        return False
    try:
        return bcrypt.checkpw(encoded, password_hash.encode("utf-8"))
    except ValueError:
        return False


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    """帳號不存在時仍做一次雜湊比對，讓回應時間與帳號存在時接近，避免被用來探測帳號。"""
    return hash_password("dummy-password-for-timing-only")


def verify_dummy(password: str) -> None:
    verify_password(password, _dummy_hash())


def generate_password(length: int = 16) -> str:
    """系統產生的隨機密碼，保證同時含英文與數字；只顯示一次，不存明文。"""
    alphabet = string.ascii_letters + string.digits
    while True:
        candidate = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c.isalpha() for c in candidate) and any(c.isdigit() for c in candidate):
            return candidate


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Session token 只存雜湊。token 本身是高熵隨機值，用 SHA-256 即可。"""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
