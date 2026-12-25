import { useEffect, useState } from 'react'
import { api, rupee } from '../api'

const CUISINES = ['', 'South Indian', 'North Indian', 'Chinese', 'Street Food', 'Healthy', 'Seafood', 'Biryani', 'Desserts']
export default function Discover({ onCartChange }) {
  const [f, setF] = useState({ cuisine: '', max_price: '', min_rating: '', max_eta_minutes: '', vegetarian_only: false })
  const [res, setRes] = useState(null); const [err, setErr] = useState(''); const [loading, setLoading] = useState(false)
  const [menu, setMenu] = useState(null)
  async function search(e) {
    e?.preventDefault(); setErr(''); setLoading(true)
    const q = new URLSearchParams({ limit: 20 }); Object.entries(f).forEach(([k, v]) => v !== '' && v !== false && q.set(k, v))
    try { setRes(await api('/api/restaurants?' + q)) } catch (e) { setErr(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { search() }, [])
  return (
    <div className="p-4">
      <form onSubmit={search} className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-6">
        <select className="input" value={f.cuisine} onChange={e => setF({ ...f, cuisine: e.target.value })}>{CUISINES.map(c => <option key={c} value={c}>{c || 'Any cuisine'}</option>)}</select>
        <input className="input" type="number" placeholder="Max ₹ / dish" value={f.max_price} onChange={e => setF({ ...f, max_price: e.target.value })} />
        <input className="input" type="number" step="0.1" max="5" placeholder="Min rating" value={f.min_rating} onChange={e => setF({ ...f, min_rating: e.target.value })} />
        <input className="input" type="number" placeholder="Max ETA (min)" value={f.max_eta_minutes} onChange={e => setF({ ...f, max_eta_minutes: e.target.value })} />
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.vegetarian_only} onChange={e => setF({ ...f, vegetarian_only: e.target.checked })} />Veg only</label>
        <button className="btn-primary" disabled={loading}>{loading ? 'Searching…' : 'Search'}</button>
      </form>
      <p className="mb-3 text-xs font-semibold text-slate-600">Results always respect your diet and allergens. Closed restaurants are hidden.</p>
      {err && <div role="alert" className="wobbly mb-3 bg-bubblegum/40 p-2 text-sm font-bold">{err}</div>}
      {res && res.count === 0 && <div className="font-display text-xl">🫥 No restaurants match. Try relaxing a filter.</div>}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {res?.restaurants.map((r, i) => (
          <button key={r.id} onClick={() => setMenu(r.id)} className="card tilt anim-pop p-4 text-left" style={{ '--tilt': (i % 2 ? 0.8 : -0.8) + 'deg', animationDelay: Math.min(i, 8) * 40 + 'ms' }}>
            <div className="flex items-start justify-between"><div className="font-display text-lg tracking-wide">{r.name}</div><span className="rounded-full border-2 border-ink bg-mint px-2 text-xs font-extrabold">★ {r.rating}</span></div>
            <div className="text-xs font-semibold text-slate-600">{r.cuisine} · {r.distance_km} km · ~{r.eta_minutes} min</div>
            {r.description_flagged && <div className="mt-1 text-xs font-bold text-orange-700">⚠ description hidden (suspicious text)</div>}
            <ul className="mt-2 space-y-0.5 text-sm">{r.matching_dishes.slice(0, 3).map(d => <li key={d.id} className="flex justify-between"><span className="truncate">{d.name}</span><span>{rupee(d.price)}</span></li>)}</ul>
          </button>))}
      </div>
      {menu && <Menu id={menu} onClose={() => setMenu(null)} onCartChange={onCartChange} />}
    </div>
  )
}

function Menu({ id, onClose, onCartChange }) {
  const [m, setM] = useState(null); const [err, setErr] = useState(''); const [note, setNote] = useState('')
  useEffect(() => { api(`/api/restaurants/${id}/menu`).then(setM).catch(e => setErr(e.message)) }, [id])
  async function add(d) {
    setNote('')
    try { await api('/api/cart/items', { method: 'POST', body: { dish_id: d.id } }); setNote(`Added ${d.name}`); onCartChange() }
    catch (e) { setNote(e.message) }
  }
  return (
    <div className="fixed inset-0 z-30 flex items-end justify-center bg-ink/50 sm:items-center" onClick={onClose}>
      <div className="card anim-pop max-h-[85vh] w-full max-w-2xl overflow-y-auto p-4" onClick={e => e.stopPropagation()}>
        {err && <div role="alert" className="text-red-700">{err}</div>}
        {!m && !err && <div>Loading menu…</div>}
        {m && <>
          <div className="mb-1 flex items-center justify-between"><h3 className="font-display text-2xl tracking-wide">{m.restaurant.name}</h3><button className="btn-ghost" onClick={onClose}>Close</button></div>
          <div className="mb-2 text-xs font-semibold text-slate-600">{m.restaurant.cuisine} · ~{m.restaurant.eta_minutes}+ min {!m.restaurant.is_open && <b className="text-rose-700">· CLOSED — cannot order</b>}</div>
          {note && <div role="status" className="wobbly anim-pop mb-2 bg-mint/50 p-2 text-sm font-bold">{note}</div>}
          <ul className="divide-y-2 divide-dashed divide-ink/15">{m.dishes.map(d => (
            <li key={d.id} className={`flex items-center justify-between gap-2 py-2 ${d.allowed ? '' : 'opacity-50'}`}>
              <div className="min-w-0"><div className="truncate text-sm font-medium"><span className={`mr-1 inline-block h-2 w-2 rounded-full ${d.veg_type === 'veg' ? 'bg-green-600' : d.veg_type === 'egg' ? 'bg-yellow-500' : 'bg-red-600'}`} />{d.name}</div>
                <div className="text-xs font-semibold text-slate-600">🌶 {d.spice_level} · {d.prep_minutes} min prep {d.allergens.length > 0 && `· contains ${d.allergens.join(', ')}`}</div>
                {!d.allowed && <div className="text-xs font-bold text-rose-700">Blocked: {d.blocked_reason}</div>}</div>
              <div className="flex items-center gap-2"><span className="text-sm">{rupee(d.price)}</span><button className="btn-ghost" disabled={!d.allowed || !m.restaurant.is_open} onClick={() => add(d)}>Add</button></div>
            </li>))}</ul></>}
      </div>
    </div>
  )
}
