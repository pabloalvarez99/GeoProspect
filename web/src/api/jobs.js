import { apiFetch } from './client'

export const fetchJobs = () => apiFetch('/jobs')
export const fetchJob = (id) => apiFetch(`/jobs/${id}`)
export const createJob = (data) => apiFetch('/jobs', { method: 'POST', body: JSON.stringify(data) })
export const deleteJob = (id) => apiFetch(`/jobs/${id}`, { method: 'DELETE' })
export const fetchTargets = (id) => apiFetch(`/jobs/${id}/targets`)
export const fetchLayers = (id) => apiFetch(`/jobs/${id}/layers`)
export const retryJob = (id) => apiFetch(`/jobs/${id}/retry`, { method: 'POST' })
export const interpretTarget = (jobId, clusterId) =>
  apiFetch(`/jobs/${jobId}/targets/${clusterId}/interpret`, { method: 'POST' })
