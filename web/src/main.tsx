import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Bell,
  BriefcaseBusiness,
  CalendarDays,
  ChevronDown,
  ChevronRight,
  CircleUserRound,
  Clock3,
  Heart,
  House,
  ListFilter,
  LogOut,
  Menu,
  MessagesSquare,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Sun,
  Sunrise,
  Workflow,
} from 'lucide-react'
import '@fontsource-variable/inter/index.css'
import { api, dateJP, err, recent, status, statuses, type Job, type Me, type Config, type State } from './api'
import { Brand, Action, Modal } from './utils'
import { Card, JobView, Tracker } from './Jobs'
import { Editor, Preferences } from './Profile'
import { Operations } from './Operations'
import './style.css'

const pages = ['ホーム', '求人を探す', '応募管理', '面接', 'プロフィール', '設定', '管理画面']
const icons = [House, Search, BriefcaseBusiness, MessagesSquare, CircleUserRound, Settings, ShieldCheck]
const filters = [
  '本日のおすすめ',
  '新着求人',
  '応募候補',
  '選考中',
  '面接予定',
  'すべての求人',
  '保留',
  '興味なし',
  '条件外・除外企業',
]
function subset(jobs: Job[], i: number) {
  const group = jobs.filter((j) => {
    const s = statuses.indexOf(status(j))
    const active = j.active && !j.excluded
    switch (i) {
      case 0:
        return active && !s && !!j.score
      case 1:
        return active && recent(j)
      case 2:
        return s === 1 || s === 3
      case 3:
        return s >= 4 && s <= 10
      case 4:
        return (
          j.state?.interview &&
          s < 11 &&
          new Date(j.state.interview + '+09:00').getTime() >= Date.now() - 3600000
        )
      case 6:
        return s === 2
      case 7:
        return s === 13
      case 8:
        return j.active && j.excluded
      default:
        return active
    }
  })
  if (i !== 0) return group
  // Rotate companies within equal scores so a large feed cannot crowd out peers.
  const seen = new Map<string, number>()
  return group
    .map((job) => {
      const key = job.score + '#' + job.company
      const index = seen.get(key) ?? 0
      seen.set(key, index + 1)
      return { job, index }
    })
    .sort((a, b) => b.job.score - a.job.score || a.index - b.index)
    .slice(0, 12)
    .map((item) => item.job)
}
function Login({ config, enter }: { config: Config; enter: (me: Me) => void }) {
  const [register, set] = useState(false)
  const [busy, wait] = useState(false)
  const [message, show] = useState('')
  return (
    <main className="login">
      <div className="panel stack">
        <Brand />
        <h1>
          毎朝5分、自分に合った
          <br />
          企業を選ぶだけの転職活動
        </h1>
        <img src="/morning.svg" className="landscape" alt="" />
        {config.google && (
          <a className="button" href="/api/auth/google">
            Googleでログイン
          </a>
        )}
        {config.local && (
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault()
              wait(true)
              try {
                enter(
                  await api(
                    register ? '/register' : '/login',
                    Object.fromEntries(new FormData(e.currentTarget)),
                  ),
                )
              } catch (e) {
                show(err(e))
              } finally {
                wait(false)
              }
            }}
          >
            <label>
              メールアドレス
              <input required type="email" name="email" autoComplete="email" />
            </label>
            <label>
              パスワード
              <input
                required
                name="password"
                type="password"
                minLength={10}
                maxLength={128}
                placeholder="10文字以上"
                autoComplete={register ? 'new-password' : 'current-password'}
              />
            </label>
            {message && <p role="alert">{message}</p>}
            <button className="primary" disabled={busy}>
              {register ? '新規登録' : 'ログイン'}
            </button>
            <button
              className="link"
              type="button"
              onClick={() => {
                show('')
                set(!register)
              }}
            >
              {register ? '登録済みの方はこちら' : '新規アカウントを作成'}
            </button>
          </form>
        )}
        {!config.local && !config.google && <p>ログイン方法が未設定です。</p>}
      </div>
    </main>
  )
}

