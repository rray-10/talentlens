// P04 解析欄位：來源、基本資料、求職條件、學歷、經歷、能力、文字共 7 組；解析不到一律顯示「未解析」。
// MVP 唯讀（欄位編輯為 US-08，P1）。所有文字由 React 跳脫後顯示，不解讀其中的 HTML。
import { useState, type ReactNode } from 'react';
import { Button, Descriptions, Space, Tag, Typography } from 'antd';
import type { LanguageSkill, ResumeDetail, WorkExperience } from '../../api/resumes';
import { UNPARSED_TEXT, formatDateTime } from '../../lib/format';
import { isManual } from './resumeFields';

function Unparsed() {
  return <Typography.Text type="secondary">{UNPARSED_TEXT}</Typography.Text>;
}

function show(value: string | number | null | undefined): ReactNode {
  return value === null || value === undefined || value === '' ? <Unparsed /> : value;
}

/** 多行文字：保留換行 */
function multiline(value: string | null): ReactNode {
  return value === null || value === '' ? <Unparsed /> : <span style={{ whiteSpace: 'pre-wrap' }}>{value}</span>;
}

function period(work: WorkExperience): string {
  const start = work.start_month?.replace('-', '/') ?? '?';
  const end = work.is_current ? '迄今' : (work.end_month?.replace('-', '/') ?? '?');
  return `${start}–${end}`;
}

function workSummary(work: WorkExperience): string {
  return [work.company, work.title].filter((v) => v !== null && v !== '').join(' ') + `（${period(work)}）`;
}

function languageText(lang: LanguageSkill): string {
  const levels = [
    ['聽', lang.listening],
    ['說', lang.speaking],
    ['讀', lang.reading],
    ['寫', lang.writing],
  ]
    .filter(([, level]) => level !== null && level !== '')
    .map(([label, level]) => `${label}${level}`)
    .join('／');
  return levels === '' ? lang.language : `${lang.language} ${levels}`;
}

/** 個人連結：只把 http(s) 網址或像網域的字串做成連結，新分頁開啟並加 rel=noopener */
function Links({ value }: { value: string | null }) {
  if (value === null || value.trim() === '') {
    return <Unparsed />;
  }
  const parts = value.split(/[\s,，、]+/).filter((part) => part !== '');
  return (
    <Space wrap size={[12, 4]}>
      {parts.map((part) => {
        const isUrl = /^https?:\/\//i.test(part);
        const looksLikeDomain = !isUrl && /^[\w-]+(\.[\w-]+)+(\/\S*)?$/.test(part);
        if (!isUrl && !looksLikeDomain) {
          return <span key={part}>{part}</span>;
        }
        return (
          <a key={part} href={isUrl ? part : `https://${part}`} target="_blank" rel="noopener noreferrer">
            {part}
          </a>
        );
      })}
    </Space>
  );
}

function WorkList({ items }: { items: WorkExperience[] }) {
  const [open, setOpen] = useState(false);
  if (items.length === 0) {
    return <Unparsed />;
  }
  return (
    <div>
      <Button type="link" size="small" style={{ padding: 0 }} onClick={() => setOpen((v) => !v)}>
        {items.length} 筆{open ? '（收合）' : '（展開）'}
      </Button>
      {open ? (
        <ol style={{ margin: '8px 0 0', paddingLeft: 20 }}>
          {items.map((work, index) => (
            <li key={index} style={{ marginBottom: 8 }}>
              <div>
                <Typography.Text strong>{show(work.company)}</Typography.Text>　{show(work.title)}
                <Typography.Text type="secondary">{period(work)}</Typography.Text>
              </div>
              <Typography.Text type="secondary">
                產業：{show(work.industry)}　公司規模：{show(work.company_size)}
              </Typography.Text>
              {work.description ? <div style={{ whiteSpace: 'pre-wrap' }}>{work.description}</div> : null}
            </li>
          ))}
        </ol>
      ) : null}
    </div>
  );
}

function Autobiography({ value }: { value: string | null }) {
  if (value === null || value === '') {
    return <Unparsed />;
  }
  // 預設只顯示前 3 行，點「展開閱讀」看全文
  return (
    <Typography.Paragraph
      style={{ whiteSpace: 'pre-wrap', marginBottom: 0 }}
      ellipsis={{ rows: 3, expandable: 'collapsible', symbol: (expanded) => (expanded ? '收合' : '展開閱讀') }}
    >
      {value}
    </Typography.Paragraph>
  );
}

/** 欄位：required 為必要欄位（標示「必要」）；missingText 有值代表必要欄位未解析，會以紅字顯示 */
interface FieldItem {
  label: string;
  value: ReactNode;
  required?: boolean;
  /** 必要標籤的文字（預設「必要」），例如 Email／手機的「Email 或手機擇一」 */
  tag?: string;
  missingText?: string | null;
  /** 對應的欄位名稱（後端），用來標示人工修改 */
  keys?: string[];
}

