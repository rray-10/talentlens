# 各來源解析器的共同輸出格式。所有管道（A/B/C/D、內推、自薦）都轉成這個樣子，後續寫入與評分只看這裡。
#
# 刻意沒有性別、年齡、出生日期、身高體重、婚姻、兵役、國籍、照片的欄位（CLAUDE.md 硬性規則 5）：
# 解析器看到這些資料直接丟掉，不會有地方可以放。
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class WorkExperience:
    company: str | None = None
    title: str | None = None
    start_month: str | None = None  # YYYY-MM
    end_month: str | None = None  # YYYY-MM；仍在職為 None
    is_current: bool = False
    employment_type: str | None = None  # 全職／兼職／實習（只用來算正職年資，schema 目前沒有這欄）
    industry: str | None = None
    company_size: str | None = None
    description: str | None = None


@dataclass
class Language:
    language: str
    listening: str | None = None
    speaking: str | None = None
    reading: str | None = None
    writing: str | None = None


@dataclass
class ParsedResume:
    source: str | None  # None：尚無來源（手動匯入的未支援格式），resumes.source 允許 NULL
    platform_title: str | None = None
    applied_at: str | None = None  # YYYY-MM-DD HH:MM:SS
    platform_code: str | None = None
    referrer: str | None = None
    # 基本資料
    name: str | None = None
    english_name: str | None = None
    email: str | None = None
    phone: str | None = None
    residence: str | None = None
    nationality: str | None = None  # schema 有此欄，但逐字稿列為不得用於評分；解析器一律不填
    employment_status: str | None = None
    # 求職條件
    work_type: str | None = None
    expected_salary: str | None = None
    salary_negotiable: bool | None = None
    expected_salary_amount: int | None = None  # 月薪（元）；時薪不換算
    available_date: str | None = None
    desired_location: str | None = None
    available_shifts: str | None = None
    contact_time: str | None = None
    # 學歷
    school: str | None = None
    major: str | None = None
    degree: str | None = None
    graduation_year: int | None = None
    other_education: str | None = None
    # 經歷
    experience_range: str | None = None
    experience_min_years: int | None = None  # 只算全職
    experiences: list[WorkExperience] = field(default_factory=list)
    # 能力
    skills: list[str] = field(default_factory=list)
    languages: list[Language] = field(default_factory=list)
    certificates: str | None = None
    driving_license: str | None = None
    links: str | None = None
    # 文字
    cover_letter: str | None = None
    autobiography: str | None = None
    # 自由格式解析不了（AI 未設定或失敗）：照樣建檔，標記待人工補填
    parse_failed: bool = False
    # 有資料但不完整，需要 HR 補填（自薦、平台簡短通知）
    manual_fill: bool = False
    # 給人看的提醒，例如「自傳疑似夾帶給 AI 的指令」
    warnings: list[str] = field(default_factory=list)
