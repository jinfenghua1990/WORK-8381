/** Common API boundary for future domain modules. */
export async function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  if (!path.startsWith('/api/')) throw new Error('API path must start with /api/')
  const response = await fetch(path, { signal })
  if (!response.ok) throw new Error(`API request failed: ${response.status}`)
  return response.json() as Promise<T>
}

export async function apiSend<T>(path: string, method: 'POST' | 'PUT' | 'PATCH', body: unknown): Promise<T> {
  if (!path.startsWith('/api/')) throw new Error('API path must start with /api/')
  const response = await fetch(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  const payload = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = (payload as { detail?: unknown } | null)?.detail
    throw new Error(typeof detail === 'string' ? detail : `API request failed: ${response.status}`)
  }
  return payload as T
}

export async function apiUpload<T>(path: string, form: FormData): Promise<T> {
  if (!path.startsWith('/api/')) throw new Error('API path must start with /api/')
  const response = await fetch(path, { method: 'POST', body: form })
  const payload = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = (payload as { detail?: unknown } | null)?.detail
    throw new Error(typeof detail === 'string' ? detail : `API request failed: ${response.status}`)
  }
  return payload as T
}
