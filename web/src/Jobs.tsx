import { useState } from 'react'
import {
  AlertCircle,
  ArrowUpRight,
  Bookmark,
  BriefcaseBusiness,
  Check,
  ChevronRight,
  CircleDollarSign,
  Clock3,
  Copy,
  Download,
  ExternalLink,
  Heart,
  MapPin,
  Monitor,
  PenLine,
  Sparkles,
  X,
} from 'lucide-react'
import { api, dateJP, recent, salary, status, statuses, type Job, type Me, type State } from './api'
import { Action, Modal } from './utils'

type Save = (j: Job, changes: Partial<State>) => Promise<Job>
type Open = (j: Job, tab?: number) => void
const labels: Record<string, string> = {
  motivation: '志望動機',
  pr: '自己PR',
  resume: '職務経歴書',
  message: '応募メッセージ',
  interview: '面接対策',
  research: '企業研究',
  assessment: '詳細評価',
}
const tags = (j: Job) => (
  <div className="tags">
    {j.skills.slice(0, 5).map((s) => (
      <span key={s}>{s}</span>
    ))}
    {j.skills.length > 5 && <span>+{j.skills.length - 5}</span>}
  </div>
)
function Summary({ j }: { j: Job }) {
  return (
    <>
      <div className="spread titleline">
        <div className="row">
          <span className={'monogram tone' + (j.company.charCodeAt(0) % 5)}>
            {j.company === 'ウーブン・バイ・トヨタ' ? 'W' : j.company.slice(0, 1)}
          </span>
          <div className="company">
            {j.company}
            {j.active && recent(j) && <small>新着</small>}
            {!j.active && <small>掲載終了</small>}
          </div>
        </div>
        <div className="match">
          <span>マッチ度</span>
          <svg viewBox="0 0 54 54" aria-hidden>
            <circle cx="27" cy="27" r="24" />
            <circle cx="27" cy="27" r="24" pathLength="100" strokeDasharray={j.score + ' 100'} />
          </svg>
          <b>
            {j.score}
            {j.score < 100 && <small>点</small>}
          </b>
        </div>
      </div>
      <h3>{j.title}</h3>
      <div className="meta">
        <span>
          <CircleDollarSign />
          {salary(j)}
        </span>
        <span>
          <MapPin />
          {j.location || '勤務地未掲載'}
        </span>
        <span>
          <Monitor />
          {j.remote || '勤務形態未掲載'}
        </span>
      </div>
      {tags(j)}
    </>
  )
}
function Choices({ j, save }: { j: Job; save: Save }) {
  return (
    <div className="decisions">
      {['興味なし', '保留', '興味あり'].map((s, i) => {
        const Icon = [X, Clock3, Heart][i],
          selected = status(j) === s
        return (
          <Action
            key={s}
            run={() => save(j, { status: selected ? '未確認' : s })}
            className={selected ? 'active' : i === 2 ? 'primary' : ''}
          >
            <Icon fill={selected && i === 2 ? 'currentColor' : 'none'} />
            {s}
          </Action>
        )
      })}
    </div>
  )
}
export function Card({ job: j, save, open }: { job: Job; save: Save; open: Open }) {
  return (
    <article className="panel job stack">
      <button className="summary stack" onClick={() => open(j)}>
        <Summary j={j} />
      </button>
      <div className="insight">
        <div>
          <Sparkles />
          <strong>{j.assessment ? 'AIの推薦理由' : 'おすすめの理由'}</strong>
          <button className="link" onClick={() => open(j)}>
            詳細を見る
            <ChevronRight />
          </button>
        </div>
        <p>
          {j.assessment ||
            [...j.reasons]
              .sort((a, b) => Number(/経験|スキル|技術/.test(b)) - Number(/経験|スキル|技術/.test(a)))
              .slice(0, 2)
              .join('。') ||
            '詳しい条件を公式ページで確認しましょう。'}
        </p>
        {j.concerns[0] && (
          <small>
            <AlertCircle />
            {j.concerns[0]}
          </small>
        )}
      </div>
      {['興味なし', '未確認', '保留', '興味あり'].includes(status(j)) ? (
        <Choices j={j} save={save} />
      ) : (
        <button onClick={() => open(j, 1)}>
          <Bookmark />
          {status(j)} · 応募管理へ
        </button>
      )}
    </article>
  )
}
function Link({ j }: { j: Job }) {
  return j.active && j.url.startsWith('https://') ? (
    <a className="button" href={j.url} target="_blank" rel="noreferrer">
      公式応募ページ
      <ExternalLink />
    </a>
  ) : (
    <small>募集状況を企業サイトでご確認ください。</small>
  )
}
function download(name: string, content: string) {
  const url = URL.createObjectURL(new Blob([content], { type: 'text/plain;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = name + '.txt'
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}
export function JobView({
  job: j,
  initial,
  save,
  close,
  me,
  update,
}: {
  job: Job
  initial: number
  save: Save
  close: () => void
  me: Me
  update: (m: Me) => Promise<void>
}) {
  const [tab, setTab] = useState(Math.min(initial, 2)),
    [kind, change] = useState(initial === 3 ? 'interview' : 'motivation')
  const [docs, setDocs] = useState<Record<string, string>>(j.state?.documents || {}),
    [msg, say] = useState('')
  const [draft, setDraft] = useState<Partial<State>>({ status: status(j) })
  const excluded = me.excluded.includes(j.company)
  const fields = ['applied', 'interview', 'deadline', 'salary', 'contact', 'next', 'notes'] as const
  const s = j.state
  const txt = docs[kind] || ''
  async function generate() {
    if (txt && !confirm('現在の原稿を新しく生成した内容で置き換えますか？')) return
    const { text, ai } = await api<{ text: string; ai: boolean }>(`/jobs/${j.id}/generate`, {
      kind,
      refresh: !!txt,
    })
    setDocs((d) => ({ ...d, [kind]: text }))
    requestAnimationFrame(() =>
      document.querySelector('dialog textarea')?.scrollIntoView({ block: 'center' }),
    )
    say((ai ? 'AI' : 'ローカル処理') + 'で生成しました。内容を確認して保存してください。')
    await update(await api('/me'))
  }
  function dismiss() {
    const dirty =
      Object.keys(docs).some((k) => docs[k] !== s?.documents?.[k]) ||
      fields.some((f) => draft[f] != null && draft[f] !== s?.[f]) ||
      draft.status !== status(j)
    if (!dirty || confirm('保存していない編集内容を破棄して閉じますか？')) close()
  }
  return (
    <Modal close={dismiss} title={['求人詳細', '選考管理', '応募準備'][tab]}>
      <div className="summary stack">
        <Summary j={j} />
      </div>
      <div className="chips">
        {['求人情報', '選考管理', '応募準備'].map((s, i) => (
          <button
            key={s}
            onClick={() => {
              say('')
              setTab(i)
            }}
            className={tab === i ? 'active' : ''}
          >
            {s}
          </button>
        ))}
      </div>
      {tab === 0 && (
        <>
          <div className="columns">
            <Action
              className="primary"
              run={async () => {
                if (statuses.indexOf(status(j)) < 3 || status(j) === '興味なし') {
                  await save(j, { status: '応募準備中' })
                  setDraft({ ...draft, status: '応募準備中' })
                }
                setTab(2)
              }}
            >
              <PenLine />
              応募準備を始める
            </Action>
            <Link j={j} />
          </div>
          <section className="insight stack tight">
            <h3>
              <Sparkles />
              マッチ度の根拠
            </h3>
            {j.reasons.map((s, i) => (
              <p key={i}>
                <Check />
                {s}
              </p>
            ))}
            {j.assessment && <p>{j.assessment}</p>}
            <small>登録した経験や希望との一致度です。内定確率とは異なります。</small>
          </section>
          {!!j.concerns.length && (
            <div>
              <h3>確認したい点</h3>
              {j.concerns.map((s, i) => (
                <p key={i}>{s}</p>
              ))}
            </div>
          )}
          <div>
            <h3>募集内容</h3>
            <p className="wrap">{j.description || '公式ページをご覧ください。'}</p>
          </div>
          <div>
            <h3>必須条件</h3>
            {j.required.join('、') || '公式ページで確認'}
          </div>
          <div>
            <h3>歓迎条件</h3>
            {j.preferred.join('、') || '公式ページで確認'}
          </div>
          <small>
            情報元 {j.source} · 最終確認 {dateJP(j.checked_at)}
          </small>
          {statuses.indexOf(status(j)) < 3 && (
            <Choices
              j={j}
              save={async (j, c) => {
                const r = await save(j, c)
                setDraft({ ...draft, ...c })
                return r
              }}
            />
          )}
          <Action
            className="quiet"
            run={async () => {
              const companies = excluded
                ? me.excluded.filter((c) => c !== j.company)
                : [...me.excluded, j.company]
              await update(await api('/settings', { excluded: companies, notify: me.notify }, 'PUT'))
              close()
            }}
          >
            {excluded ? 'この企業の除外を解除' : 'この企業をおすすめから除外'}
          </Action>
        </>
      )}
      {tab === 1 && (
        <>
          <label>
            ステータス
            <select value={draft.status} onChange={(e) => setDraft({ ...draft, status: e.target.value })}>
              {statuses.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
          <div className="columns">
            {fields.map((f, i) => {
              const props = {
                value: draft[f] ?? s?.[f] ?? '',
                onChange: (e: { target: { value: string } }) => setDraft({ ...draft, [f]: e.target.value }),
              }
              return (
                <label key={f}>
                  {
                    [
                      '応募日',
                      '面接日時（日本時間）',
                      '返信期限',
                      '提示年収（万円）',
                      '担当者',
                      '次のアクション',
                      'メモ・提出予定ファイル',
                    ][i]
                  }
                  {i === 6 ? (
                    <textarea {...props} />
                  ) : (
                    <input {...props} type={['date', 'datetime-local', 'date', 'text', 'text', 'text'][i]} />
                  )}
                </label>
              )
            })}
          </div>
          <Action
            className="primary"
            run={async () => {
              await save(j, draft)
              say('選考状況を保存しました')
            }}
          >
            選考状況を保存
          </Action>
          {s?.snapshot && (
            <details>
              <summary>応募時の募集条件</summary>
              <p>
                {s.snapshot.title} · {salary(s.snapshot)} · {s.snapshot.location} · {s.snapshot.remote}
              </p>
              <p>{s.snapshot.description}</p>
            </details>
          )}
        </>
      )}
      {tab === 2 && (
        <>
          <div className="columns">
            <Link j={j} />
            <Action
              run={async () => {
                if (confirm(j.company + ' にご自身で応募済みですか？ 応募状況のみを記録します。')) {
                  await save(j, {
                    status: '応募済み',
                    applied: new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Tokyo' }),
                  })
                  setDraft({ status: '応募済み' })
                  say('応募済みに登録しました')
                }
              }}
              disabled={statuses.indexOf(status(j)) >= 4 && status(j) !== '興味なし'}
            >
              <Check />
              応募済みにする
            </Action>
          </div>
          <small>応募条件と提出物は公式ページをご確認ください。応募や送信は自動で行いません。</small>
          <div className="chips">
            {Object.entries(labels).map(([k, label]) => (
              <button
                key={k}
                className={kind === k ? 'active' : ''}
                onClick={() => {
                  change(k)
                  say('')
                }}
              >
                {docs[k] && <PenLine />}
                {label}
              </button>
            ))}
          </div>
          <details>
            <summary>登録した経歴と比較</summary>
            <p className="wrap">{me.profile.summary}</p>
            <p>{me.profile.skills.join(' / ')}</p>
            {Object.entries(me.profile.details)
              .filter(([, s]) => s)
              .map(([k, s]) => (
                <p key={k}>
                  {k}　{s}
                </p>
              ))}
          </details>
          {['保留', '未確認', '興味なし'].includes(status(j)) && kind !== 'assessment' ? (
            <Action
              className="primary"
              run={async () => {
                await save(j, { status: '応募準備中' })
                setDraft({ ...draft, status: '応募準備中' })
                say('応募準備に登録しました')
              }}
            >
              書類生成のため応募準備に登録
            </Action>
          ) : (
            <Action className="active" run={generate}>
              <Sparkles />
              {labels[kind]}を{txt ? '再' : ''}生成
            </Action>
          )}
          <small>
            {me.ai && me.consent && !me.disabled.includes(['pr','message','resume','motivation'].includes(kind)?'documents':kind) ? '外部AIの利用に同意済み' : 'ローカル処理を使用'} ·
            事実と異なる内容がないか確認してください。
          </small>
          {msg && <p role="status">{msg}</p>}
          <textarea
            value={txt}
            maxLength={20000}
            aria-label={labels[kind]}
            rows={9}
            onChange={(e) => setDocs({ ...docs, [kind]: e.target.value })}
          />
          <div className="row flex">
            <Action
              className="primary"
              run={async () => {
                await save(j, { documents: docs })
                say('書類を保存しました')
              }}
            >
              すべて保存
            </Action>
            <Action
              disabled={!txt}
              run={async () => {
                await navigator.clipboard.writeText(txt)
                say('コピーしました')
              }}
            >
              <Copy />
              コピー
            </Action>
            <button disabled={!txt} onClick={() => download(labels[kind], txt)}>
              <Download />
              テキスト
            </button>
          </div>
        </>
      )}
      {msg && tab !== 2 && <p role="status">{msg}</p>}
    </Modal>
  )
}
export function Tracker({ jobs, open, save }: { jobs: Job[]; open: Open; save: Save }) {
  const [board, set] = useState(false),
    [filter, setFilter] = useState('')
  const tracked = jobs.filter((j) => status(j) !== '未確認' && status(j) !== '興味なし')
  const groups = statuses.slice(1, -1)
  const card = (j: Job) => (
    <div className="panel tracked" key={j.id}>
      <button className="quiet" onClick={() => open(j, 1)}>
        <div>
          {j.company}
          <h3>{j.title}</h3>
        </div>
        <ChevronRight />
      </button>
      <small>
        {j.state?.interview?.replace('T', ' ')} {j.state?.next}
      </small>
      <select
        aria-label="選考状況"
        value={status(j)}
        onChange={(e) => {
          save(j, { status: e.target.value }).catch((e) => alert(e.message))
        }}
      >
        {statuses.map((s) => (
          <option key={s}>{s}</option>
        ))}
      </select>
      <button onClick={() => open(j, 2)}>
        応募準備
        <ArrowUpRight />
      </button>
    </div>
  )
  return (
    <>
      <div className="spread">
        <div className="chips">
          <button className={!board ? 'active' : ''} onClick={() => set(false)}>
            一覧
          </button>
          <button className={board ? 'active' : ''} onClick={() => set(true)}>
            カンバン
          </button>
        </div>
        {!board && (
          <select
            aria-label="ステータスで絞り込む"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="">すべて</option>
            {groups.map((g) => (
              <option key={g}>{g}</option>
            ))}
          </select>
        )}
      </div>
      {!tracked.length ? (
        <div className="empty panel">
          <BriefcaseBusiness />
          <p>「興味あり」「保留」にした求人や応募中の求人をここで管理できます。</p>
        </div>
      ) : board ? (
        <div className="board">
          {groups
            .filter((g) => tracked.some((j) => status(j) === g))
            .map((g) => (
              <div className="stack" key={g}>
                <h3>
                  {g} {tracked.filter((j) => status(j) === g).length}
                </h3>
                {tracked.filter((j) => status(j) === g).map(card)}
              </div>
            ))}
        </div>
      ) : (
        tracked.filter((j) => !filter || status(j) === filter).map(card)
      )}
    </>
  )
}
