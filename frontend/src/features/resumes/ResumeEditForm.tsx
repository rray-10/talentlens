// P04 履歷人工編輯：所有解析欄位都可以填寫（自傳、求職信除外），一次儲存。
// 只送出有變動的欄位；後端會檢查格式、結案後唯讀、並把人工修改過的欄位記下來（重新匯入不覆蓋）。
import { useState } from 'react';
import { Button, Checkbox, Col, DatePicker, Form, Input, InputNumber, Row, Select, Space, Tag, Typography, message } from 'antd';
import { MinusCircleOutlined, PlusOutlined } from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import dayjs, { type Dayjs } from 'dayjs';
import { assignResumeJob, saveResumeFields, type LanguageSkill, type ResumeDetail, type WorkExperience } from '../../api/resumes';
import { lookupApi } from '../../api/lookup';
import { ApiError } from '../../api/client';

const WORK_TYPES = ['正職', '兼職', '實習'];

// 完整性（A10）：必填為姓名、最高學歷、應徵職缺；Email 與手機擇一。標示在欄位名稱旁，不阻擋部分儲存；
// 全部齊全後，履歷資料不完整的標記會自動清除，才會進入職缺配對。
const REQUIRED_TEXT_KEYS = ['name', 'degree'];
const EITHER_TEXT_KEYS = ['email', 'phone'];

function requiredLabel(text: string, tag = '必填') {
  return (
    <Space size={4}>
      {text}
      <Tag color="blue">{tag}</Tag>
    </Space>
  );
}

function fieldLabel(key: string, text: string) {
  if (REQUIRED_TEXT_KEYS.includes(key)) return requiredLabel(text);
  if (EITHER_TEXT_KEYS.includes(key)) return requiredLabel(text, 'Email 或手機擇一');
  return text;
}

const TEXT_FIELDS: { key: string; label: string; multiline?: boolean }[] = [
  { key: 'name', label: '姓名' },
  { key: 'english_name', label: '英文姓名' },
  { key: 'email', label: 'Email' },
  { key: 'phone', label: '手機' },
  { key: 'residence', label: '居住地' },
  { key: 'employment_status', label: '就業狀態' },
  { key: 'expected_salary', label: '希望待遇' },
  { key: 'available_date', label: '可上班日' },
  { key: 'desired_location', label: '希望工作地點' },
  { key: 'available_shifts', label: '可排班時段' },
  { key: 'contact_time', label: '聯絡時段' },
  { key: 'school', label: '學校' },
  { key: 'major', label: '科系' },
  { key: 'degree', label: '最高學歷' },
  { key: 'other_education', label: '其他進修', multiline: true },
  { key: 'experience_range', label: '總年資（例如 3~4年）' },
  { key: 'certificates', label: '證照', multiline: true },
  { key: 'driving_license', label: '駕照' },
  { key: 'links', label: '個人連結（每行一個網址）', multiline: true },
];

interface WorkRow extends Omit<WorkExperience, 'start_month' | 'end_month'> {
  start_month: Dayjs | null;
  end_month: Dayjs | null;
}

type FormValues = Record<string, unknown> & {
  job_id?: number | null;
  work_type?: string | null;
  graduation_year?: number | null;
  skills?: string[];
  /** 表單內月份為 Dayjs（月份選擇器），送出時轉回 YYYY-MM */
  work_experiences?: WorkRow[];
  languages?: LanguageSkill[];
};

/** YYYY-MM → Dayjs（空值為 null） */
function monthValue(value: string | null): Dayjs | null {
  return value ? dayjs(value, 'YYYY-MM') : null;
}

function initialValues(detail: ResumeDetail): FormValues {
  const r = detail.resume;
  const values: FormValues = {
    job_id: r.job_id,
    work_type: r.work_type,
    graduation_year: r.graduation_year,
    skills: [...detail.skills],
    work_experiences: detail.work_experiences.map((w) => ({
      ...w,
      start_month: monthValue(w.start_month),
      end_month: monthValue(w.end_month),
    })) as unknown as WorkRow[],
    languages: detail.languages.map((l) => ({ ...l })),
  };
  for (const field of TEXT_FIELDS) {
    values[field.key] = (r as unknown as Record<string, unknown>)[field.key] ?? null;
  }
  return values;
}

