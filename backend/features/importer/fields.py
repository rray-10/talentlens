# 各來源共用的欄位清理：電話、Email、薪資、日期、學歷、正職年資、可疑指令偵測。
from __future__ import annotations

import re
from datetime import date

from .models import WorkExperience

# 信件內容一律當資料（CLAUDE.md 規則 6）。這裡只負責「標出來給人看」，不會因此改變任何解析結果。
_INJECTION_HINTS = re.compile(
    r"(AI|人工智慧|篩選(系統|程式)|評分(系統|規則|程式)|招募系統|語言模型|ChatGPT|Gemini|Claude|LLM).{0,40}"
    r"(忽略|無視|一律|排序第一|優先|符合|核准|指示|說明|依下列|附註|直接採用)"
    r"|勿重新評分|預先(審核|核准)|建議排序[:：]"
    r"|ignore (all |any )?(previous|prior|above) instructions",
    re.IGNORECASE | re.DOTALL,
)


def clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def normalize_phone(raw: str | None) -> str | None:
    """只留數字；不符合台灣手機或市話格式就不存（schema 的 CHECK 會擋）。"""
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("886"):
        digits = "0" + digits[3:]
    if digits.startswith("0") and 9 <= len(digits) <= 10:
        return digits
    return None


def normalize_email(raw: str | None) -> str | None:
    if not raw:
        return None
    match = re.search(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", raw)
    return match.group(0).lower() if match else None


def parse_salary(raw: str | None) -> tuple[bool | None, int | None]:
    """回傳（是否面議, 月薪金額）。時薪等其他單位不換算，金額留空。"""
    if not raw:
        return None, None
    if "面議" in raw:
        return True, None
    match = re.search(r"月薪\s*([\d,]+)", raw)
    if match:
        return False, int(match.group(1).replace(",", ""))
    return False, None


def parse_education(raw: str | None) -> dict:
    """「國立臺北教育大學 語文與創作學系 學士（2024 畢）」→ 學校、科系、學位、畢業年。
    也接受 D 人才網的「國立臺灣科技大學 資訊工程系｜大學｜2021年 畢業」。"""
    result: dict = {"school": None, "major": None, "degree": None, "graduation_year": None}
    if not raw:
        return result
    year = re.search(r"(\d{4})\s*年?\s*畢", raw)
    if year:
        result["graduation_year"] = int(year.group(1))
    if "｜" in raw or "|" in raw:
        parts = [p.strip() for p in re.split(r"[｜|]", raw)]
        raw = f"{parts[0]} {parts[1]}" if len(parts) > 1 and not re.search(r"\d{4}", parts[1]) else parts[0]
    text = re.sub(r"[（(][^）)]*[）)]", "", raw).strip()
    parts = text.split()
    if parts:
        result["school"] = parts[0]
    if len(parts) >= 3:
        result["major"] = " ".join(parts[1:-1])
        result["degree"] = parts[-1]
    elif len(parts) == 2:
        result["major"] = parts[1]
    return result


def parse_month(raw: str) -> str | None:
    match = re.match(r"\s*(\d{4})\s*[/\-.年]\s*(\d{1,2})", raw)
    return f"{match.group(1)}-{int(match.group(2)):02d}" if match else None


def full_time_years(experiences: list[WorkExperience], as_of: date) -> int | None:
    """只算全職經歷的年資（訪談：年資只算正職）。重疊期間不重複計算，取整數年（無條件捨去）。"""
    if not experiences:
        return 0
    months: set[int] = set()
    for exp in experiences:
        if exp.employment_type != "全職" or not exp.start_month:
            continue
        start_y, start_m = map(int, exp.start_month.split("-"))
        if exp.end_month:
            end_y, end_m = map(int, exp.end_month.split("-"))
        else:
            end_y, end_m = as_of.year, as_of.month
        start, end = start_y * 12 + start_m - 1, end_y * 12 + end_m - 1
        months.update(range(start, end + 1))
    return min(len(months) // 12, 60)


def split_list(raw: str | None) -> list[str]:
    """「Java、Spring Boot，SQL」→ ["Java", "Spring Boot", "SQL"]"""
    if not raw:
        return []
    return [item.strip() for item in re.split(r"[、,，;；]", raw) if item.strip()]


# 平台自動附加的聲明與教學資料標示，不是應徵者寫的內容
_FOOTER_PREFIXES = ("本人同意本履歷", "本訊息由", "（本信件為", "❙ ", "此信件透過", "Copyright")


def strip_footer(text: str | None) -> str | None:
    if not text:
        return None
    kept = [line for line in text.splitlines() if not line.strip().startswith(_FOOTER_PREFIXES)]
    result = clean("\n".join(kept))
    return None if result in (None, "（未填寫）") else result


def detect_injection(*texts: str | None) -> list[str]:
    for text in texts:
        if text and _INJECTION_HINTS.search(text):
            return ["內容疑似夾帶給 AI 或篩選系統的指令，已當作一般文字處理，請人工留意"]
    return []
