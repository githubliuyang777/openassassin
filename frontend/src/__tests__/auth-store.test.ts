import { describe, it, expect, beforeEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useAuthStore } from '@/stores/auth'

vi.mock('@/api/client', () => ({
  api: {
    post: vi.fn(),
    get: vi.fn(),
    put: vi.fn(),
  },
}))

import { api } from '@/api/client'

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  vi.clearAllMocks()
})

describe('Auth Store', () => {
  it('starts with no token', () => {
    const store = useAuthStore()
    expect(store.token).toBe('')
    expect(store.isLoggedIn).toBe(false)
    expect(store.user).toBeNull()
  })

  it('login sets token and fetches user', async () => {
    const store = useAuthStore()
    const mockToken = 'jwt-token-123'
    const mockUser = { id: 1, username: 'admin', role: 'admin', email: '' }
    ;(api.post as any).mockResolvedValue({ data: { access_token: mockToken } })
    ;(api.get as any).mockResolvedValue({ data: mockUser })

    await store.login('admin', 'admin')

    expect(api.post).toHaveBeenCalledWith('/auth/login', { username: 'admin', password: 'admin' })
    expect(api.get).toHaveBeenCalledWith('/auth/me')
    expect(store.token).toBe(mockToken)
    expect(store.isLoggedIn).toBe(true)
    expect(store.user).toEqual(mockUser)
    expect(localStorage.getItem('token')).toBe(mockToken)
  })

  it('logout clears state', async () => {
    const store = useAuthStore()
    store.token = 'some-token'
    store.user = { id: 1, username: 'admin', role: 'admin', email: '' }
    localStorage.setItem('token', 'some-token')

    await store.logout()

    expect(store.token).toBe('')
    expect(store.user).toBeNull()
    expect(store.isLoggedIn).toBe(false)
    expect(localStorage.getItem('token')).toBeNull()
  })

  it('isLoggedIn reflects token presence', () => {
    const store = useAuthStore()
    expect(store.isLoggedIn).toBe(false)
    store.token = 'abc'
    expect(store.isLoggedIn).toBe(true)
  })

  it('fetchMe does nothing without token', async () => {
    const store = useAuthStore()
    await store.fetchMe()
    expect(api.get).not.toHaveBeenCalled()
    expect(store.user).toBeNull()
  })

  it('deduplicates concurrent fetchMe calls', async () => {
    const store = useAuthStore()
    store.token = 'jwt-token-123'
    let resolveRequest: (value: any) => void = () => {}
    ;(api.get as any).mockReturnValue(new Promise((resolve) => { resolveRequest = resolve }))

    const first = store.fetchMe()
    const second = store.fetchMe()
    expect(api.get).toHaveBeenCalledTimes(1)

    resolveRequest({ data: { id: 1, username: 'admin', role: 'admin', email: '' } })
    await Promise.all([first, second])

    expect(store.user).toEqual({ id: 1, username: 'admin', role: 'admin', email: '' })
    ;(api.get as any).mockResolvedValue({ data: { id: 1, username: 'admin', role: 'admin', email: '' } })
    await store.fetchMe()
    expect(api.get).toHaveBeenCalledTimes(2)
  })

  it('logout clears state even when logout API fails', async () => {
    const store = useAuthStore()
    store.token = 'some-token'
    store.user = { id: 1, username: 'admin', role: 'admin', email: '' }
    localStorage.setItem('token', 'some-token')
    ;(api.post as any).mockRejectedValue(new Error('401'))

    await store.logout()

    expect(store.token).toBe('')
    expect(store.user).toBeNull()
    expect(localStorage.getItem('token')).toBeNull()
  })

  it('login requiring MFA clears stale access token', async () => {
    const store = useAuthStore()
    store.token = 'stale-token'
    localStorage.setItem('token', 'stale-token')
    ;(api.post as any).mockResolvedValue({ data: { mfa_token: 'mfa-token' } })

    const result = await store.login('admin', 'admin')

    expect(result.mfa_required).toBe(true)
    expect(store.token).toBe('')
    expect(localStorage.getItem('token')).toBeNull()
  })

  it('changePassword calls API and logs out', async () => {
    const store = useAuthStore()
    store.token = 'some-token'
    store.user = { id: 1, username: 'admin', role: 'admin', email: '' }
    localStorage.setItem('token', 'some-token')
    ;(api.put as any).mockResolvedValue({ data: { message: 'ok' } })

    await store.changePassword('old', 'newpass123')

    expect(api.put).toHaveBeenCalledWith('/auth/password', {
      old_password: 'old', new_password: 'newpass123',
    })
    expect(store.token).toBe('')
    expect(store.user).toBeNull()
    expect(store.isLoggedIn).toBe(false)
  })
})
