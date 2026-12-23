import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  clearSession: vi.fn(),
  logout: vi.fn(),
  push: vi.fn(),
}))

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ clearSession: mocks.clearSession, logout: mocks.logout }),
}))
vi.mock('@/router', () => ({
  default: { push: mocks.push },
}))

import { api } from '@/api/client'

const originalAdapter = (api.defaults as any).adapter

function rejectWith(status: number, detail: string) {
  ;(api.defaults as any).adapter = async (config: any) => {
    const err: any = new Error(`Request failed with status code ${status}`)
    err.config = config
    err.isAxiosError = true
    err.response = { status, data: { detail }, statusText: '', headers: {}, config }
    throw err
  }
}

function rejectWithBlob(status: number, payload: unknown) {
  ;(api.defaults as any).adapter = async (config: any) => {
    const err: any = new Error(`Request failed with status code ${status}`)
    err.config = config
    err.isAxiosError = true
    err.response = {
      status,
      data: new Blob([JSON.stringify(payload)], { type: 'application/json' }),
      statusText: '',
      headers: {},
      config,
    }
    throw err
  }
}

beforeEach(() => vi.clearAllMocks())
afterEach(() => {
  ;(api.defaults as any).adapter = originalAdapter
})

describe('api response interceptor', () => {
  it('does not clear session on mfa verify 401', async () => {
    rejectWith(401, 'TOTP验证码错误')
    await expect(api.post('/auth/mfa/verify', { totp_code: '000000' })).rejects.toThrow('TOTP验证码错误')
    expect(mocks.clearSession).not.toHaveBeenCalled()
    expect(mocks.logout).not.toHaveBeenCalled()
    expect(mocks.push).not.toHaveBeenCalled()
  })

  it('does not clear session on login or logout 401', async () => {
    rejectWith(401, '用户名或密码错误')
    await expect(api.post('/auth/login', { username: 'admin', password: 'x' })).rejects.toThrow('用户名或密码错误')
    rejectWith(401, 'Invalid token')
    await expect(api.post('/auth/logout')).rejects.toThrow('Invalid token')
    expect(mocks.clearSession).not.toHaveBeenCalled()
    expect(mocks.push).not.toHaveBeenCalled()
  })

  it('clears session and redirects without calling logout API on other 401', async () => {
    rejectWith(401, 'Invalid token')
    await expect(api.get('/domains')).rejects.toThrow('Invalid token')
    expect(mocks.clearSession).toHaveBeenCalledTimes(1)
    expect(mocks.logout).not.toHaveBeenCalled()
    expect(mocks.push).toHaveBeenCalledWith('/login')
  })

  it('ignores non-401 errors', async () => {
    rejectWith(500, 'boom')
    await expect(api.get('/domains')).rejects.toThrow('boom')
    expect(mocks.clearSession).not.toHaveBeenCalled()
    expect(mocks.push).not.toHaveBeenCalled()
  })

  it('extracts error detail from Blob responses (CSV export errors)', async () => {
    rejectWithBlob(422, { detail: '日志数据量超过导出限制，请缩小时间范围' })
    await expect(
      api.post('/alb-logs/export', { source_id: 1 }, { responseType: 'blob' }),
    ).rejects.toThrow('日志数据量超过导出限制')
    expect(mocks.clearSession).not.toHaveBeenCalled()
  })
})
