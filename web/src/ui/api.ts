import type { ProviderBudget, ScheduleView, State } from './types'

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
export const getProviderBudget = () => request<ProviderBudget>('/api/budget')
export const savePreferences = (value: Record<string, unknown>) =>
  request<{ preferences: Record<string, unknown> }>('/api/preferences', { method: 'POST', body: JSON.stringify(value) })
export const startRun = (value: Record<string, unknown>) =>
  request<{ session_id: string; duplicate: boolean }>('/api/runs', { method: 'POST', body: JSON.stringify(value) })
export const submitReview = (value: Record<string, unknown>) =>
  request('/api/reviews', { method: 'POST', body: JSON.stringify(value) })
export const markDownloaded = (value: { candidate_id?: string; revision_id?: string; keys?: string[] }) =>
  request<{ downloaded_revisions: string[] }>('/api/downloads', { method: 'POST', body: JSON.stringify(value) })
export const submitFeedback = (value: Record<string, unknown>) =>
  request('/api/feedback', { method: 'POST', body: JSON.stringify(value) })
export const importFeedback = (ratings: unknown) =>
  request<{ imported: number; duplicates: number }>('/api/feedback/import', {
    method: 'POST', body: JSON.stringify({ ratings }),
  })
export const resetFeedbackLearning = () =>
  request<{ preserved_feedback_events: number }>('/api/feedback/reset', { method: 'POST', body: '{}' })
export const withdrawFeedback = (candidateId: string, revisionId: string) =>
  request<{ withdrawn_from_learning: number }>('/api/feedback/withdraw', {
    method: 'POST', body: JSON.stringify({ candidate_id: candidateId, revision_id: revisionId }),
  })
export const recordRegenerationRequest = (value: Record<string, unknown>) =>
  request('/api/feedback/regeneration-request', { method: 'POST', body: JSON.stringify(value) })
export const regenerateMusic = (candidate: string, revision: string) =>
  request(`/api/regenerate/music/${candidate}/${encodeURIComponent(revision)}`, { method: 'POST', body: '{}' })
export const regenerateComponent = (
  component: 'background' | 'transformation' | 'typography' | 'content',
  candidate: string,
  revision: string,
  options: Record<string, unknown> = {},
) =>
  request(`/api/regenerate/${component}/${candidate}/${encodeURIComponent(revision)}`, {
    method: 'POST',
    body: JSON.stringify(options),
  })
export const reviewBackground = (candidate: string, revision: string, status: 'accepted' | 'rejected', rightsConfirmed: boolean) =>
  request('/api/background-review', { method: 'POST', body: JSON.stringify({ candidate_id: candidate, revision_id: revision, status, rights_confirmed: rightsConfirmed }) })
export const resumeRun = (sessionId: string, live = true) =>
  request(`/api/sessions/${sessionId}/resume`, { method: 'POST', body: JSON.stringify({ live }) })
export const getSchedule = () => request<ScheduleView>('/api/schedule')
export const saveSchedule = (value: Record<string, unknown>) =>
  request<ScheduleView>('/api/schedule', { method: 'POST', body: JSON.stringify(value) })
export const runScheduleNow = (requestId: string) =>
  request<{ state: string; execution?: unknown }>('/api/schedule/run-now', { method: 'POST', body: JSON.stringify({ request_id: requestId }) })
export const recoverSchedule = (executionId?: string) =>
  request<{ state: string; execution?: unknown }>('/api/schedule/recover', { method: 'POST', body: JSON.stringify({ execution_id: executionId }) })
