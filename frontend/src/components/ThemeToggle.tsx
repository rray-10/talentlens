// 深淺模式切換按鈕
import { Button, Tooltip } from 'antd';
import { Moon, Sun } from 'lucide-react';
import { useThemeMode } from '../app/ThemeModeProvider';

export function ThemeToggle() {
  const { mode, toggleMode } = useThemeMode();
  const label = mode === 'light' ? '切換為深色模式' : '切換為淺色模式';
  const Icon = mode === 'light' ? Moon : Sun;

  return (
    <Tooltip title={label} placement="bottomRight">
      <Button
        className="tl-theme-toggle"
        aria-label={label}
        icon={<Icon size={18} aria-hidden="true" />}
        onClick={toggleMode}
      />
    </Tooltip>
  );
}
