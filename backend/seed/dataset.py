# 開發用種子資料，版本 v1。所有人執行相同版本，資料才會一致。
# 來源：職缺說明（J01–J07）、規格書的組織與職缺截圖。
# 待確認：客服系統導入顧問的部門（目前放業務部）、業務部與行政部主管為示意帳號。
# 信箱一律使用 example.com，姓名為虛構，不含真實個資。
SEED_VERSION = "v1"

TEAMS = [
    ("研發部", "後端組"),
    ("研發部", "前端組"),
]

PEOPLE = [
    {"name": "測試招募專員", "email": "recruiter@example.com", "role": "recruiter", "department": None},
    {"name": "測試主管（研發部）", "email": "manager.rd@example.com", "role": "manager", "department": "研發部"},
    {"name": "測試主管（營運部）", "email": "manager.ops@example.com", "role": "manager", "department": "營運部"},
    {"name": "測試主管（業務部）", "email": "manager.sales@example.com", "role": "manager", "department": "業務部"},
    {"name": "測試主管（行政部）", "email": "manager.admin@example.com", "role": "manager", "department": "行政部"},
]

RECRUITER_EMAIL = "recruiter@example.com"

# 職缺：title 唯一；team 為 None 表示不分組；manager 以 email 指定；aliases 為 (來源, 平台原文)
JOBS = [
    {"title": "Java 後端工程師", "department": "研發部", "team": "後端組", "manager": "manager.rd@example.com",
     "aliases": [("A 人力銀行", "Java 後端工程師")]},
    {"title": "前端工程師", "department": "研發部", "team": "前端組", "manager": "manager.rd@example.com",
     "aliases": [("A 人力銀行", "前端工程師")]},
    {"title": "系統分析師", "department": "研發部", "team": None, "manager": "manager.rd@example.com",
     "aliases": [("A 人力銀行", "系統分析師（SA）")]},
    {"title": "客服系統導入顧問", "department": "業務部", "team": None, "manager": "manager.sales@example.com",
     "aliases": [("A 人力銀行", "客服系統導入顧問")]},
    {"title": "業務專員", "department": "業務部", "team": None, "manager": "manager.sales@example.com",
     "aliases": [("A 人力銀行", "業務專員")]},
    {"title": "行政專員", "department": "行政部", "team": None, "manager": "manager.admin@example.com",
     "aliases": [("A 人力銀行", "行政專員")]},
    {"title": "兼職客服專員", "department": "營運部", "team": None, "manager": "manager.ops@example.com",
     "aliases": [("C 打工平台", "兼職客服專員")]},
]
