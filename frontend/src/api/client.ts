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

api.interceptors.response.use(
  (res) => res,
  (err) => {
    const url = String(err.config?.url || '')
    const isAuthError = AUTH_401_PATHS.some((path) => url.startsWith(path))
    if (err.response?.status === 401 && !isAuthError) {
      // 不能用 auth.logout()，否则会带着无效 token 再调 /auth/logout 造成 401 递归
      const auth = useAuthStore()
      auth.clearSession()
      router.push('/login')
    }
    const msg = err.response?.data?.detail || err.message || '网络错误'
    return Promise.reject(new Error(msg))
  },
)
