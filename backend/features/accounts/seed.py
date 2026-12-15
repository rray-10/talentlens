# 種子帳號：第一次部署時建立系統管理員（可選擇加上示範帳號）。
# 密碼由系統隨機產生，只會印在終端機一次，不寫入任何檔案。
# 用法：
#   .venv/bin/python -m backend.features.accounts.seed --name 系統管理員 --email admin@example.com [--demo]
#   .venv/bin/python -m backend.features.accounts.seed reset-password --email admin@example.com   （緊急重設，只能在伺服器本機執行）
import argparse
import sys
from pathlib import Path
from typing import List, Tuple

from backend.db import DB_PATH, get_conn, init_db
from backend.features.accounts import service

DEMO_ACCOUNTS = (
    ("示範招募專員", "recruiter@demo.local", "recruiter", None),
    ("示範用人主管", "manager@demo.local", "manager", "研發部"),  # 部門名稱，執行時換成 id
)


def seed(name: str, email: str, demo: bool, path=DB_PATH) -> List[Tuple[str, str, str]]:
    init_db(path)
    conn = get_conn(path)
    issued = []
    try:
        result = service.create_account(conn, None, name, email, "admin", None)
        issued.append((result["user"]["email"], result["user"]["role"], result["initial_password"]))
        if demo:
            for demo_name, demo_email, role, department in DEMO_ACCOUNTS:
                department_id = None
                if department is not None:
                    row = conn.execute("SELECT id FROM departments WHERE name = ?", (department,)).fetchone()
                    department_id = row["id"]
                result = service.create_account(conn, None, demo_name, demo_email, role, department_id)
                issued.append((result["user"]["email"], result["user"]["role"], result["initial_password"]))
    finally:
        conn.close()
    return issued


def emergency_reset_password(email: str, path: Path = DB_PATH) -> Tuple[str, str]:
    """緊急重設：產生新的隨機密碼，撤銷該帳號所有登入，並解除鎖定。回傳 (email, 新密碼)。
    不會建立資料庫；資料庫不存在時直接報錯。"""
    if not path.exists():
        raise FileNotFoundError(f"找不到資料庫：{path}")
    conn = get_conn(path)
    try:
        row = conn.execute("SELECT id, email FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
        if row is None:
            raise ValueError(f"找不到帳號：{email}")
        result = service.reset_password(conn, None, row["id"])
        return result["user"]["email"], result["initial_password"]
    finally:
        conn.close()


def _reset_main(argv: List[str]) -> None:
    parser = argparse.ArgumentParser(prog="seed reset-password", description="緊急重設密碼（密碼只顯示一次）")
    parser.add_argument("--email", required=True)
    args = parser.parse_args(argv)
    try:
        email, password = emergency_reset_password(args.email)
    except (FileNotFoundError, ValueError) as error:
        print(f"失敗：{error}")
        raise SystemExit(1)
    print(f"已重設 {email} 的密碼，所有登入已登出，鎖定已解除。")
    print(f"新密碼：{password}")
    print("（密碼只會顯示這一次，請立即交給帳號擁有人。）")


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "reset-password":
        _reset_main(sys.argv[2:])
        return
    parser = argparse.ArgumentParser(description="建立種子帳號（密碼只顯示一次）")
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--demo", action="store_true", help="另外建立招募專員與用人主管示範帳號")
    args = parser.parse_args()

    for email, role, password in seed(args.name, args.email, args.demo):
        print(f"{role:<10} {email:<28} 初始密碼：{password}")
    print("（密碼只會顯示這一次，請立即交給帳號擁有人，之後無法再查看。）")


if __name__ == "__main__":
    main()
