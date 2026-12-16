# 用法：
#   .venv/bin/python -m backend.seed load    寫入種子資料（可重複執行；預設 200 筆履歷、300 筆歷史紀錄）
#   .venv/bin/python -m backend.seed clear         只移除種子履歷（帳號、職缺保留，可照常登入）
#   .venv/bin/python -m backend.seed clear --all   另外移除種子的職缺，並停用種子帳號
import argparse

from backend.seed import run


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m backend.seed", description="種子資料：寫入或清除")
    sub = parser.add_subparsers(dest="command", required=True)
    load_parser = sub.add_parser("load", help="寫入種子資料（可重複執行）")
    load_parser.add_argument("--resumes", type=int, default=200, help="種子履歷筆數，0 表示不寫入履歷（預設 200）")
    load_parser.add_argument("--history", type=int, default=300, help="種子歷史紀錄列數（預設 300）")
    clear_parser = sub.add_parser("clear", help="移除種子履歷；加 --all 另外移除職缺並停用種子帳號")
    clear_parser.add_argument("--all", action="store_true", help="完整清除：另外移除種子職缺，並停用種子帳號")
    args = parser.parse_args()
    try:
        if args.command == "load":
            report = run.load(resumes=args.resumes, history=args.history)
            print(f"種子資料版本：{report['version']}")
            for label in report["created"]:
                print(f"  新增 {label}")
            for label in report["existing"]:
                print(f"  已存在 {label}")
            if report.get("distribution"):
                print("\n種子履歷的判定分布（應徵，含已結案）：")
                for label, number in report["distribution"].items():
                    print(f"  {label:<10} {number}")
            if report.get("blacklist_hits"):
                print("\n比對到黑名單的種子履歷（可用來展示）：")
                for hit in report["blacklist_hits"]:
                    status = "已結案" if hit["closed_at"] else hit["match_result"]
                    print(f"  #{hit['id']:<6} {hit['name']:<8} 職缺：{hit['job_title'] or '待指派'}　狀態：{status}")
            if report["issued"]:
                print("\n新建立帳號的初始密碼（只顯示這一次）：")
                for role, email, password in report["issued"]:
                    print(f"  {role:<10} {email:<28} {password}")
        else:
            report = run.clear(full=args.all)
            print(f"種子資料版本：{report['version']}")
            for label in report["removed"]:
                print(f"  移除 {label}")
            for label in report["skipped"]:
                print(f"  略過 {label}")
            for email in report["deactivated"]:
                print(f"  停用 {email}")
    except Exception as error:  # 業務錯誤（ApiError）與檔案錯誤都以訊息呈現
        print(f"失敗：{getattr(error, 'message', error)}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
