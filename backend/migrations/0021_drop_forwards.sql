-- 0021：移除寄出轉寄功能後的殘留。
-- 用人主管的可見範圍改為「自己是用人主管的職缺」（core/permissions.py），不再讀取轉寄紀錄。
-- 轉寄紀錄表 forwards（含其觸發器與索引）與依它定義的視圖 v_manager_resumes 一併刪除。
-- 刪除前：forwards 內沒有資料；若正式環境有資料，請先備份（見 docs/DEPLOY.md）。

DROP VIEW IF EXISTS v_manager_resumes;
DROP TABLE IF EXISTS forwards;
