# 用法：
#   .venv/bin/python -m backend.seed load    寫入種子資料（可重複執行）
#   .venv/bin/python -m backend.seed clear   移除種子的職缺與組別，並停用種子帳號
import sys

from backend.seed import run


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if command == "load":
            report = run.load()
            print(f"種子資料版本：{report['version']}")
            for label in report["created"]:
                print(f"  新增 {label}")
            for label in report["existing"]:
                print(f"  已存在 {label}")
            if report["issued"]:
                print("\n新建立帳號的初始密碼（只顯示這一次）：")
                for role, email, password in report["issued"]:
                    print(f"  {role:<10} {email:<28} {password}")
        elif command == "clear":
            report = run.clear()
            print(f"種子資料版本：{report['version']}")
            for label in report["removed"]:
                print(f"  移除 {label}")
            for label in report["skipped"]:
                print(f"  略過 {label}")
            for email in report["deactivated"]:
                print(f"  停用 {email}")
        else:
            print("用法：python -m backend.seed load | clear")
            raise SystemExit(2)
    except Exception as error:  # 業務錯誤（ApiError）與檔案錯誤都以訊息呈現
        print(f"失敗：{getattr(error, 'message', error)}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
