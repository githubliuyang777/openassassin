import { api } from './client'

export interface AlbLogSource {
  id: number
  name: string
  credential_id: number
  credential_name: string
  region: string
  bucket: string
  prefix: string
  created_at: string | null
  updated_at: string | null
}

export interface AlbLogSourceCreate {
  name: string
  credential_id: number
  region: string
  bucket: string
  prefix: string
}

export interface AlbLogSourceUpdate {
  name?: string
  credential_id?: number
  region?: string
  bucket?: string
  prefix?: string
}

export interface AlbLogTestResult {
  ok: boolean
  message: string
}

export interface AlbLogSummary {
  source_id: number
  start: string
  end: string
  scanned_objects: number
  scanned_lines: number
  matched_requests: number
  skipped_lines: number
  truncated: boolean
  truncation_reasons: string[]
}

export interface AlbLogIpItem {
  ip: string
  ip_location: string
  requests: number
  distinct_uris: number
  status_2xx: number
  status_3xx: number
  status_4xx: number
  status_5xx: number
  status_other: number
  bytes_sent: number
  first_seen: string | null
  last_seen: string | null
}

export interface AlbLogIpListResponse {
  summary: AlbLogSummary
  total: number
  page: number
  page_size: number
  items: AlbLogIpItem[]
}

export interface AlbLogUriItem {
  method: string
  uri: string
  requests: number
  status_2xx: number
  status_3xx: number
  status_4xx: number
  status_5xx: number
  status_other: number
  bytes_sent: number
  first_seen: string | null
  last_seen: string | null
}

export interface AlbLogUriListResponse {
  summary: AlbLogSummary
  ip: string
  total: number
  page: number
  page_size: number
  items: AlbLogUriItem[]
}

export interface AlbLogQueryParams {
  source_id: number
  start: string
  end: string
  ip?: string
  page?: number
  page_size?: number
}

export interface AlbLogExportPayload {
  source_id: number
  start: string
  end: string
  ip?: string
}

export function fetchAlbLogRegions() {
  return api.get<{ regions: string[] }>('/alb-logs/regions')
}

export function fetchAlbLogSources() {
  return api.get<AlbLogSource[]>('/alb-logs/sources')
}

export function createAlbLogSource(data: AlbLogSourceCreate) {
  return api.post<AlbLogSource>('/alb-logs/sources', data)
}

export function updateAlbLogSource(id: number, data: AlbLogSourceUpdate) {
  return api.put<AlbLogSource>(`/alb-logs/sources/${id}`, data)
}

export function deleteAlbLogSource(id: number) {
  return api.delete(`/alb-logs/sources/${id}`)
}

export function testAlbLogSource(id: number) {
  return api.post<AlbLogTestResult>(`/alb-logs/sources/${id}/test`, undefined, { timeout: 60000 })
}

export function fetchAlbLogIps(params: AlbLogQueryParams) {
  return api.get<AlbLogIpListResponse>('/alb-logs/ips', { params, timeout: 120000 })
}

export function fetchAlbLogIpUris(params: AlbLogQueryParams) {
  return api.get<AlbLogUriListResponse>('/alb-logs/ip-uris', { params, timeout: 120000 })
}

export function exportAlbLogCsv(payload: AlbLogExportPayload) {
  return api.post<Blob>('/alb-logs/export', payload, {
    responseType: 'blob',
    timeout: 120000,
  })
}
