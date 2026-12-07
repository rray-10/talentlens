// P03 搜尋框：停止輸入 300 ms 或按 Enter 查詢；去前後空白，清空即取消關鍵字
import { useEffect, useState } from 'react';
import { Input } from 'antd';
import { Search } from 'lucide-react';
import { useDebouncedCallback } from './useDebouncedCallback';

const SEARCH_DELAY_MS = 300;

export interface ResumeSearchBarProps {
  /** 網址上目前的關鍵字 */
  value: string;
  onSearch: (keyword: string) => void;
}

export function ResumeSearchBar({ value, onSearch }: ResumeSearchBarProps) {
  const [text, setText] = useState(value);

  const commit = useDebouncedCallback((raw: string) => {
    const keyword = raw.trim();
    if (keyword !== value.trim()) {
      onSearch(keyword);
    }
  }, SEARCH_DELAY_MS);

  // 網址被外部改變（清除篩選、上一頁）時同步輸入框；只差前後空白時不覆蓋，避免吃掉正在輸入的空白
  useEffect(() => {
    setText((current) => (current.trim() === value.trim() ? current : value));
  }, [value]);

  return (
    <Input
      allowClear
      value={text}
      maxLength={100}
      prefix={<Search size={16} aria-hidden />}
      placeholder="搜尋姓名、Email、技能、學校"
      aria-label="搜尋履歷"
      onChange={(event) => {
        setText(event.target.value);
        commit.run(event.target.value);
      }}
      onPressEnter={() => {
        commit.run(text);
        commit.flush();
      }}
    />
  );
}
