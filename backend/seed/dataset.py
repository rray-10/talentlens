# 開發用種子資料，版本 v1。所有人執行相同版本，資料才會一致。
# 來源：職缺說明（J01–J07）、規格書的組織與職缺截圖。
# 待確認：客服系統導入顧問的部門（目前放業務部）、業務部與行政部主管為示意帳號。
# 信箱一律使用 example.com，姓名為虛構，不含真實個資。
SEED_VERSION = "v2"

PEOPLE = [
    {"name": "測試招募專員", "email": "recruiter@example.com", "role": "recruiter", "department": None},
    {"name": "測試主管（研發部）", "email": "manager.rd@example.com", "role": "manager", "department": "研發部"},
    {"name": "測試主管（營運部）", "email": "manager.ops@example.com", "role": "manager", "department": "營運部"},
    {"name": "測試主管（業務部）", "email": "manager.sales@example.com", "role": "manager", "department": "業務部"},
    {"name": "測試主管（行政部）", "email": "manager.admin@example.com", "role": "manager", "department": "行政部"},
]

RECRUITER_EMAIL = "recruiter@example.com"

# 職缺：title 唯一；manager 以 email 指定；aliases 為 (來源, 平台原文)
JOBS = [
    {"title": "Java 後端工程師", "department": "研發部", "manager": "manager.rd@example.com",
     "aliases": [("104", "Java 後端工程師")]},
    {"title": "前端工程師", "department": "研發部", "manager": "manager.rd@example.com",
     "aliases": [("104", "前端工程師")]},
    {"title": "系統分析師", "department": "研發部", "manager": "manager.rd@example.com",
     "aliases": [("104", "系統分析師（SA）")]},
    {"title": "客服系統導入顧問", "department": "業務部", "manager": "manager.sales@example.com",
     "aliases": [("104", "客服系統導入顧問")]},
    {"title": "業務專員", "department": "業務部", "manager": "manager.sales@example.com",
     "aliases": [("104", "業務專員")]},
    {"title": "行政專員", "department": "行政部", "manager": "manager.admin@example.com",
     "aliases": [("104", "行政專員")]},
    {"title": "兼職客服專員", "department": "營運部", "manager": "manager.ops@example.com",
     "aliases": [("小雞上工", "兼職客服專員")]},
]


# 職缺條件（虛構範例，與 docs/specs/職缺條件範本（虛構範例）.xlsx 相同；正式條件由企業提供後以 Excel 匯入）
# (職缺, 類型, 條件種類, 條件內容)
CONDITIONS = [
    ("Java 後端工程師", "必要", "學歷", "大學以上"),
    ("Java 後端工程師", "必要", "技能關鍵字", "Java"),
    ("Java 後端工程師", "加分", "可配合排班", "平日晚上"),
    ("Java 後端工程師", "加分", "工作年資", "3 年以上"),
    ("前端工程師", "必要", "學歷", "大學以上"),
    ("前端工程師", "必要", "技能關鍵字", "React、TypeScript"),
    ("前端工程師", "加分", "語言", "英文 中"),
    ("系統分析師", "必要", "工作年資", "3 年以上"),
    ("系統分析師", "必要", "學歷", "大學以上"),
    ("系統分析師", "加分", "證照", "TOEIC 700"),
    ("客服系統導入顧問", "必要", "技能關鍵字", "客服系統"),
    ("客服系統導入顧問", "加分", "可配合排班", "平日白天"),
    ("客服系統導入顧問", "加分", "自由文字", "有標案經驗"),
    ("業務專員", "必要", "學歷", "高中（職）以上"),
    ("行政專員", "必要", "技能關鍵字", "Excel"),
    ("行政專員", "必要", "學歷", "專科以上"),
    ("兼職客服專員", "必要", "可配合排班", "週末"),
    ("兼職客服專員", "加分", "語言", "英文 初"),
]

# 職缺的 104 欄位（虛構範例）：類型、用人量、開缺日、上班地點、工作待遇（月薪或時薪）
# (職缺, 類型, 用人量, 開缺日, 上班地點, 待遇下限, 待遇上限, 單位)
JOB_DETAILS = [
    ("Java 後端工程師", "正職", 2, "2026-11-01", "台北市中正區", 60000, 90000, "月"),
    ("前端工程師", "正職", 1, "2026-11-10", "台北市信義區", 55000, 80000, "月"),
    ("系統分析師", "正職", 1, "2026-11-15", "新北市板橋區", 50000, 75000, "月"),
    ("客服系統導入顧問", "正職", 2, "2026-11-20", "台北市大安區", 45000, 60000, "月"),
    ("業務專員", "正職", 3, "2026-12-01", "桃園市中壢區", 40000, 55000, "月"),
    ("行政專員", "正職", 1, "2026-12-01", "台北市松山區", 36000, 42000, "月"),
    ("兼職客服專員", "兼職", 2, "2026-12-03", "台北市中山區", 190, 220, "時"),
]
