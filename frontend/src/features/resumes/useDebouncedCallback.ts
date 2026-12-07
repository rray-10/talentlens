// 停止呼叫 delay 毫秒後才執行；flush 立即執行尚未執行的那次（例如按 Enter），cancel 取消
import { useCallback, useEffect, useRef } from 'react';

export interface DebouncedCallback<A extends unknown[]> {
  run: (...args: A) => void;
  flush: () => void;
  cancel: () => void;
}

export function useDebouncedCallback<A extends unknown[]>(
  callback: (...args: A) => void,
  delay: number,
): DebouncedCallback<A> {
  const callbackRef = useRef(callback);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingRef = useRef<A | null>(null);

  useEffect(() => {
    callbackRef.current = callback;
  }, [callback]);

  const cancel = useCallback(() => {
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    pendingRef.current = null;
  }, []);

  const flush = useCallback(() => {
    const args = pendingRef.current;
    cancel();
    if (args !== null) {
      callbackRef.current(...args);
    }
  }, [cancel]);

  const run = useCallback(
    (...args: A) => {
      if (timerRef.current !== null) {
        clearTimeout(timerRef.current);
      }
      pendingRef.current = args;
      timerRef.current = setTimeout(flush, delay);
    },
    [delay, flush],
  );

  // 元件卸載時不再執行
  useEffect(() => cancel, [cancel]);

  return { run, flush, cancel };
}
