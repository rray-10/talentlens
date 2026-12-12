# 匯入結果摘要的文字：不可出現「#None」，未建立履歷時要說明原因
from __future__ import annotations

from backend.features.importer.service import DUPLICATE, SKIPPED, _classify
from backend.features.importer.store import ImportResult


def test_already_processed_without_resume_does_not_show_none() -> None:
    outcome, detail = _classify(ImportResult("m1", "已處理過", resume_id=None, note="非應徵信"))
    assert outcome == DUPLICATE
    assert "None" not in detail
    assert "非應徵信" in detail


def test_already_processed_with_resume_names_it() -> None:
    outcome, detail = _classify(ImportResult("m1", "已處理過", resume_id=7, note="應徵"))
    assert outcome == DUPLICATE
    assert detail == "此信件已匯入過（應徵），對應履歷 #7"


def test_already_attached_followup_says_so() -> None:
    outcome, detail = _classify(ImportResult("m3", "已處理過", resume_id=6, note="追問"))
    assert outcome == DUPLICATE
    assert detail == "此追問信先前已掛回履歷 #6，本次未重複寫入"


def test_non_applicant_mail_is_skipped_with_subject() -> None:
    outcome, detail = _classify(ImportResult("m2", "非應徵信", note="週報"))
    assert outcome == SKIPPED
    assert "週報" in detail
