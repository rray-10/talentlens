// 載入中的統一外觀
import { Spin } from 'antd';

export function LoadingBlock() {
  return (
    <div
      style={{
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        minHeight: 200,
      }}
    >
      <Spin size="large" tip="載入中" />
    </div>
  );
}