function Dashboard({ me, enter, preview }: { me: Me; enter: (m: Me) => void; preview: boolean }) {
  const [page, setPage] = useState(0),
    [filter, setFilter] = useState(5),
    [more, showMore] = useState(false)
  const [jobs, setJobs] = useState<Job[]>([]),
    [loading, wait] = useState(true),
    [failure, fail] = useState('')
  const [search, setSearch] = useState(''),
    [sort, setSort] = useState('マッチ度順'),
    [limit, setLimit] = useState(12)
  const [selected, setSelected] = useState<{ job: Job; tab: number } | null>(null),
    [bell, setBell] = useState(false)
  const [toast, say] = useState('')
  useEffect(() => {
    if (!toast) return
    const id = setTimeout(() => say(''), 3000)
    return () => clearTimeout(id)
  }, [toast])
  function go(i: number, f = 5) {
    if (i === 5)
      api<Me>('/me')
        .then(enter)
        .catch((e) => fail(err(e)))
    if (i === 0 || i === 1) refresh()
    setPage(i)
    setSelected(null)
    showMore(false)
    setBell(false)
    setFilter(f)
    setLimit(12)
    setSearch('')
    window.scrollTo(0, 0)
  }
  async function refresh() {
    fail('')
    try {
      setJobs(await api('/jobs'))
    } catch (e) {
      fail(err(e))
    } finally {
      wait(false)
    }
  }
  useEffect(() => {
    refresh()
  }, [])
  async function update(m: Me) {
    enter(m)
    await refresh()
  }
  async function save(job: Job, changes: Partial<State>) {
    const state = await api<State>(`/jobs/${job.id}`, changes, 'PATCH')
    const changed = { ...job, state }
    setJobs((js) => js.map((j) => (j.id === job.id ? changed : j)))
    setSelected((s) => (s && s.job.id === job.id ? { ...s, job: changed } : s))
    say(changes.status ? changes.status + ' に変更しました' : '保存しました')
    return changed
  }
  async function open(job: Job, tab = 0) {
    try {
      setSelected({ job: await api<Job>('/jobs/' + job.id), tab })
    } catch (e) {
      say(err(e))
    }
  }
  const morning = new Date().toLocaleDateString('ja-JP', {
    timeZone: 'Asia/Tokyo',
    month: 'long',
    day: 'numeric',
    weekday: 'short',
  })
  const digest = jobs.filter((j) => me.digest?.jobs?.includes(j.id) && !j.excluded && status(j) === '未確認')
  const upcoming = subset(jobs, 4).sort((a, b) => a.state!.interview.localeCompare(b.state!.interview))
  const stats = [Sparkles, Sunrise, Heart, Workflow, CalendarDays]
  const ready = !!(
    me.profile.skills.length ||
    me.profile.summary ||
    me.profile.preferences.length ||
    me.profile.years
  )
  const visible = subset(jobs, page === 0 && ready ? 0 : page === 0 ? 5 : filter)
    .filter((j) =>
      [j.company, j.title, j.location, ...j.skills]
        .join(' ')
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
    )
    .sort((a, b) =>
      sort === '新着順'
        ? b.created_at.localeCompare(a.created_at)
        : sort === '年収順'
          ? (b.salary_max || b.salary_min || 0) - (a.salary_max || a.salary_min || 0)
          : b.score - a.score,
    )
  const nav = (i: number) => {
    const Icon = icons[i]
    return (
      <button key={i} className={page === i ? 'active' : ''} onClick={() => go(i)}>
        <Icon />
        {pages[i]}
      </button>
    )
  }
  const signOut = (
    <Action
      className="quiet"
      run={async () => {
        await api('/logout', {})
        location.reload()
      }}
    >
      <LogOut />
      ログアウト
    </Action>
  )
  return (
    <div className="app">
      <aside>
        <Brand />
        <nav>{pages.slice(0, 5).map((_, i) => nav(i))}</nav>
        <div className="tail">
          <button className="quota" onClick={() => go(5)}>
            <span className="spread">
              <span>
                <Sparkles /> AI利用状況
              </span>
              <b>{me.plan}</b>
            </span>
            <progress value={me.usage} max={Math.max(me.limit, 1)} />
            <small>
              今月 {me.usage} / {me.limit} 回
            </small>
          </button>
          {me.admin && nav(6)}
          {nav(5)}
          {signOut}
        </div>
      </aside>
      <main className="content">
        <header className="spread top">
          <div className="row">
            <button className="icon mobile" onClick={() => showMore(true)} aria-label="メニュー">
              <Menu />
            </button>
            <Brand />
            <h2>{pages[page]}</h2>
          </div>
          <div className="row">
            {preview && <small className="demo">デモ</small>}
            <button className="icon" aria-label="お知らせ" onClick={() => setBell(true)}>
              <Bell />
              {!!(me.notice || upcoming.length || digest.length) && <i />}
            </button>
            <button className="user" onClick={() => showMore(true)}>
              <span className="avatar">{me.email.slice(0, 1).toUpperCase()}</span>
              <span>{me.email.split('@')[0]}</span>
              <ChevronDown />
            </button>
          </div>
        </header>
        <div className="body stack">
          {page !== 0 && <h2 className="mobile">{pages[page]}</h2>}
          {!!me.notice && <p className="panel">{me.notice}</p>}
          {failure && (
            <div role="alert">
              {failure}
              <Action run={refresh}>再読み込み</Action>
            </div>
          )}
          {page === 0 && (
            <>
              <section className="hero">
                <div className="greeting">
                  <div className="row">
                    <Sun />
                    {morning}
                  </div>
                  <h1>おはようございます</h1>
                  <p>今日も、あなたに合う仕事を見つけましょう。</p>
                </div>
                <div className="stats">
                  {stats.map((Icon, i) => (
                    <button key={i} onClick={() => go(i === 4 ? 3 : 1, i)}>
                      <span>
                        <Icon />
                      </span>
                      <div>
                        <small>{filters[i]}</small>
                        <strong>{loading ? '–' : subset(jobs, i).length}</strong> 件
                      </div>
                    </button>
                  ))}
                </div>
              </section>
              {!ready && (
                <div className="panel spread">
                  <div>
                    <h3>プロフィールを登録しましょう</h3>経歴や希望条件から、おすすめ求人を選びます。
                  </div>
                  <button className="primary" onClick={() => go(4)}>
                    登録する
                    <ChevronRight />
                  </button>
                </div>
              )}
            </>
          )}
          {page === 1 && (
            <div className="stack tight">
              <label className="search">
                <Search />
                <input
                  type="search"
                  placeholder="企業名・職種・勤務地・技術で検索"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </label>
              <div className="chips">
                {[5, 0, 1, 2, 3, 6, 7, 8].map((i) => (
                  <button
                    key={i}
                    className={filter === i ? 'active' : ''}
                    onClick={() => {
                      setFilter(i)
                      setLimit(12)
                    }}
                  >
                    {filters[i]} {subset(jobs, i).length}
                  </button>
                ))}
              </div>
            </div>
          )}
          {page <= 1 && (
            <section className="stack results">
              <div className="spread">
                <h2>
                  {page === 0 && ready ? (
                    <>
                      <Sparkles />
                      今日のおすすめ
                    </>
                  ) : page === 0 ? (
                    'すべての求人'
                  ) : (
                    filters[filter]
                  )}
                  <small>{visible.length}件</small>
                </h2>
                <div className="row">
                  <label className="sort">
                    <ListFilter />
                    <select aria-label="並び順" value={sort} onChange={(e) => setSort(e.target.value)}>
                      {['マッチ度順', '新着順', '年収順'].map((s) => (
                        <option key={s}>{s}</option>
                      ))}
                    </select>
                  </label>
                  {page === 0 && (
                    <button className="link all" onClick={() => go(1)}>
                      すべての求人
                      <ChevronRight />
                    </button>
                  )}
                </div>
              </div>
              {loading ? (
                <p>読み込み中…</p>
              ) : !visible.length ? (
                <div className="empty panel">
                  <Search />
                  <h3>該当する求人はありません</h3>
                  <button onClick={() => go(1)}>すべての求人を見る</button>
                </div>
              ) : (
                <>
                  <div className="cards">
                    {visible.slice(0, limit).map((j) => (
                      <Card key={j.id} job={j} open={open} save={save} />
                    ))}
                  </div>
                  {limit < visible.length && (
                    <button className="more" onClick={() => setLimit(limit + 12)}>
                      さらに表示
                      <ChevronDown />
                    </button>
                  )}
                </>
              )}
            </section>
          )}
          {page === 2 && <Tracker jobs={jobs} open={open} save={save} />}
          {page === 3 && (
            <>
              <h2>
                <CalendarDays />
                面接予定
              </h2>
              {upcoming.map((j) => (
                <button className="panel spread" key={j.id} onClick={() => open(j, 3)}>
                  <div className="stack appointment">
                    <span>
                      <Clock3 /> {j.state?.interview.replace('T', ' ')}（日本時間）
                    </span>
                    <strong>{j.company}</strong>
                    {j.title}
                  </div>
                  <ChevronRight />
                </button>
              ))}
              {!upcoming.length && (
                <div className="empty panel">
                  <CalendarDays />
                  <h3>面接の予定はありません</h3>
                  <p>応募管理から面接日時を登録できます。</p>
                  <button onClick={() => go(2)}>応募管理へ</button>
                </div>
              )}
              <h2>面接対策</h2>
              {jobs
                .filter((j) => statuses.indexOf(status(j)) >= 3 && statuses.indexOf(status(j)) <= 10)
                .map((j) => (
                  <button className="panel spread" key={j.id} onClick={() => open(j, 3)}>
                    {j.company} · {j.title}
                    <ChevronRight />
                  </button>
                ))}
            </>
          )}
          {page === 4 && preview && (
            <p className="panel">デモ環境です。実際の個人情報は入力せず、架空の経歴でお試しください。</p>
          )}
          {page === 4 && (
            <Editor
              me={me}
              saved={async (m) => {
                await update(m)
                go(0)
                say('プロフィールを更新しました')
              }}
            />
          )}
          {page === 5 && <Preferences me={me} update={update} say={say} />}
          {page === 6 && me.admin && <Operations say={say} />}
        </div>
      </main>
      {selected && (
        <JobView
          key={selected.job.id}
          initial={selected.tab}
          job={selected.job}
          save={save}
          me={me}
          close={() => setSelected(null)}
          update={update}
        />
      )}
      {more && (
        <Modal title="メニュー" close={() => showMore(false)}>
          <p>{me.email}</p>
          {nav(4)}
          {nav(5)}
          {me.admin && nav(6)}
          {signOut}
        </Modal>
      )}
      {bell && (
        <Modal title="お知らせ" close={() => setBell(false)}>
          <p>{me.notice || (!digest.length && !upcoming.length ? '新しいお知らせはありません' : '')}</p>
          {!!digest.length && (
            <>
              <h3>{dateJP(me.digest?.at || '')} のおすすめ</h3>
              {digest.map((j) => (
                <button
                  key={j.id}
                  onClick={() => {
                    setBell(false)
                    open(j)
                  }}
                >
                  {j.company} · {j.title}
                </button>
              ))}
            </>
          )}
          {upcoming.length > 0 && <button onClick={() => go(3)}>面接予定 {upcoming.length}件</button>}
        </Modal>
      )}
      {toast && (
        <div role="status" className="toast">
          {toast}
        </div>
      )}
    </div>
  )
}

function App() {
  const [config, set] = useState<Config | null>(null),
    [me, enter] = useState<Me | null>(null),
    [error, fail] = useState('')
  useEffect(() => {
    const clear = () => enter(null)
    window.addEventListener('signedout', clear)
    Promise.all([api<Config>('/config'), api<Me>('/me').catch(() => null)])
      .then(([c, m]) => {
        enter(m)
        set(c)
      })
      .catch((e) => fail(err(e)))
    return () => window.removeEventListener('signedout', clear)
  }, [])
  if (!config) return <div className="login">{error || '読み込み中…'}</div>
  return me ? (
    <Dashboard me={me} key={me.id} enter={enter} preview={config.preview} />
  ) : (
    <Login config={config} enter={enter} />
  )
}
createRoot(document.getElementById('root')!).render(<App />)
