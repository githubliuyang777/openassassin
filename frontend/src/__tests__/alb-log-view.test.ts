import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { defineComponent, h } from 'vue'

const mocks = vi.hoisted(() => ({
  message: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() },
  dialog: { warning: vi.fn() },
  fetchAlbLogRegions: vi.fn(),
  fetchAlbLogSources: vi.fn(),
  createAlbLogSource: vi.fn(),
  updateAlbLogSource: vi.fn(),
  deleteAlbLogSource: vi.fn(),
  testAlbLogSource: vi.fn(),
  fetchAlbLogIps: vi.fn(),
  fetchAlbLogIpUris: vi.fn(),
  exportAlbLogCsv: vi.fn(),
  fetchCredentials: vi.fn(),
  auth: {
    token: 'token',
    user: { role: 'admin' } as { role: string } | null,
    fetchMe: vi.fn(),
  },
}))

vi.mock('naive-ui', async () => {
  const slotComponent = (tag: string) => defineComponent({
    name: tag,
    setup(_, { slots, attrs }) {
      return () => h(tag, attrs, slots.default ? slots.default() : undefined)
    },
  })

  const NInput = defineComponent({
    name: 'NInput',
    inheritAttrs: false,
    props: { value: { type: [String, Number], default: '' } },
    emits: ['update:value'],
    setup(props, { attrs, emit }) {
      return () => h('input', {
        ...attrs,
        value: props.value ?? '',
        onInput: (event: Event) => emit('update:value', (event.target as HTMLInputElement).value),
      })
    },
  })

  const NDataTable = defineComponent({
    name: 'NDataTable',
    props: {
      columns: { type: Array, default: () => [] },
      data: { type: Array, default: () => [] },
      rowProps: { type: Function, default: undefined },
    },
    setup(props) {
      return () => h('div', { class: 'data-table' }, (props.data as any[]).map((row, rowIndex) => {
        const rowAttrs = props.rowProps ? (props.rowProps as any)(row) : {}
        return h('div', { class: 'row', key: rowIndex, ...rowAttrs }, (props.columns as any[]).map((col) =>
          h('span', { class: 'cell' }, col.render ? col.render(row) : String(row[col.key] ?? ''))
        ))
      }))
    },
  })

  const NStatistic = defineComponent({
    name: 'NStatistic',
    props: { label: { type: String, default: '' }, value: { type: [String, Number], default: '' } },
    setup(props) {
      return () => h('div', { class: 'statistic' }, [props.label, String(props.value ?? '')])
    },
  })

  const NForm = defineComponent({
    name: 'NForm',
    props: { model: { type: Object, default: () => ({}) }, rules: { type: Object, default: () => ({}) } },
    setup(props, { slots, expose }) {
      expose({
        validate: async () => {
          for (const [path, rawRules] of Object.entries(props.rules as Record<string, any>)) {
            const fieldRules = Array.isArray(rawRules) ? rawRules : [rawRules]
            const value = (props.model as Record<string, any>)[path]
            for (const rule of fieldRules) {
              if (typeof rule.validator === 'function') {
                const result = await rule.validator(rule, value)
                if (result instanceof Error) throw [result]
              }
            }
          }
          return true
        },
      })
      return () => h('form', {}, slots.default?.())
    },
  })

  return {
    NAlert: slotComponent('div'),
    NButton: slotComponent('button'),
    NCard: slotComponent('div'),
    NDataTable,
    NDatePicker: slotComponent('div'),
    NDescriptions: slotComponent('div'),
    NDescriptionsItem: defineComponent({
      name: 'NDescriptionsItem',
      props: { label: { type: String, default: '' } },
      setup(props, { slots }) {
        return () => h('div', [props.label, slots.default?.()])
      },
    }),
    NDivider: slotComponent('span'),
    NDrawer: slotComponent('div'),
    NDrawerContent: slotComponent('div'),
    NEmpty: defineComponent({
      name: 'NEmpty',
      props: { description: { type: String, default: '' } },
      setup(props, { slots }) {
        return () => h('div', { class: 'empty' }, [props.description, slots.default?.(), slots.extra?.()])
      },
    }),
    NForm,
    NFormItem: slotComponent('div'),
    NGrid: slotComponent('div'),
    NGridItem: slotComponent('div'),
    NH3: slotComponent('h3'),
    NInput,
    NModal: slotComponent('div'),
    NSelect: slotComponent('div'),
    NSpace: slotComponent('div'),
    NText: slotComponent('span'),
    NStatistic,
    useMessage: () => mocks.message,
    useDialog: () => mocks.dialog,
  }
})

