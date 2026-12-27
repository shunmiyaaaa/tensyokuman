export interface Config {
  google: boolean
  local: boolean
  preview: boolean
}
export interface Pref {
  key: string
  value: string
  priority: string
}
export interface Profile {
  summary: string
  skills: string[]
  years: number | null
  details: Record<string, string>
  preferences: Pref[]
}
export interface Me {
  id: number
  email: string
  admin: boolean
  plan: string
  profile: Profile
  excluded: string[]
  usage: number
  limit: number
  ai: boolean
  notice: string
  notify: boolean
  consent: boolean
  disabled: string[]
  learned: Record<string, number>
  digest?: { at?: string; jobs?: number[] }
}
export interface State {
  status: string
  notes: string
  contact: string
  interview: string
  deadline: string
  applied: string
  salary: string
  next: string
  documents: Record<string, string>
  snapshot: Job | null
}
export const statuses = [
  '未確認',
  '興味あり',
  '保留',
  '応募準備中',
  '応募済み',
  '書類選考',
  'カジュアル面談',
  '一次面接',
  '二次面接',
  '最終面接',
  '内定',
  '辞退',
  '不採用',
  '興味なし',
]
export interface Job {
  id: number
  company: string
  title: string
  location: string
  url: string
  source: string
  description: string
  remote: string
  skills: string[]
  required: string[]
  preferred: string[]
  salary_min: number | null
  salary_max: number | null
  created_at: string
  checked_at: string
  active: boolean
  score: number
  reasons: string[]
  concerns: string[]
  excluded: boolean
  state: State | null
  assessment?: string
}
export interface Admin {
  users: number
  active: number
  companies: number
  jobs: number
  new_jobs: number
  closed: number
  usage: number
  cost: number
  average_ms: number
  failures: number
  sources: {
    id: number
    kind: string
    slug: string
    enabled: boolean
    last_error: string
    checked_at: string
  }[]
  runs: { at: string; status: string; message: string }[]
  audit: { at: string; action: string }[]
  enabled: boolean
  notice: string
  maintenance: boolean
  disabled: Record<string,string[]>
  plans: Record<string, number>
}

export async function api<T>(
  route: string,
  body?: unknown,
  method = body === undefined ? 'GET' : 'POST',
): Promise<T> {
  const form = body instanceof FormData
  const res = await fetch('/api' + route, {
    method,
    headers: { 'X-Tensyokuman': '1', ...(!form && body ? { 'Content-Type': 'application/json' } : {}) },
    body: form ? body : JSON.stringify(body),
    cache: 'no-store',
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    if (res.status === 401 && route != '/login' && route != '/register')
      window.dispatchEvent(new Event('signedout'))
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : res.status === 422
          ? '入力形式や文字数を確認してください。'
          : '通信に失敗しました。',
    )
  }
  return res.status === 204 ? (null as T) : res.json()
}
export const status = (job: Job) => job.state?.status || statuses[0]
export const recent = (job: Job) => Date.now() - utc(job.created_at).getTime() < 86400000
const utc = (date: string) => new Date(/[Z+]/.test(date) ? date : date + 'Z')
export const dateJP = (date: string) =>
  date
    ? utc(date).toLocaleString('ja-JP', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Tokyo' })
    : '未確認'
export const salary = (j: Job) =>
  j.salary_min || j.salary_max
    ? `${j.salary_min?.toLocaleString() ?? ''}〜${j.salary_max?.toLocaleString() ?? ''}万円`
    : '年収未掲載'
export const err = (e: unknown) => (e instanceof Error ? e.message : '処理に失敗しました。')