function Group({ title, items, manual }: { title: string; items: FieldItem[]; manual: string[] }) {
  return (
    <Descriptions
      title={title}
      size="middle"
      bordered
      column={{ xs: 1, md: 2 }}
      labelStyle={{ width: 160, whiteSpace: 'nowrap', fontWeight: 500 }}
      contentStyle={{ wordBreak: 'break-word' }}
      style={{ marginBottom: 20 }}
      items={items.map((item) => ({
        key: item.label,
        label: (
          <Space size={4}>
            {item.label}
            {item.required ? <Tag color={item.missingText ? 'red' : 'blue'}>{item.tag ?? '必要'}</Tag> : null}
            {item.keys && isManual(manual, ...item.keys) ? <Tag color="orange">人工修改</Tag> : null}
          </Space>
        ),
        children: item.missingText ? <Typography.Text type="danger">{item.missingText}</Typography.Text> : item.value,
      }))}
    />
  );
}

/** 必要欄位未解析的提示：列出哪些欄位（例如「未解析（必填）：學校、科系」）；都有值則為 null */
function gapText(missing: Set<string>, labels: string[]): string | null {
  const hit = labels.filter((label) => missing.has(label));
  return hit.length === 0 ? null : `未解析（必填）：${hit.join('、')}`;
}

export function ParsedFields({ detail }: { detail: ResumeDetail }) {
  const r = detail.resume;
  const missing = new Set(detail.missing_fields);
  const manual = detail.manual_fields;
  const education = [r.school, r.major, r.degree, r.graduation_year]
    .filter((v) => v !== null && v !== '')
    .join('／');
  const latest = detail.work_experiences[0];

  return (
    <div>
      <Group
        manual={manual}
        title="來源"
        items={[
          { label: '來源管道', value: show(r.source) },
          { label: '平台職缺名稱（原文）', value: show(r.platform_title) },
          { label: '應徵職缺', keys: ['job_id'], value: r.job_title, required: true, missingText: gapText(missing, ['應徵職缺']) },
          { label: '應徵時間', value: r.applied_at === null ? <Unparsed /> : formatDateTime(r.applied_at) },
          { label: '平台履歷代碼', value: show(r.platform_code) },
          { label: '推薦人／轉寄人', value: show(r.referrer) },
          { label: '履歷完整度', value: show(r.completeness) },
        ]}
      />
      <Group
        manual={manual}
        title="基本資料"
        items={[
          { label: '姓名', keys: ['name'], value: show(r.name), required: true, missingText: gapText(missing, ['姓名']) },
          { label: '英文姓名', keys: ['english_name'], value: show(r.english_name) },
          { label: 'Email', keys: ['email'], value: show(r.email), required: true, tag: 'Email 或手機擇一', missingText: gapText(missing, ['Email 或手機']) },
          { label: '手機', keys: ['phone'], value: show(r.phone), required: true, tag: 'Email 或手機擇一', missingText: gapText(missing, ['Email 或手機']) },
          { label: '居住地', keys: ['residence'], value: show(r.residence) },
          { label: '就業狀態', keys: ['employment_status'], value: show(r.employment_status) },
        ]}
      />
      <Group
        manual={manual}
        title="求職條件"
        items={[
          { label: '工作性質', keys: ['work_type'], value: show(r.work_type) },
          { label: '希望待遇', keys: ['expected_salary'], value: show(r.expected_salary) },
          { label: '可上班日', keys: ['available_date'], value: show(r.available_date) },
          { label: '希望工作地點', keys: ['desired_location'], value: show(r.desired_location) },
          { label: '可排班時段', keys: ['available_shifts'], value: show(r.available_shifts) },
          { label: '聯絡時段', keys: ['contact_time'], value: show(r.contact_time) },
        ]}
      />
      <Group
        manual={manual}
        title="學歷"
        items={[
          {
            label: '最高學歷', keys: ['school', 'major', 'degree', 'graduation_year'],
            value: show(education),
            required: true,
            missingText: gapText(missing, ['最高學歷']),
          },
          { label: '其他進修', keys: ['other_education'], value: multiline(r.other_education) },
        ]}
      />
      <Group
        manual={manual}
        title="經歷"
        items={[
          { label: '總年資', keys: ['experience_range'], value: show(r.experience_range) },
          { label: '最近一份工作', value: latest === undefined ? <Unparsed /> : workSummary(latest) },
          {
            label: '工作經歷', keys: ['work_experiences'],
            value: <WorkList items={detail.work_experiences} />,
          },
        ]}
      />
      <Group
        manual={manual}
        title="能力"
        items={[
          {
            label: '技能', keys: ['skills'],
            value:
              detail.skills.length === 0 ? (
                <Unparsed />
              ) : (
                <Space wrap size={[4, 4]}>
                  {detail.skills.map((skill) => (
                    <Tag key={skill}>{skill}</Tag>
                  ))}
                </Space>
              ),
          },
          {
            label: '語文能力', keys: ['languages'],
            value:
              detail.languages.length === 0 ? (
                <Unparsed />
              ) : (
                <Space direction="vertical" size={0}>
                  {detail.languages.map((lang) => (
                    <span key={lang.language}>{languageText(lang)}</span>
                  ))}
                </Space>
              ),
          },
          { label: '證照', keys: ['certificates'], value: multiline(r.certificates) },
          { label: '個人連結', keys: ['links'], value: <Links value={r.links} /> },
          { label: '駕照', keys: ['driving_license'], value: show(r.driving_license) },
        ]}
      />
      <Descriptions
        title="文字"
        size="middle"
        bordered
        column={1}
        items={[
          { key: 'cover', label: '自我推薦／求職信', children: multiline(r.cover_letter) },
          { key: 'bio', label: '自傳', children: <Autobiography value={r.autobiography} /> },
        ]}
      />
    </div>
  );
}
