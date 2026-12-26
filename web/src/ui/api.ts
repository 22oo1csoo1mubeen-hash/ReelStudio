import type { State } from './types'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  const payload = await response.json().catch(() => ({})) as T & { error?: string }
  if (!response.ok) throw new Error(payload.error || `Request failed (${response.status})`)
  return payload
}

export const getState = (limit = 20) => request<State>(`/api/state?limit=${limit}`)
export const savePreferences = (value: Record<string, unknown>) =>
  request<{ preferences: Record<string, unknown> }>('/api/preferences', { method: 'POST', body: JSON.stringify(value) })
export const startRun = (value: Record<string, unknown>) =>
  request<{ session_id: string; duplicate: boolean }>('/api/runs', { method: 'POST', body: JSON.stringify(value) })
export const submitReview = (value: Record<string, unknown>) =>
  request('/api/reviews', { method: 'POST', body: JSON.stringify(value) })
export const regenerateMusic = (candidate: string, revision: string) =>
  request(`/api/regenerate/music/${candidate}/${encodeURIComponent(revision)}`, { method: 'POST', body: '{}' })
export const reviewBackground = (candidate: string, revision: string, status: 'accepted' | 'rejected', rightsConfirmed: boolean) =>
  request('/api/background-review', { method: 'POST', body: JSON.stringify({ candidate_id: candidate, revision_id: revision, status, rights_confirmed: rightsConfirmed }) })
export const resumeRun = (sessionId: string, live = false) =>
  request(`/api/sessions/${sessionId}/resume`, { method: 'POST', body: JSON.stringify({ live }) })
