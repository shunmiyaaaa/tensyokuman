import { useEffect, useState } from 'react'
import { api, dateJP, err, type Admin } from './api'
import { Action } from './utils'
type Account = { id: number; plan: string; monthly_limit: number | null }
export function Operations({ say }: { say: (s: string) => void }) {
  const [data, set] = useState<(Admin & { accounts: Account[] }) | null>(null),
    [slug, type] = useState('')
  async function refresh() {
    set(await api('/admin'))
  }
  useEffect(() => {
    refresh().catch((e) => say(err(e)))
  }, [])
  async function run(route: string, body: unknown, method = 'POST') {
    await api('/admin' + route, body, method)
    await refresh()
    say('更新しました')
  }
  if (!data) return <p>読み込み中…</p>
  const { enabled, notice, maintenance, plans, disabled, accounts } = data
  return (
    <>
      <div className="columns">
        {[
          data.users,
          data.active,
          data.companies,
          data.jobs,
          data.new_jobs,
          data.closed,
          data.usage,
          data.cost.toFixed(5),
          Math.round(data.average_ms),
          data.failures,
        ].map((n, i) => (
          <div className="panel spread" key={i}>
            {
              [
                'ユーザー',
                'アクティブ',
                '企業',
                '求人',
                '新着',
                '掲載終了',
                'AI利用',
                '推定費用（USD）',
                'AI平均処理時間（ms）',
                'AI失敗回数',
              ][i]
            }
            <strong>{n}</strong>
          </div>
        ))}
      </div>
      <section className="panel stack">
        <h2>取得元</h2>
        {data.sources.map((s) => (
          <div key={s.id} className="spread">
            <div>
              {s.kind} / {s.slug}
              <p>
                {dateJP(s.checked_at)} {s.last_error}
              </p>
            </div>
            <Action run={() => run('/sources/' + s.id, { enabled: !s.enabled }, 'PATCH')}>
              {s.enabled ? '停止' : '有効化'}
            </Action>
          </div>
        ))}
        <label>
          Leverの企業識別子
          <input value={slug} onChange={(e) => type(e.target.value)} placeholder="woven-by-toyota" />
        </label>
        <Action
          disabled={!slug.trim()}
          run={async () => {
            await run('/sources', { kind: 'lever', slug: slug.trim() })
            type('')
          }}
        >
          取得元を追加
        </Action>
        <Action
          run={async () => {
            await run('/sync', {})
            say('同期を予約しました。実行履歴で確認できます。')
          }}
        >
          求人を同期
        </Action>
      </section>
      <section className="panel stack">
        <h2>運営設定</h2>
        <label className="row">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(e) => set({ ...data, enabled: e.target.checked })}
          />
          外部AIを許可
        </label>
        <label className="row">
          <input
            type="checkbox"
            checked={maintenance}
            onChange={(e) => set({ ...data, maintenance: e.target.checked })}
          />
          メンテナンス
        </label>
        <label>
          お知らせ
          <textarea value={notice} onChange={(e) => set({ ...data, notice: e.target.value })} />
        </label>
        <h3>月間AI利用上限・外部AIを許可する機能</h3>
        {Object.entries(plans).map(([k, v]) => (
          <div className="stack tight" key={k}><label>
            {k}
            <input
              type="number"
              min={0}
              value={v}
              onChange={(e) => set({ ...data, plans: { ...plans, [k]: Number(e.target.value) } })}
            />
          </label>
          <div className="row flex">
            {Object.entries({extract:"書類解析", preferences:"希望条件",assessment:"詳細評価",documents:"応募書類",research:"企業研究",interview:"面接対策"}).map(([key,label])=>{
              const off=disabled[k] || []
              return <label className="row" key={key}><input type="checkbox" checked={!off.includes(key)}
                  onChange={e=>set({...data, disabled:{...disabled,[k]:e.target.checked?off.filter(f=>f!==key):[...off,key]}})}/>{label}</label>
            })}
          </div></div>
        ))}
        <button
          onClick={() => {
            const name = prompt('プラン名（半角英数字）')
            if (name && /^[A-Za-z0-9_-]{1,32}$/.test(name) && !(name in plans))
              set({ ...data, plans: { ...plans, [name]: 0 } })
          }}
        >
          プラン追加
        </button>
        <Action className="primary" run={() => run('', { notice, enabled, maintenance, plans, disabled }, 'PUT')}>
          設定を保存
        </Action>
        {accounts?.map((a, i) => {
          const edit = (change: Partial<Account>) =>
            set({ ...data, accounts: accounts.map((b, j) => (i === j ? { ...b, ...change } : b)) })
          return (
            <div key={a.id} className="pref">
              <span>ID {a.id}</span>
              <select aria-label="プラン" value={a.plan} onChange={(e) => edit({ plan: e.target.value })}>
                {Object.keys(plans).map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
              <input
                aria-label="個別上限"
                type="number"
                min={0}
                placeholder="個別上限"
                value={a.monthly_limit ?? ''}
                onChange={(e) => edit({ monthly_limit: e.target.value ? Number(e.target.value) : null })}
              />
              <Action
                run={() => run('/accounts/' + a.id, { plan: a.plan, monthly_limit: a.monthly_limit }, 'PUT')}
              >
                変更
              </Action>
            </div>
          )
        })}
      </section>
      <section className="panel stack">
        <div className="spread">
          <h2>実行履歴</h2>
          <Action run={refresh}>再読み込み</Action>
        </div>
        {data.runs.map((r, i) => (
          <p key={i}>
            {dateJP(r.at)} {r.status} {r.message}
          </p>
        ))}
      </section>
      <section className="panel stack">
        <h2>監査ログ</h2>
        {data.audit.map((r, i) => (
          <p key={i}>
            {dateJP(r.at)} {r.action}
          </p>
        ))}
      </section>
    </>
  )
}