vi.mock('@/api/alb-logs', () => ({
  fetchAlbLogRegions: mocks.fetchAlbLogRegions,
  fetchAlbLogSources: mocks.fetchAlbLogSources,
  createAlbLogSource: mocks.createAlbLogSource,
  updateAlbLogSource: mocks.updateAlbLogSource,
  deleteAlbLogSource: mocks.deleteAlbLogSource,
  testAlbLogSource: mocks.testAlbLogSource,
  fetchAlbLogIps: mocks.fetchAlbLogIps,
  fetchAlbLogIpUris: mocks.fetchAlbLogIpUris,
  exportAlbLogCsv: mocks.exportAlbLogCsv,
}))

vi.mock('@/api/credentials', () => ({
  fetchCredentials: mocks.fetchCredentials,
}))

vi.mock('@/stores/auth', async () => {
  const { reactive } = await vi.importActual<typeof import('vue')>('vue')
  const auth = reactive(mocks.auth)
  mocks.auth.fetchMe.mockImplementation(async () => {
    auth.user = { role: 'admin' }
  })
  return { useAuthStore: () => auth }
})

import AlbLogView from '@/views/AlbLogView.vue'

const summary = {
  source_id: 1,
  start: '2026-01-01T00:00:00Z',
  end: '2026-01-01T02:00:00Z',
  scanned_objects: 1,
  scanned_lines: 5,
  matched_requests: 4,
  skipped_lines: 1,
  truncated: false,
  truncation_reasons: [],
}

beforeEach(() => {
  vi.clearAllMocks()
  mocks.auth.token = 'token'
  mocks.auth.user = { role: 'admin' }
  ;(URL as any).createObjectURL = vi.fn(() => 'blob:test')
  ;(URL as any).revokeObjectURL = vi.fn()
  ;(HTMLAnchorElement.prototype as any).click = vi.fn()
  mocks.fetchAlbLogSources.mockResolvedValue({
    data: [{
      id: 1, name: '生产 ALB', credential_id: 1, credential_name: 'AWS 生产',
      region: 'ap-southeast-1', bucket: 'my-logs', prefix: 'logs', created_at: null, updated_at: null,
    }],
  })
  mocks.fetchCredentials.mockResolvedValue({
    data: [{ id: 1, name: 'AWS 生产', key: 'AWS_PROD', type: 'aws' }],
  })
  mocks.fetchAlbLogRegions.mockResolvedValue({ data: { regions: ['ap-southeast-1', 'us-east-1'] } })
  mocks.fetchAlbLogIps.mockResolvedValue({
    data: {
      summary,
      total: 1,
      page: 1,
      page_size: 20,
      items: [{
        ip: '203.0.113.10', ip_location: '中国 广东省 深圳市', requests: 4, distinct_uris: 2,
        status_2xx: 3, status_3xx: 0, status_4xx: 1, status_5xx: 0, status_other: 0,
        bytes_sent: 1024, first_seen: '2026-01-01T00:10:00Z', last_seen: '2026-01-01T00:40:00Z',
      }],
    },
  })
  mocks.fetchAlbLogIpUris.mockResolvedValue({
    data: {
      summary,
      ip: '203.0.113.10',
      total: 1,
      page: 1,
      page_size: 20,
      items: [{
        method: 'GET', uri: '/login?x=1', requests: 4,
        status_2xx: 3, status_3xx: 0, status_4xx: 1, status_5xx: 0, status_other: 0,
        bytes_sent: 1024, first_seen: '2026-01-01T00:10:00Z', last_seen: '2026-01-01T00:40:00Z',
      }],
    },
  })
  mocks.exportAlbLogCsv.mockResolvedValue({
    data: new Blob(['csv']),
    headers: { 'content-disposition': 'attachment; filename="alb-logs-203.0.113.10-test.csv"' },
  })
})

