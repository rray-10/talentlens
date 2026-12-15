// 深淺模式：保存使用者選擇（localStorage），並套用到 antd 主題與 global.css 變數
import { createContext, useContext, useLayoutEffect, useMemo, useState, type ReactNode } from 'react';
import { ConfigProvider } from 'antd';
import zhTW from 'antd/locale/zh_TW';
import { buildTheme, getCssVariables, PALETTES, type ThemeMode } from './theme';

const STORAGE_KEY = 'talentlens-theme';

interface ThemeModeValue {
  mode: ThemeMode;
  toggleMode: () => void;
}

const ThemeModeContext = createContext<ThemeModeValue | null>(null);

/** 瀏覽器可能停用儲存空間（隱私模式等），讀寫失敗時退回淺色、不中斷畫面 */
function readStoredMode(): ThemeMode {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === 'dark' ? 'dark' : 'light';
  } catch {
    return 'light';
  }
}

function storeMode(mode: ThemeMode): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, mode);
  } catch {
    // 無法保存時只影響下次開啟的預設值
  }
}

export function ThemeModeProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<ThemeMode>(readStoredMode);

  useLayoutEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = mode;
    root.style.colorScheme = mode;
    Object.entries(getCssVariables(PALETTES[mode])).forEach(([name, value]) => {
      root.style.setProperty(name, value);
    });
  }, [mode]);

  const value = useMemo<ThemeModeValue>(
    () => ({
      mode,
      toggleMode: () => {
        const next: ThemeMode = mode === 'light' ? 'dark' : 'light';
        storeMode(next);
        setMode(next);
      },
    }),
    [mode],
  );

  return (
    <ThemeModeContext.Provider value={value}>
      <ConfigProvider locale={zhTW} theme={buildTheme(mode, PALETTES[mode])}>
        {children}
      </ConfigProvider>
    </ThemeModeContext.Provider>
  );
}

export function useThemeMode(): ThemeModeValue {
  const value = useContext(ThemeModeContext);
  if (value === null) {
    throw new Error('useThemeMode 必須在 ThemeModeProvider 內使用');
  }
  return value;
}
