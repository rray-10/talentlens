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
      {/* antd 的 tip 只在包住內容時生效，因此 Spin 需包一個占位 div */}
      <Spin size="large" tip="載入中">
        <div style={{ minHeight: 120, minWidth: 200 }} />
      </Spin>
    </div>
  );
}
