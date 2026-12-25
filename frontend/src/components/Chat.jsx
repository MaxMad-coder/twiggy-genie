import { useEffect, useRef, useState } from 'react'
import { api, chatStream, rupee } from '../api'
import { Confetti, Mascot } from './Doodles'

const SUGGESTIONS = ['Order something spicy under ₹300 that arrives in 30 minutes', 'Show me a light lunch', 'What is the status of my order?']
const CID_KEY = 'tg_conv'
const loadCid = () => { try { return sessionStorage.getItem(CID_KEY) } catch { return null } }

export default function Chat({ user, onCart, onOrder }) {
  const [msgs, setMsgs] = useState([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [pending, setPending] = useState(null)   // server-side pending confirmation (from stream 'done' state)
  const [boom, setBoom] = useState(0)             // confetti trigger
  const cid = useRef(loadCid())
  const abort = useRef(null)
  const end = useRef(null)

  useEffect(() => {
    if (!cid.current) return
    api(`/api/genie/conversations/${cid.current}`).then(c => {
      setMsgs(c.messages.map(m => ({ role: m.role, text: m.content, tools: (m.tool_trace || []).map(t => ({ name: t.tool, args: t.args, ok: t.ok, ms: t.latency_ms })) })))
      setPending(c.state.pending || null)
    }).catch(() => { cid.current = null })
  }, [])
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs])

  const patchLast = fn => setMsgs(m => { const c = [...m]; c[c.length - 1] = fn({ ...c[c.length - 1] }); return c })

  async function send(text) {
    text = (text ?? input).trim()
    if (!text || busy) return
    setInput(''); setBusy(true)
    setMsgs(m => [...m, { role: 'user', text }, { role: 'assistant', text: '', tools: [], streaming: true }])
    abort.current = new AbortController()
    try {
      await chatStream(text, cid.current, ev => {
        if (ev.type === 'conversation') { cid.current = ev.id; try { sessionStorage.setItem(CID_KEY, ev.id) } catch {} }
        else if (ev.type === 'text') patchLast(m => ({ ...m, text: m.text + ev.delta }))
        else if (ev.type === 'tool_call') patchLast(m => ({ ...m, tools: [...m.tools, { id: ev.id, name: ev.name, args: ev.args, running: true }] }))
        else if (ev.type === 'tool_result') patchLast(m => ({ ...m, tools: m.tools.map(t => t.id === ev.id ? { ...t, running: false, ok: ev.ok, ms: ev.latency_ms, data: ev.data } : t),
          preview: ev.ok && ev.name === 'preview_order' ? ev.data : m.preview }))
        else if (ev.type === 'cart') onCart(ev.cart)
        else if (ev.type === 'order') { onOrder(); setBoom(b => b + 1) }
        else if (ev.type === 'error') patchLast(m => ({ ...m, error: ev.message }))
        else if (ev.type === 'done') { setPending(ev.state?.pending || null); patchLast(m => ({ ...m, streaming: false, usage: ev.usage, ms: ev.latency_ms })) }
      }, abort.current.signal)
    } catch (e) { patchLast(m => ({ ...m, error: e.message, streaming: false })) }
    finally { setBusy(false); patchLast(m => ({ ...m, streaming: false })) }
  }

  const lastIdx = msgs.length - 1
  return (
    <div className="flex h-full flex-col">
      {boom > 0 && <Confetti key={boom} />}
      <div className="flex-1 space-y-4 overflow-y-auto p-4" aria-live="polite">
        {msgs.length === 0 && <div className="mx-auto mt-6 max-w-md text-center">
          <div className="flex justify-center"><Mascot size={130} float /></div><h2 className="mt-2 font-display text-3xl tracking-wide"><span className="squiggle">Hi, I'm Genie</span></h2>
          <p className="mt-2 text-sm font-semibold text-slate-600">Tell me what you feel like eating. I respect your {user.diet} diet{user.allergens.length ? ` and ${user.allergens.join(', ')} allergy` : ''}, and I never order without your confirmation.</p>
          <div className="mt-4 flex flex-col gap-2">{SUGGESTIONS.map(s => <button key={s} className="btn-ghost" onClick={() => send(s)}>{s}</button>)}</div></div>}
        {msgs.map((m, i) => <Bubble key={i} m={m} isLast={i === lastIdx} pending={pending} busy={busy} onSend={send} />)}
        <div ref={end} />
      </div>
      <form onSubmit={e => { e.preventDefault(); send() }} className="m-2 flex gap-2 rounded-2xl border-[2.5px] border-ink bg-white p-2" style={{ boxShadow: '4px 4px 0 #1d2340' }}>
        <input className="input !shadow-none" placeholder="e.g. a vegetarian dinner without dairy under ₹350" value={input} onChange={e => setInput(e.target.value)} disabled={busy} aria-label="Message Genie" />
        <button className="btn-primary" disabled={busy || !input.trim()}>{busy ? '…' : 'Send'}</button>
        <button type="button" className="btn-ghost" title="Start a new conversation" onClick={() => { cid.current = null; try { sessionStorage.removeItem(CID_KEY) } catch {} ; setMsgs([]); setPending(null) }}>New</button>
      </form>
    </div>
  )
}

