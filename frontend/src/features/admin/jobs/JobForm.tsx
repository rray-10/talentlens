// 職缺表單（P07）：新增與編輯共用，展開於列表上方，同時只開一份（由頁面控制）。
import { useState } from 'react';
import { Alert, Button, Card, Form, Input, Select, Space } from 'antd';
import { Plus, Trash2 } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { ApiError } from '../../../api/client';
import { jobsApi, SOURCE_OPTIONS, type JobDetail, type JobInput } from '../../../api/jobs';
import { lookupApi } from '../../../api/lookup';

const SERVER_BUSY = '系統忙碌，請稍後再試';

interface JobFormValues {
  title: string;
  department_id?: number;
  team_id?: number | null;
  recruiter_id?: number;
  hiring_manager_id?: number;
  aliases?: { source?: string; platform_title?: string }[];
}

export interface JobFormProps {
  mode: 'create' | 'edit';
  initial?: JobDetail;
  onSaved: (rematched: number) => void;
  onCancel: () => void;
  onDirtyChange: (dirty: boolean) => void;
}

export function JobForm({ mode, initial, onSaved, onCancel, onDirtyChange }: JobFormProps) {
  const [form] = Form.useForm<JobFormValues>();
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const departmentId = Form.useWatch('department_id', form);
  const recruiterId = Form.useWatch('recruiter_id', form);

  const departments = useQuery({ queryKey: ['lookup', 'departments'], queryFn: lookupApi.departments, staleTime: 300_000 });
  const teams = useQuery({ queryKey: ['lookup', 'teams'], queryFn: lookupApi.teams, staleTime: 300_000 });
  const recruiters = useQuery({ queryKey: ['lookup', 'recruiters'], queryFn: lookupApi.recruiters, staleTime: 300_000 });
  const managers = useQuery({ queryKey: ['lookup', 'managers'], queryFn: lookupApi.managers, staleTime: 300_000 });

  const teamOptions = (teams.data?.items ?? [])
    .filter((team) => team.department_id === departmentId)
    .map((team) => ({ value: team.id, label: team.name }));

  const originalRecruiterId = initial?.recruiter_id;
  const recruiterChanged = mode === 'edit' && recruiterId !== undefined && recruiterId !== originalRecruiterId;

  const handleFinish = async () => {
    setErrorMessage(null);
    const values = form.getFieldsValue(true) as JobFormValues;
    const aliases = (values.aliases ?? [])
      .filter((a) => a.source !== undefined && (a.platform_title ?? '').trim() !== '')
      .map((a) => ({ source: a.source as JobInput['aliases'][number]['source'], platform_title: (a.platform_title ?? '').trim() }));
    const input: JobInput = {
      title: values.title.trim(),
      department_id: values.department_id ?? null,
      team_id: values.team_id ?? null,
      recruiter_id: values.recruiter_id ?? null,
      hiring_manager_id: values.hiring_manager_id ?? null,
      aliases,
    };

    setSubmitting(true);
    try {
      if (mode === 'create') {
        await jobsApi.create(input);
        onSaved(0);
      } else if (initial !== undefined) {
        const result = await jobsApi.update(initial.id, input);
        onSaved(result.job.rematched ?? 0);
      }
    } catch (error) {
      setErrorMessage(error instanceof ApiError ? error.message : SERVER_BUSY);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card size="small" title={mode === 'create' ? '新增職缺' : `編輯職缺：${initial?.title ?? ''}`} style={{ marginBottom: 16 }}>
      {errorMessage !== null ? <Alert type="error" showIcon message={errorMessage} style={{ marginBottom: 16 }} /> : null}
      {recruiterChanged ? (
        <Alert
          type="warning"
          showIcon
          message="更換負責人後，此職缺所有履歷（含已封存）立即改由新負責人查看，原負責人不再看得到。"
          style={{ marginBottom: 16 }}
        />
      ) : null}

      <Form<JobFormValues>
        form={form}
        layout="vertical"
        autoComplete="off"
        initialValues={
          initial !== undefined
            ? {
                title: initial.title,
                department_id: initial.department_id,
                team_id: initial.team_id,
                recruiter_id: initial.recruiter_id,
                hiring_manager_id: initial.hiring_manager_id,
                aliases: initial.aliases.map((a) => ({ source: a.source, platform_title: a.platform_title })),
              }
            : { aliases: [] }
        }
        onValuesChange={(changed) => {
          if ('department_id' in changed) {
            // 換部門時清掉組別，避免組別不屬於新部門
            form.setFieldValue('team_id', undefined);
          }
          onDirtyChange(form.isFieldsTouched());
        }}
        onFinish={handleFinish}
      >
        <Form.Item name="title" label="職缺名稱" rules={[{ required: true, whitespace: true, message: '請輸入職缺名稱' }, { max: 50, message: '職缺名稱最多 50 字' }]}>
          <Input />
        </Form.Item>

        <Space align="start" size="large" wrap>
          <Form.Item name="department_id" label="部門" rules={[{ required: true, message: '請選擇部門' }]} style={{ minWidth: 200 }}>
            <Select
              placeholder="請選擇部門"
              loading={departments.isPending}
              options={(departments.data?.items ?? []).map((d) => ({ value: d.id, label: d.name }))}
            />
          </Form.Item>
          <Form.Item name="team_id" label="組別（可選）" style={{ minWidth: 200 }}>
            <Select
              allowClear
              placeholder={departmentId === undefined ? '請先選部門' : '不分組別'}
              disabled={departmentId === undefined}
              options={teamOptions}
            />
          </Form.Item>
          <Form.Item name="recruiter_id" label="負責招募（招募專員）" rules={[{ required: true, message: '請選擇負責招募' }]} style={{ minWidth: 220 }}>
            <Select
              placeholder="請選擇招募專員"
              loading={recruiters.isPending}
              options={(recruiters.data?.items ?? []).map((r) => ({ value: r.id, label: r.name }))}
            />
          </Form.Item>
          <Form.Item name="hiring_manager_id" label="用人主管（轉寄預設收件人）" rules={[{ required: true, message: '請選擇用人主管' }]} style={{ minWidth: 260 }}>
            <Select
              placeholder="請選擇用人主管"
              loading={managers.isPending}
              options={(managers.data?.items ?? []).map((m) => ({
                value: m.id,
                label: m.department ? `${m.name}（${m.department}）` : m.name,
              }))}
            />
          </Form.Item>
        </Space>

        <Form.List name="aliases">
          {(fields, { add, remove }) => (
            <div style={{ marginBottom: 16 }}>
              <div style={{ marginBottom: 8, fontWeight: 600 }}>平台職缺名稱對照</div>
              {fields.map((field) => (
                <Space key={field.key} align="baseline" style={{ display: 'flex', marginBottom: 8 }}>
                  <Form.Item name={[field.name, 'source']} rules={[{ required: true, message: '請選擇來源' }]} style={{ width: 180, marginBottom: 0 }}>
                    <Select placeholder="來源" options={SOURCE_OPTIONS.map((s) => ({ value: s, label: s }))} />
                  </Form.Item>
                  <Form.Item name={[field.name, 'platform_title']} rules={[{ required: true, whitespace: true, message: '請輸入平台職缺名稱' }]} style={{ width: 420, marginBottom: 0 }}>
                    <Input placeholder="平台上的原文，例如：全職-Java後端工程師｜台北" maxLength={100} />
                  </Form.Item>
                  <Button type="text" danger icon={<Trash2 size={16} aria-hidden="true" />} onClick={() => remove(field.name)} aria-label="刪除此對照" />
                </Space>
              ))}
              <Button type="dashed" icon={<Plus size={16} aria-hidden="true" />} onClick={() => add({ source: undefined, platform_title: '' })}>
                新增一筆對照
              </Button>
              <div style={{ marginTop: 8, color: 'var(--tl-muted)', fontSize: 13 }}>
                原文需與信件或平台上的名稱一致（只去前後空白）。系統會以正規化後的名稱比對，名稱不同的來源也能對應。沒有對照的履歷會進待指派。
              </div>
            </div>
          )}
        </Form.List>

        <Space>
          <Button type="primary" htmlType="submit" disabled={submitting} loading={submitting}>
            {submitting ? '儲存中…' : '儲存'}
          </Button>
          <Button onClick={onCancel} disabled={submitting}>
            取消
          </Button>
        </Space>
      </Form>
    </Card>
  );
}
