import { apiFetch, API_BASE, authHeaders } from './client'

export const fetchJobs = () => apiFetch('/jobs')
export const fetchJob = (id) => apiFetch(`/jobs/${id}`)
export const createJob = (data) => apiFetch('/jobs', { method: 'POST', body: JSON.stringify(data) })
export const deleteJob = (id) => apiFetch(`/jobs/${id}`, { method: 'DELETE' })
export const fetchTargets = (id) => apiFetch(`/jobs/${id}/targets`)
export const fetchLayers = (id) => apiFetch(`/jobs/${id}/layers`)
export const retryJob = (id) => apiFetch(`/jobs/${id}/retry`, { method: 'POST' })

export async function uploadJobPhoto(id, file) {
  const fd = new FormData()
  fd.append('file', file)
  const res = await fetch(`${API_BASE}/jobs/${id}/image`, {
    method: 'POST',
    headers: authHeaders(),
    body: fd,
  })
  if (!res.ok && res.status !== 204) throw new Error('Error subiendo imagen')
}

export const jobImageUrl = (id) => `${API_BASE}/jobs/${id}/image`