function Bubble({ m, isLast, pending, busy, onSend }) {
  if (m.role === 'user') return <div className="flex justify-end"><div className="bubble-user max-w-[85%]">{m.text}</div></div>
  return (
    <div className="flex">
      <div className="max-w-[92%] space-y-2">
        {m.tools?.length > 0 && <details className="wobbly bg-sky/30 text-xs font-semibold" open={m.streaming}>
          <summary className="cursor-pointer px-2 py-1">🔧 {m.tools.length} tool call{m.tools.length > 1 ? 's' : ''}{m.ms ? ` · ${(m.ms / 1000).toFixed(1)}s` : ''}</summary>
          <ul className="divide-y-2 divide-dashed divide-ink/20">{m.tools.map((t, k) => (
            <li key={k} className="px-2 py-1"><span className="font-mono font-semibold">{t.name}</span>{' '}
              <span className="font-mono text-stone-500">{JSON.stringify(t.args)}</span>{' '}
              {t.running ? <span className="animate-pulse">running…</span> : t.ok ? <span className="font-bold text-emerald-700">✓ {t.ms}ms</span> : <span className="font-bold text-rose-700">✗ {t.data?.error?.code || 'error'}{t.data?.error?.message ? ` — ${t.data.error.message}` : ''}</span>}</li>))}</ul></details>}
        {(m.text || m.streaming) && <div className="bubble-bot whitespace-pre-wrap">{m.text || <span className="inline-flex items-center gap-2 font-semibold">Genie is thinking… <span aria-hidden="true" className="inline-flex gap-1"><i className="dot" /><i className="dot" /><i className="dot" /></span></span>}{m.streaming && m.text && <span className="animate-pulse">▍</span>}</div>}
        {m.preview && <PreviewCard p={m.preview} active={isLast && !busy && pending?.confirmation_id === m.preview.confirmation_id} onSend={onSend} />}
        {m.error && <div role="alert" className="wobbly bg-bubblegum/40 p-2 text-sm font-bold">{m.error}</div>}
      </div>
    </div>
  )
}

function PreviewCard({ p, active, onSend }) {
  const c = p.cart, hv = p.requires_extra_confirmation
  return (
    <div className={`card anim-pop p-3 text-sm ${hv ? '!bg-lemon/40' : ''}`}>
      <div className="mb-1 font-display text-lg tracking-wide">🧾 Order preview · {c.restaurant_name}</div>
      <ul className="space-y-0.5">{c.items.map(i => <li key={i.dish_id} className="flex justify-between"><span>{i.quantity}× {i.name}</span><span>{rupee(i.line_total)}</span></li>)}</ul>
      <div className="mt-2 flex justify-between border-t-2 border-dashed border-ink pt-2 font-display text-lg"><span>Total</span><span>{rupee(c.total)}</span></div>
      <div className="text-xs font-semibold text-slate-600">ETA ~{c.eta_minutes} min · expires in {Math.round(p.expires_in_seconds / 60)} min</div>
      {hv && <div className="wobbly mt-2 bg-lemon p-2 text-xs font-bold">⚠ This total is above {rupee(c.high_value_threshold)}. Please approve explicitly.</div>}
      {active ? <div className="mt-3 flex gap-2">
        <button className="btn-primary anim-nudge flex-1" onClick={() => onSend('yes, place it')}>{hv ? `Yes, I approve ${rupee(c.total)}` : 'Confirm & place order'}</button>
        <button className="btn-ghost" onClick={() => onSend("no, don't place it")}>Not now</button></div>
        : <div className="mt-2 text-xs font-semibold text-slate-500">Preview no longer active</div>}
    </div>
  )
}