function mountView() {
  return mount(AlbLogView, {
    global: { stubs: { RouterLink: true } },
  })
}

describe('AlbLogView', () => {
  it('loads sources, queries IP summary, opens URI drawer and exports CSV', async () => {
    const wrapper = mountView()
    await flushPromises()

    expect(mocks.fetchAlbLogIps).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('设置筛选条件后点击「查询」查看 ALB 访问日志')

    const queryButton = wrapper.findAll('button').find((button) => button.text().trim() === '查询')
    expect(queryButton).toBeDefined()
    await queryButton!.trigger('click')
    await flushPromises()

    expect(mocks.fetchAlbLogIps).toHaveBeenCalledTimes(1)
    const query = mocks.fetchAlbLogIps.mock.calls[0][0]
    expect(query.source_id).toBe(1)
    expect(query.page).toBe(1)
    expect(new Date(query.start).getTime()).toBeLessThan(new Date(query.end).getTime())
    expect(wrapper.text()).toContain('203.0.113.10')
    expect(wrapper.text()).toContain('中国 广东省 深圳市')
    expect(wrapper.text()).toContain('扫描对象')

    const ipRow = wrapper.findAll('.row').find((row) => row.text().includes('203.0.113.10'))
    expect(ipRow).toBeDefined()
    await ipRow!.trigger('click')
    await flushPromises()
    expect(mocks.fetchAlbLogIpUris).toHaveBeenCalledTimes(1)
    expect(mocks.fetchAlbLogIpUris.mock.calls[0][0]).toMatchObject({
      source_id: 1,
      ip: '203.0.113.10',
    })
    expect(wrapper.text()).toContain('/login?x=1')

    const exportIp = wrapper.findAll('button').find((button) => button.text().includes('导出该 IP 明细'))
    expect(exportIp).toBeDefined()
    await exportIp!.trigger('click')
    await flushPromises()
    expect(mocks.exportAlbLogCsv).toHaveBeenCalledWith(expect.objectContaining({
      source_id: 1,
      ip: '203.0.113.10',
    }))
    expect(mocks.message.success).toHaveBeenCalledWith('导出成功')

    const resetButton = wrapper.findAll('button').find((button) => button.text().trim() === '重置')
    expect(resetButton).toBeDefined()
    await resetButton!.trigger('click')
    await flushPromises()
    expect(mocks.fetchAlbLogIps).toHaveBeenCalledTimes(1)
    expect(wrapper.text()).toContain('设置筛选条件后点击「查询」查看 ALB 访问日志')
  })

  it('blocks invalid client-side IP filter without calling API', async () => {
    const wrapper = mountView()
    await flushPromises()
    expect(mocks.fetchAlbLogIps).not.toHaveBeenCalled()

    const ipInput = wrapper.find('input[placeholder="如 203.0.113.10 或 2001:db8::1"]')
    expect(ipInput.exists()).toBe(true)
    await ipInput.setValue('203.0.113.0/24')
    const queryButton = wrapper.findAll('button').find((button) => button.text().trim() === '查询')
    expect(queryButton).toBeDefined()
    await queryButton!.trigger('click')
    await flushPromises()

    expect(mocks.fetchAlbLogIps).not.toHaveBeenCalled()
    expect(mocks.message.warning).toHaveBeenCalledWith(
      expect.stringContaining('IP 地址格式不正确'),
    )
  })
  it('restores admin user and shows configure entry when no sources exist', async () => {
    mocks.auth.user = null
    mocks.fetchAlbLogSources.mockResolvedValue({ data: [] })
    const wrapper = mountView()
    await flushPromises()

    expect(mocks.auth.fetchMe).toHaveBeenCalledTimes(1)
    expect(mocks.fetchAlbLogIps).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('尚未配置 ALB 日志源')
    const configureButton = wrapper.findAll('button').find((button) => button.text().trim() === '配置日志源')
    expect(configureButton).toBeDefined()
    await configureButton!.trigger('click')
    await flushPromises()
    expect(mocks.fetchAlbLogSources.mock.calls.length).toBeGreaterThanOrEqual(2)
  })
})
