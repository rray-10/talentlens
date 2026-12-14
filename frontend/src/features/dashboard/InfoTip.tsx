// 統計定義的資訊提示：桌機 Hover、手機點擊、鍵盤 Focus 皆可開啟。
import { Tooltip } from 'antd';
import { Info } from 'lucide-react';

export function InfoTip({ text, label }: { text: string; label?: string }) {
  return (
    <Tooltip title={text} trigger={['hover', 'click', 'focus']}>
      <button
        type="button"
        aria-label={label ?? text}
        style={{ border: 0, background: 'transparent', padding: 0, marginLeft: 4, cursor: 'help', verticalAlign: 'middle', color: 'var(--tl-muted)' }}
      >
        <Info size={14} aria-hidden="true" />
      </button>
    </Tooltip>
  );
}
