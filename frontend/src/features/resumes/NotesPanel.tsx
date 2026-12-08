// P04 備註：列表（新到舊，不可編輯、刪除）與新增（最多 500 字）。用人主管整塊不渲染（由頁面控制）。
import { useState } from 'react';
import { Button, Input, List, Typography } from 'antd';
import { useMutation } from '@tanstack/react-query';
import { ApiError } from '../../api/client';
import { addResumeNote, type ResumeNote } from '../../api/resumes';
import { formatDateTime } from '../../lib/format';

export const NOTE_MAX_LENGTH = 500;

/** 依字元（code point）計算，與後端 Python len() 一致；emoji 算 1 字 */
function noteLength(text: string): number {
  return [...text.trim()].length;
}

export interface NotesPanelProps {
  resumeId: number;
  notes: ResumeNote[];
  /** 新增成功後呼叫，帶回新備註（頁面把它放到列表最上方再重新載入） */
  onAdded: (note: ResumeNote) => void;
}

export function NotesPanel({ resumeId, notes, onAdded }: NotesPanelProps) {
  const [text, setText] = useState('');
  const length = noteLength(text);
  const invalid = length === 0 || length > NOTE_MAX_LENGTH;

  const mutation = useMutation({
    mutationFn: (content: string) => addResumeNote(resumeId, content),
    onSuccess: (note) => {
      setText('');
      onAdded(note);
    },
  });

  const errorText =
    mutation.error === null
      ? null
      : mutation.error instanceof ApiError && mutation.error.status === 403
        ? '你沒有權限執行此操作'
        : mutation.error.message;

  return (
    <div>
      <List
        size="small"
        dataSource={notes}
        locale={{ emptyText: '尚無備註' }}
        renderItem={(note) => (
          <List.Item>
            <div style={{ width: '100%' }}>
              <div style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{note.content}</div>
              <Typography.Text type="secondary">
                {note.author}　{formatDateTime(note.created_at)}
              </Typography.Text>
            </div>
          </List.Item>
        )}
      />
      <div style={{ marginTop: 12 }}>
        <Input.TextArea
          value={text}
          autoSize={{ minRows: 3, maxRows: 8 }}
          placeholder="新增備註（最多 500 字）"
          aria-label="新增備註"
          status={length > NOTE_MAX_LENGTH ? 'error' : undefined}
          onChange={(event) => {
            setText(event.target.value);
            // 失敗時保留文字與錯誤；使用者開始修改後清掉舊的錯誤訊息
            if (mutation.isError) {
              mutation.reset();
            }
          }}
        />
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 8 }}>
          <Typography.Text type="danger">{errorText}</Typography.Text>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <Typography.Text type={length > NOTE_MAX_LENGTH ? 'danger' : 'secondary'}>
              {length}／{NOTE_MAX_LENGTH}
            </Typography.Text>
            <Button
              type="primary"
              disabled={invalid}
              loading={mutation.isPending}
              onClick={() => mutation.mutate(text.trim())}
            >
              新增備註
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