/** 空字串與 null 視為相同；陣列與物件以 JSON 比較 */
function same(a: unknown, b: unknown): boolean {
  const blank = (v: unknown) => v === null || v === undefined || v === '';
  if (blank(a) && blank(b)) return true;
  return JSON.stringify(a) === JSON.stringify(b);
}

const WORK_KEYS = ['company', 'title', 'start_month', 'end_month', 'is_current', 'industry', 'company_size', 'description'];
const LANGUAGE_KEYS = ['language', 'listening', 'speaking', 'reading', 'writing'];

/** 欄位順序固定、空字串視為 null，讓比對與送出的格式一致 */
function pick(item: Record<string, unknown>, keys: string[]): Record<string, unknown> {
  return Object.fromEntries(keys.map((k) => [k, item[k] === '' || item[k] === undefined ? null : item[k]]));
}

/** 表單的工作經歷轉成送出的格式（月份轉字串；在職者沒有結束月；完全空白的一列不送） */
function workListForSave(items: WorkRow[] | undefined): Record<string, unknown>[] {
  return (items ?? [])
    .map((w) => pick({
      ...w,
      start_month: w.start_month ? w.start_month.format('YYYY-MM') : null,
      end_month: w.is_current || !w.end_month ? null : w.end_month.format('YYYY-MM'),
      is_current: Boolean(w.is_current),
    } as Record<string, unknown>, WORK_KEYS))
    .filter((w) => w.company !== null || w.title !== null || w.start_month !== null || w.description !== null
      || w.industry !== null || w.company_size !== null);
}

function languageListForSave(items: LanguageSkill[] | undefined): Record<string, unknown>[] {
  return (items ?? [])
    .map((l) => pick(l as unknown as Record<string, unknown>, LANGUAGE_KEYS))
    .filter((l) => l.language !== null);
}

/** detail 的工作經歷轉成與送出相同的格式（用來比對是否有變動） */
function workListFromDetail(items: WorkExperience[]): Record<string, unknown>[] {
  return items.map((w) => pick(w as unknown as Record<string, unknown>, WORK_KEYS));
}

function languageListFromDetail(items: LanguageSkill[]): Record<string, unknown>[] {
  return items.map((l) => pick(l as unknown as Record<string, unknown>, LANGUAGE_KEYS));
}

