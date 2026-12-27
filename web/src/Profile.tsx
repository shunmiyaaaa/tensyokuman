import { useEffect, useState } from 'react'
import { Download, FileUp, Plus, Save, Sparkles, Trash2, X } from 'lucide-react'
import { api, dateJP, type Me, type Pref, type Profile } from './api'
import { Action } from './utils'
const fields =
  '経験職種 プログラミング言語 フレームワーク データベース クラウド インフラ マネジメント経験 担当工程 業界経験 資格 実績 個人開発 ポートフォリオ GitHub AI駆動開発経験'.split(
    ' ',
  )
const conditions =
  '希望年収 最低希望年収 勤務地 フルリモート 週の出社可能回数 フレックスタイム 残業時間 雇用形態 希望職種 希望業界 企業規模 上場、未上場 自社サービス 受託開発 SES 客先常駐 希望技術 避けたい技術 AI活用状況 英語利用 マネジメント志向 スペシャリスト志向 休日 副業 福利厚生 転職希望時期'.split(
    ' ',
  )
const priorities = '必須 かなり重視 重視 できれば 気にしない 除外'.split(' ')
type Version = { id: number; filename: string; at: string }
export function Editor({ me, saved }: { me: Me; saved: (m: Me) => Promise<void> }) {
  const [p, set] = useState(me.profile),
    [skills, type] = useState(p.skills.join(', '))
  const [file, choose] = useState<File | null>(null),
    [text, write] = useState(''),
    [request, ask] = useState('')
  const [history, log] = useState<Version[]>([]),
    [message, say] = useState('')
  const getHistory = () => api<Version[]>('/history').then(log)
  useEffect(() => {
    getHistory().catch(() => {})
  }, [])
  const prefs = p.preferences
  const setPrefs = (preferences: Pref[]) => set({ ...p, preferences })
  const patch = (i: number, change: Partial<Pref>) =>
    setPrefs(prefs.map((v, k) => (k === i ? { ...v, ...change } : v)))
  function preview(data: Profile) {
    set({ ...data, preferences: prefs })
    type(data.skills.join(', '))
    say('経歴を反映しました。以下の内容を確認・修正してから保存してください。')
  }
  async function extract() {
    const body = new FormData()
    if (file) {
      if (file.size > 5242880) throw new Error('ファイルは5MB以下にしてください')
      body.append('file', file)
    } else body.append('text', text)
    preview(await api('/extract', body))
    await getHistory()
  }
  return (
    <>
      <section className="panel stack">
        <h2>
          <FileUp />
          履歴書・職務経歴書から取り込む
        </h2>
        <small>
          PDF・Word（.docx）・テキスト、5MBまで。
          {me.ai && me.consent && !me.disabled.includes('extract') ? '外部AIに送信されます。' : 'ローカルで抽出します。'}{' '}
          氏名・連絡先などはあらかじめ除いてください。
        </small>
        <input
          type="file"
          aria-label="履歴書・職務経歴書"
          accept=".pdf,.docx,.txt"
          onChange={(e) => choose(e.target.files?.[0] || null)}
        />
        <textarea
          aria-label="経歴テキスト"
          disabled={!!file}
          value={text}
          onChange={(e) => write(e.target.value)}
          placeholder="または経歴をテキストで貼り付け"
          rows={3}
          maxLength={60000}
        />
        <Action disabled={!file && !text.trim()} run={extract}>
          <Sparkles />
          経歴を読み取る
        </Action>
        {!!history.length && (
          <details>
            <summary>取り込み履歴（{history.length}）</summary>
            {history.map((v) => (
              <div className="spread" key={v.id}>
                <Action className="link" run={async () => preview(await api('/history/' + v.id))}>
                  {dateJP(v.at)}　{v.filename}
                </Action>
                <Action
                  run={async () => {
                    if (confirm('履歴を削除しますか？')) {
                      await api('/history/' + v.id, undefined, 'DELETE')
                      await getHistory()
                    }
                  }}
                >
                  削除
                </Action>
              </div>
            ))}
          </details>
        )}
        {message && <p role="status">{message}</p>}
      </section>
      <section className="panel stack">
        <h2>職務経歴</h2>
        <label>
          職務要約
          <textarea
            rows={5}
            value={p.summary}
            maxLength={4000}
            onChange={(e) => set({ ...p, summary: e.target.value })}
          />
        </label>
        <div className="columns">
          <label>
            保有スキル（カンマ区切り）
            <input value={skills} onChange={(e) => type(e.target.value)} placeholder="Python, AWS, Docker" />
          </label>
          <label>
            実務経験（年）
            <input
              type="number"
              min={0}
              max={90}
              step={0.1}
              value={p.years ?? ''}
              onChange={(e) => set({ ...p, years: e.target.value ? Number(e.target.value) : null })}
            />
          </label>
        </div>
        <details>
          <summary>経験職種・資格などの詳細</summary>
          <div className="columns">
            {Array.from(new Set([...fields, ...Object.keys(p.details)])).map((k) => (
              <label key={k}>
                {k}
                <textarea
                  value={p.details[k] || ''}
                  maxLength={2000}
                  onChange={(e) => set({ ...p, details: { ...p.details, [k]: e.target.value } })}
                />
              </label>
            ))}
          </div>
        </details>
      </section>
      <section className="panel stack">
        <h2>希望条件</h2>
        <textarea
          value={request}
          maxLength={3000}
          aria-label="希望条件を文章で入力"
          placeholder="例　年収800万円以上、フルリモート希望。SESは避けたい。"
          onChange={(e) => ask(e.target.value)}
        />
        <Action
          disabled={!request.trim()}
          run={async () => {
            const next = await api<Pref[]>('/preferences', { text: request })
            if (!next.length) throw new Error('希望条件を読み取れませんでした。手動で追加してください。')
            setPrefs([...prefs.filter((v) => !next.some((w) => v.key === w.key)), ...next])
          }}
        >
          <Sparkles />
          文章から条件を反映
        </Action>
        <small>
          年収は万円単位で入力してください。「必須」にすると条件が不明な求人もおすすめに表示されません。
        </small>
        {prefs.map((item, i) => (
          <div key={i} className="pref">
            <select aria-label="項目" value={item.key} onChange={(e) => patch(i, { key: e.target.value })}>
              {Array.from(new Set([...conditions, item.key])).map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
            <input
              aria-label={item.key}
              value={item.value}
              maxLength={500}
              placeholder={
                item.key.includes('年収') ? '800' : item.key === '勤務地' ? '東京' : '希望する内容'
              }
              onChange={(e) => patch(i, { value: e.target.value })}
            />
            <select
              aria-label="優先度"
              value={item.priority}
              onChange={(e) => patch(i, { priority: e.target.value })}
            >
              {priorities.map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
            <button
              className="icon"
              aria-label="条件を削除"
              onClick={() => setPrefs(prefs.filter((_, k) => k !== i))}
            >
              <X />
            </button>
          </div>
        ))}
        <button onClick={() => setPrefs([...prefs, { key: '希望年収', value: '', priority: '重視' }])}>
          <Plus />
          条件を追加
        </button>
      </section>
      <Action
        className="primary sticky"
        run={async () =>
          saved(
            await api(
              '/profile',
              {
                ...p,
                skills: skills
                  .split(/[,、，\n]/)
                  .map((s) => s.trim())
                  .filter(Boolean),
                preferences: prefs.filter((s) => s.value.trim()),
              },
              'PUT',
            ),
          )
        }
      >
        <Save />
        プロフィールを保存
      </Action>
    </>
  )
}
export function Preferences({
  me,
  update,
  say,
}: {
  me: Me
  update: (m: Me) => Promise<void>
  say: (s: string) => void
}) {
  async function settings(change: Partial<Me>) {
    await update(await api('/settings', { excluded: me.excluded, notify: me.notify, ...change }, 'PUT'))
    say('設定を変更しました')
  }
  const [weights, set] = useState(me.learned)
  useEffect(() => {
    set(me.learned)
  }, [me])
  return (
    <>
      <section className="panel stack">
        <h2>アカウント</h2>
        <p>
          {me.email} · ID {me.id} · {me.plan}
        </p>
        <Action run={() => settings({ notify: !me.notify })}>
          通知対象の作成を{me.notify ? 'オフ' : 'オン'}にする
        </Action>
        <h3>
          AI利用状況　{me.usage} / {me.limit} 回
        </h3>
        <p>
          {me.ai ? 'OpenAIを利用できます。' : '外部AIは現在停止中です。'}{' '}
          同意すると経歴・希望条件・求人情報等の必要部分がOpenAIに送信されます。個人情報を含めないでください。
        </p>
        <label className="row">
          <input
            type="checkbox"
            checked={me.consent}
            disabled={!me.ai && !me.consent}
            onChange={(e) => settings({ consent: e.target.checked }).catch((e) => alert(e.message))}
          />
          外部AIでの処理に同意する
        </label>
      </section>
      <section className="panel stack">
        <h2>おすすめから除外した企業</h2>
        {!me.excluded.length && '除外した企業はありません。'}
        {me.excluded.map((c) => (
          <div className="spread" key={c}>
            {c}
            <Action run={() => settings({ excluded: me.excluded.filter((s) => s !== c) })}>解除</Action>
          </div>
        ))}
      </section>
      <section className="panel stack">
        <h2>行動から推測した好み</h2>
        <p>数値が大きいほど優先します。明示した希望条件は変わりません。</p>
        <div className="columns">
          {Object.entries(weights).map(([k, v]) => (
            <label key={k}>
              {k}（{v}）
              <input
                type="range"
                min={-5}
                max={5}
                value={v}
                onChange={(e) => set({ ...weights, [k]: Number(e.target.value) })}
              />
            </label>
          ))}
        </div>
        <Action run={() => settings({ learned: weights })}>好みを保存</Action>
        <Action
          run={async () => {
            if (confirm('推薦の学習履歴を削除しますか？')) {
              await api('/reset', {})
              await update(await api('/me'))
            }
          }}
        >
          推薦履歴をリセット
        </Action>
      </section>
      <section className="panel stack">
        <h2>データ管理</h2>
        <a href="/api/export" download className="button">
          <Download />
          データを出力
        </a>
        <Action
          className="danger"
          run={async () => {
            if (
              prompt('削除すると復元できません。削除を希望する場合はメールアドレスを入力してください。') ===
              me.email
            ) {
              await api('/account', undefined, 'DELETE')
              location.reload()
            }
          }}
        >
          <Trash2 />
          アカウントを削除
        </Action>
      </section>
    </>
  )
}
