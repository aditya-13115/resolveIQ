const BASE = '/api'

// Turn any error response into one readable sentence.
// FastAPI sends {detail: "text"} or, for validation errors (422),
// {detail: [{loc: [...], msg: "..."}]}. A proxy may send an HTML page.
export async function readableError(response) {
  let body = null
  try {
    body = await response.json()
  } catch {
    return `The API answered with an error (HTTP ${response.status}).`
  }
  const detail = body?.detail
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((d) => {
        const field = Array.isArray(d?.loc) ? d.loc.filter((p) => p !== 'body').join('.') : ''
        return field ? `${field}: ${d?.msg ?? 'invalid'}` : String(d?.msg ?? 'invalid')
      })
      .join('; ')
  }
  return `The API answered with an error (HTTP ${response.status}).`
}

async function request(path, init) {
  let r
  try {
    r = await fetch(`${BASE}${path}`, init)
  } catch {
    throw new Error("Couldn't reach the ResolveIQ API. Is it running on port 8000?")
  }
  if (!r.ok) throw new Error(await readableError(r))
  return r.json()
}

export function classify(message, { topK = 5, forceEscalate = false } = {}) {
  return request('/classify', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      message,
      top_k: topK,
      force_escalate: forceEscalate,
    }),
  })
}

export function getTaxonomy() {
  return request('/taxonomy')
}