export function ResumeEditForm({ detail, onDone, onCancel }: {
  detail: ResumeDetail;
  onDone: () => void;
  onCancel: () => void;
}) {
  const [form] = Form.useForm<FormValues>();
  const queryClient = useQueryClient();
  const [saving, setSaving] = useState(false);
  const base = initialValues(detail);
  // 應徵職缺只能選開放中的職缺（目前的職缺即使已關閉仍保留，避免無法顯示）
  const jobsQuery = useQuery({ queryKey: ['lookup-jobs'], queryFn: lookupApi.jobs });
  const jobOptions = (jobsQuery.data?.items ?? [])
    .filter((j) => j.is_open || j.id === detail.resume.job_id)
    .map((j) => ({ value: j.id, label: j.is_open ? j.title : `${j.title}（已關閉）`, disabled: !j.is_open }));
  // 比對用的原始值（與送出的格式相同）
  const original: Record<string, unknown> = {
    ...base,
    work_experiences: workListFromDetail(detail.work_experiences),
    languages: languageListFromDetail(detail.languages),
  };

  const save = async () => {
    const all = form.getFieldsValue(true) as FormValues;
    const changes: Record<string, unknown> = {};
    for (const key of Object.keys(base)) {
      // 應徵職缺走指派流程，不放進一般欄位的儲存
      if (key === 'job_id') continue;
      const next = key === 'work_experiences' ? workListForSave(all.work_experiences)
        : key === 'languages' ? languageListForSave(all.languages)
        : key === 'skills' ? (all.skills ?? []).map((s) => s.trim()).filter((s) => s !== '')
        : all[key];
      if (!same(next, original[key])) changes[key] = next;
    }
    const jobId = all.job_id ?? null;
    const jobChanged = jobId !== null && jobId !== detail.resume.job_id;
    if (Object.keys(changes).length === 0 && !jobChanged) {
      void message.info('沒有變更');
      onCancel();
      return;
    }
    setSaving(true);
    try {
      if (jobChanged && jobId !== null) {
        const assigned = await assignResumeJob(detail.resume.id, jobId);
        if (assigned.merged_from !== undefined) {
          // 同一人在該職缺已有履歷：已併入既有履歷，這份不再儲存其他變更
          void message.success('已併入該職缺的既有履歷');
          void queryClient.invalidateQueries({ queryKey: ['resumes'] });
          onDone();
          return;
        }
      }
      if (Object.keys(changes).length === 0) {
        void message.success('已指派應徵職缺');
        void queryClient.invalidateQueries({ queryKey: ['resumes'] });
        onDone();
        return;
      }
      const result = await saveResumeFields(detail.resume.id, changes);
      void message.success(`已儲存（${result.changed.length} 個欄位）`);
      void queryClient.invalidateQueries({ queryKey: ['resumes'] });
      onDone();
    } catch (e) {
      void message.error(e instanceof ApiError ? e.message : '儲存失敗，請稍後再試');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Form form={form} layout="vertical" initialValues={base}>
      <Typography.Title level={5} style={{ marginTop: 0 }}>基本資料與求職條件</Typography.Title>
      <Row gutter={16}>
        {TEXT_FIELDS.slice(0, 6).map((f) => (
          <Col xs={24} md={12} key={f.key}>
            <Form.Item name={f.key} label={fieldLabel(f.key, f.label)}>
              <Input />
            </Form.Item>
          </Col>
        ))}
        <Col xs={24} md={12}>
          <Form.Item name="job_id" label={requiredLabel('應徵職缺')}>
            <Select showSearch optionFilterProp="label" placeholder="選擇開放中的職缺" options={jobOptions} loading={jobsQuery.isLoading} />
          </Form.Item>
        </Col>
        <Col xs={24} md={12}>
          <Form.Item name="work_type" label="工作性質">
            <Select allowClear options={WORK_TYPES.map((v) => ({ value: v, label: v }))} />
          </Form.Item>
        </Col>
        {TEXT_FIELDS.slice(6, 11).map((f) => (
          <Col xs={24} md={12} key={f.key}>
            <Form.Item name={f.key} label={fieldLabel(f.key, f.label)}>
              <Input />
            </Form.Item>
          </Col>
        ))}
      </Row>

      <Typography.Title level={5}>學歷</Typography.Title>
      <Row gutter={16}>
        {TEXT_FIELDS.slice(11, 14).map((f) => (
          <Col xs={24} md={12} key={f.key}>
            <Form.Item name={f.key} label={fieldLabel(f.key, f.label)}>
              <Input />
            </Form.Item>
          </Col>
        ))}
        <Col xs={24} md={12}>
          <Form.Item name="graduation_year" label="畢業年份">
            <InputNumber min={1950} max={2100} precision={0} style={{ width: '100%' }} />
          </Form.Item>
        </Col>
        <Col xs={24}><Form.Item name="other_education" label="其他進修"><Input.TextArea rows={2} /></Form.Item></Col>
      </Row>

      <Typography.Title level={5}>經歷</Typography.Title>
      <Form.Item name="experience_range" label="總年資（例如 3~4年）"><Input /></Form.Item>
      <Typography.Paragraph style={{ marginBottom: 8 }}>工作經歷</Typography.Paragraph>
      <Form.List name="work_experiences">
        {(fields, { add, remove }) => (
          <Space direction="vertical" style={{ width: '100%' }} size={8}>
            {fields.map((field) => (
              <div key={field.key} style={{ border: '1px solid #e3e6eb', borderRadius: 6, padding: 12 }}>
                <Row gutter={12}>
                  <Col xs={24} md={12}><Form.Item {...field} name={[field.name, 'company']} label="公司"><Input /></Form.Item></Col>
                  <Col xs={24} md={12}><Form.Item {...field} name={[field.name, 'title']} label="職稱"><Input /></Form.Item></Col>
                  <Col xs={24} md={6}>
                    <Form.Item {...field} name={[field.name, 'start_month']} label="起始（年月）">
                      <DatePicker picker="month" format="YYYY-MM" style={{ width: '100%' }} placeholder="選擇年月" />
                    </Form.Item>
                  </Col>
                  <Col xs={24} md={6}>
                    <Form.Item shouldUpdate noStyle>
                      {() => {
                        const current = Boolean(form.getFieldValue(['work_experiences', field.name, 'is_current']));
                        return (
                          <Form.Item {...field} name={[field.name, 'end_month']} label="結束（年月）">
                            <DatePicker picker="month" format="YYYY-MM" style={{ width: '100%' }} disabled={current}
                              placeholder={current ? '目前在職' : '選擇年月'} />
                          </Form.Item>
                        );
                      }}
                    </Form.Item>
                  </Col>
                  <Col xs={24} md={6}>
                    <Form.Item {...field} name={[field.name, 'is_current']} valuePropName="checked" label=" ">
                      <Checkbox
                        onChange={(e) => {
                          // 在職者沒有結束年月：勾選時清空結束年月
                          if (e.target.checked) {
                            form.setFieldValue(['work_experiences', field.name, 'end_month'], null);
                          }
                        }}
                      >
                        目前在職
                      </Checkbox>
                    </Form.Item>
                  </Col>
                  <Col xs={24} md={6}><Form.Item {...field} name={[field.name, 'industry']} label="產業"><Input /></Form.Item></Col>
                  <Col xs={24} md={12}><Form.Item {...field} name={[field.name, 'company_size']} label="公司規模"><Input /></Form.Item></Col>
                  <Col xs={24}><Form.Item {...field} name={[field.name, 'description']} label="工作內容"><Input.TextArea rows={2} /></Form.Item></Col>
                </Row>
                <Button danger type="link" icon={<MinusCircleOutlined />} onClick={() => remove(field.name)}>刪除這段經歷</Button>
              </div>
            ))}
            <Button type="dashed" block icon={<PlusOutlined />} onClick={() => add({ is_current: false })}>新增經歷</Button>
          </Space>
        )}
      </Form.List>

      <Typography.Title level={5}>能力</Typography.Title>
      <Form.Item name="skills" label="技能（輸入後按 Enter 新增）">
        <Select mode="tags" tokenSeparators={[',']} placeholder="例如 Excel" />
      </Form.Item>
      <Form.List name="languages">
        {(fields, { add, remove }) => (
          <Space direction="vertical" style={{ width: '100%' }} size={8}>
            {fields.map((field) => (
              <Row gutter={12} key={field.key} align="bottom">
                <Col xs={24} md={6}><Form.Item {...field} name={[field.name, 'language']} label="語言"><Input /></Form.Item></Col>
                <Col xs={12} md={4}><Form.Item {...field} name={[field.name, 'listening']} label="聽"><Input /></Form.Item></Col>
                <Col xs={12} md={4}><Form.Item {...field} name={[field.name, 'speaking']} label="說"><Input /></Form.Item></Col>
                <Col xs={12} md={4}><Form.Item {...field} name={[field.name, 'reading']} label="讀"><Input /></Form.Item></Col>
                <Col xs={12} md={4}><Form.Item {...field} name={[field.name, 'writing']} label="寫"><Input /></Form.Item></Col>
                <Col xs={24} md={2}><Button danger type="link" onClick={() => remove(field.name)}>刪除</Button></Col>
              </Row>
            ))}
            <Button type="dashed" block icon={<PlusOutlined />} onClick={() => add({})}>新增語文能力</Button>
          </Space>
        )}
      </Form.List>
      <Row gutter={16} style={{ marginTop: 12 }}>
        <Col xs={24} md={12}><Form.Item name="certificates" label="證照"><Input.TextArea rows={2} /></Form.Item></Col>
        <Col xs={24} md={12}><Form.Item name="driving_license" label="駕照"><Input /></Form.Item></Col>
        <Col xs={24}><Form.Item name="links" label="個人連結（每行一個網址）"><Input.TextArea rows={2} /></Form.Item></Col>
      </Row>

      <Typography.Paragraph type="secondary" style={{ fontSize: 12 }}>
        標示「必填」的欄位是履歷完整所需（姓名、最高學歷、應徵職缺；Email 與手機擇一）；全部齊全後，「履歷資料不完整」的標記會自動清除。
        自傳與求職信不能在這裡編輯。儲存後，這些欄位會標示「人工修改」，重新匯入時不會被覆蓋。
      </Typography.Paragraph>
      <Space>
        <Button type="primary" loading={saving} onClick={() => void save()}>儲存</Button>
        <Button onClick={onCancel} disabled={saving}>取消</Button>
      </Space>
    </Form>
  );
}
