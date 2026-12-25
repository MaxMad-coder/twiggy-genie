const BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')
let token = null
try { token = localStorage.getItem('tg_token') } catch {}
export const getToken = () => token
export function setToken(t) { token = t; try { t ? localStorage.setItem('tg_token', t) : localStorage.removeItem('tg_token') } catch {} }

export class ApiError extends Error { constructor(msg, status, code) { super(msg); this.status = status; this.code = code } }

async function parseError(r) {
  let body = {}
  try { body = await r.json() } catch {}
  const e = body.error || {}
  const detail = typeof body.detail === 'string' ? body.detail : Array.isArray(body.detail) ? body.detail.map(d => d.msg).join('; ') : null
  return new ApiError(e.message || detail || `Request failed (${r.status})`, r.status, e.code)
}

export async function api(path, { method = 'GET', body } = {}) {
  let r
  try {
    r = await fetch(BASE + path, { method, headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) }, body: body ? JSON.stringify(body) : undefined })
  } catch { throw new ApiError('Cannot reach the server. It may be waking up — retry in a few seconds.', 0) }
  if (r.status === 401) { setToken(null); window.dispatchEvent(new Event('tg-logout')) }
  if (!r.ok) throw await parseError(r)
  return r.json()
}

/** POST /api/genie/chat and parse the SSE stream, calling onEvent for each JSON event. */
export async function chatStream(message, conversationId, onEvent, signal) {
  let r
  try {
    r = await fetch(BASE + '/api/genie/chat', { method: 'POST', signal, headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` }, body: JSON.stringify({ message, conversation_id: conversationId }) })
  } catch (e) { if (e.name === 'AbortError') return; throw new ApiError('Cannot reach the server.', 0) }
  if (!r.ok) throw await parseError(r)
  const reader = r.body.getReader(), dec = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += dec.decode(value, { stream: true })
    let i
    while ((i = buf.indexOf('\n\n')) >= 0) {
      const chunk = buf.slice(0, i); buf = buf.slice(i + 2)
      if (chunk.startsWith('data: ')) { try { onEvent(JSON.parse(chunk.slice(6))) } catch {} }
    }
  }
}
export const rupee = n => '₹' + Number(n ?? 0).toLocaleString('en-IN')
