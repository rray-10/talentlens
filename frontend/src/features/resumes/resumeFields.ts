// 履歷欄位的顯示名稱（與詳情頁、人工編輯、重新匯入的提示共用）。鍵為後端的欄位名稱。
export const FIELD_LABELS: Record<string, string> = {
  name: '姓名',
  english_name: '英文姓名',
  email: 'Email',
  phone: '手機',
  residence: '居住地',
  employment_status: '就業狀態',
  work_type: '工作性質',
  expected_salary: '希望待遇',
  available_date: '可上班日',
  desired_location: '希望工作地點',
  available_shifts: '可排班時段',
  contact_time: '聯絡時段',
  school: '學校',
  major: '科系',
  degree: '最高學歷',
  graduation_year: '畢業年份',
  other_education: '其他進修',
  experience_range: '總年資',
  work_experiences: '工作經歷',
  skills: '技能',
  languages: '語文能力',
  certificates: '證照',
  driving_license: '駕照',
  links: '個人連結',
};

/** 欄位是否列為人工修改（任一鍵在人工修改清單中即是） */
export function isManual(manual: readonly string[], ...keys: string[]): boolean {
  return keys.some((key) => manual.includes(key));
}
