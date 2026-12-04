// 錯誤面板：顯示錯誤訊息，有 onRetry 時顯示「重試」按鈕
import { Button, Result } from 'antd';

export interface ErrorPanelProps {
  message: string;
  onRetry?: () => void;
}

export function ErrorPanel({ message, onRetry }: ErrorPanelProps) {
  return (
    <Result
      status="error"
      title="發生錯誤"
      subTitle={message}
      extra={
        onRetry === undefined ? null : (
          <Button type="primary" onClick={onRetry}>
            重試
          </Button>
        )
      }
    />
  );
}
