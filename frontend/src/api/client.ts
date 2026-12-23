import axios from 'axios'
import { useAuthStore } from '@/stores/auth'
import router from '@/router'

export interface BatchDeleteResult {
  deleted: number
  missing: number[]
}

export const api = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.request.use((config) => {
  const auth = useAuthStore()
  if (auth.token && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${auth.token}`
  }
  return config
})

// 这些接口的 401 是凭据/验证码错误或登出本身，不能按会话过期处理
const AUTH_401_PATHS = [
  '/auth/login',
  '/auth/mfa/verify',
  '/auth/mfa/recovery',
  '/auth/mfa/setup/confirm',
  '/auth/logout',
]

function detailMessage(detail: unknown): string {
  if (typeof detail === 'string') return detail.trim()
  const items = Array.isArray(detail) ? detail : detail && typeof detail === 'object' ? [detail] : []
  const messages = items
    .map((item) => {
      if (typeof item === 'string') return item.trim()
      if (!item || typeof item !== 'object') return ''
      const record = item as Record<string, unknown>
      const raw = record.message ?? record.msg
      return typeof raw === 'string' ? raw.replace(/^Value error,\s*/, '').trim() : ''
    })
    .filter(Boolean)
  return messages.join('；')
}

async function extractErrorDetail(data: unknown): Promise<unknown> {
  if (typeof Blob !== 'undefined' && data instanceof Blob) {
    try {
      const text = await data.text()
      if (!text) return ''
      try {
        const parsed = JSON.parse(text)
        if (parsed && typeof parsed === 'object' && 'detail' in parsed) {
          return (parsed as Record<string, unknown>).detail
        }
        return text
      } catch {
        return text.slice(0, 300)
      }
    } catch {
      return undefined
    }
  }
  if (data && typeof data === 'object' && 'detail' in data) {
    return (data as Record<string, unknown>).detail
  }
  return data
}

api.interceptors.response.use(
  (res) => res,
  async (err) => {
    const url = String(err.config?.url || '')
    const isAuthError = AUTH_401_PATHS.some((path) => url.startsWith(path))
    if (err.response?.status === 401 && !isAuthError) {
      // 不能用 auth.logout()，否则会带着无效 token 再调 /auth/logout 造成 401 递归
      const auth = useAuthStore()
      auth.clearSession()
      router.push('/login')
    }
    const detail = await extractErrorDetail(err.response?.data)
    const msg = detailMessage(detail) || err.message || '网络错误'
    const wrapped = new Error(msg) as Error & { response?: unknown; status?: number }
    wrapped.response = err.response
    wrapped.status = err.response?.status
    return Promise.reject(wrapped)
  },
)
