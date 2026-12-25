import { useEffect, useState } from 'react'
import { api, rupee } from '../api'

const STEPS = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']
export default function Orders({ version }) {
  const [orders, setOrders] = useState(null); const [err, setErr] = useState('')
  const load = () => api('/api/orders').then(setOrders).catch(e => setErr(e.message))
  useEffect(() => { load(); const t = setInterval(load, 4000); return () => clearInterval(t) }, [version])
  async function cancel(id) { try { await api(`/api/orders/${id}/cancel`, { method: 'POST' }); load() } catch (e) { setErr(e.message) } }
  if (!orders) return <div className="p-4 font-display text-xl">{err || 'Loading orders…'}</div>
  return (
    <div className="mx-auto max-w-2xl space-y-3 p-4">
      <h2 className="font-display text-3xl tracking-wide"><span className="squiggle">Your orders</span> <span className="rounded-full border-2 border-ink bg-mint px-2 align-middle font-sans text-xs font-extrabold">live</span></h2>
      {err && <div role="alert" className="wobbly bg-bubblegum/40 p-2 text-sm font-bold">{err}</div>}
      {orders.length === 0 && <div className="font-display text-xl">No orders yet. Hungry? 🍕</div>}
      {orders.map(o => (
        <div key={o.order_id} className="card anim-pop p-4">
          <div className="flex items-start justify-between"><div><div className="font-display text-xl tracking-wide">#{o.order_id} · {o.restaurant_name}</div><div className="text-xs font-semibold text-slate-600">{o.items.map(i => `${i.quantity}× ${i.name}`).join(', ')}</div></div><div className="font-display text-xl">{rupee(o.total)}</div></div>
          {o.status === 'CANCELLED' ? <div className="wobbly mt-3 bg-bubblegum/40 p-2 text-sm font-bold">Cancelled 🙈</div> : <>
            <div className="relative mt-4 h-8" aria-hidden="true">
              <div className="absolute inset-x-2 top-5 border-t-[3px] border-dashed border-ink/40" />
              <span className="absolute top-0 text-2xl transition-all duration-1000 ease-out" style={{ left: `calc(${(Math.max(STEPS.indexOf(o.status), 0) / (STEPS.length - 1)) * 92}% )` }}>{o.status === 'DELIVERED' ? '🎉' : '🛵'}</span>
            </div>
            <ol className="mt-1 flex items-center gap-1 text-[11px] font-extrabold">{STEPS.map((s, i) => { const at = STEPS.indexOf(o.status); return <li key={s} className={`wobbly flex-1 px-1 py-1 text-center transition-colors duration-500 ${i < at ? 'bg-mint' : i === at ? 'bg-lemon anim-beat' : 'border-dashed bg-white/70 text-slate-500'}`}>{s.replace(/_/g, ' ')}</li> })}</ol></>}
          <div className="mt-3 flex items-center justify-between text-xs font-bold"><span>{o.minutes_remaining != null ? `~${o.minutes_remaining} min remaining (ETA ${o.eta_minutes} min)` : o.status === 'DELIVERED' ? 'Delivered' : ''}</span>{o.can_cancel && <button className="btn-ghost" onClick={() => cancel(o.order_id)}>Cancel order</button>}</div>
        </div>))}
    </div>
  )
}
