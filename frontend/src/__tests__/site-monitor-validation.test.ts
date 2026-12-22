import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { defineComponent, h } from 'vue'

const mocks = vi.hoisted(() => ({
  message: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() },
  dialog: { warning: vi.fn() },
  fetchSiteMonitors: vi.fn(),
  fetchMonitorGroups: vi.fn(),
  fetchGroups: vi.fn(),
  createSiteMonitor: vi.fn(),
  updateSiteMonitor: vi.fn(),
  deleteSiteMonitor: vi.fn(),
  checkNow: vi.fn(),
  fetchHistory: vi.fn(),
  exportSla: vi.fn(),
  fetchHeatmap: vi.fn(),
  batchToggleAlert: vi.fn(),
  batchSetNotificationGroup: vi.fn(),
  batchDeleteSiteMonitors: vi.fn(),
}))

vi.mock('naive-ui', async () => {
  const actualVue = await vi.importActual<typeof import('vue')>('vue')
  const slotComponent = (tag: string) => defineComponent({
    name: tag,
    setup(_, { slots, attrs }) {
      return () => h(tag, attrs, slots.default ? slots.default() : undefined)
    },
  })

  const NForm = defineComponent({
    name: 'NForm',
    props: { model: { type: Object, default: () => ({}) }, rules: { type: Object, default: () => ({}) } },
    setup(props, { slots, expose }) {
      expose({
        validate: async () => {
          const errors: Error[] = []
          for (const [path, rawRules] of Object.entries(props.rules as Record<string, any>)) {
            const fieldRules = Array.isArray(rawRules) ? rawRules : [rawRules]
            const value = (props.model as Record<string, any>)[path]
            for (const rule of fieldRules) {
              if (rule.required && (value === undefined || value === null || String(value).trim() === '')) {
                errors.push(new Error(rule.message || 'required'))
                continue
              }
              if (typeof rule.validator === 'function') {
                const result = await rule.validator(rule, value)
                if (result instanceof Error) errors.push(result)
              }
            }
          }
          if (errors.length) throw errors
          return true
        },
      })
      return () => h('form', {}, slots.default?.())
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

  return {
    NButton: slotComponent('button'),
    NIcon: slotComponent('span'),
    NText: slotComponent('span'),
    NSpace: slotComponent('div'),
    NModal: defineComponent({
      name: 'NModal',
      setup(_, { slots, attrs }) {
        return () => h('div', attrs, [slots.default?.(), slots.footer?.()])
      },
    }),
    NForm,
    NFormItem: slotComponent('div'),
    NInput,
    NInputNumber: slotComponent('input'),
    NSelect: slotComponent('div'),
    NSwitch: slotComponent('span'),
    NH3: slotComponent('h3'),
    NGrid: slotComponent('div'),
    NGridItem: slotComponent('div'),
    NDrawer: slotComponent('div'),
    NDrawerContent: slotComponent('div'),
    NTable: slotComponent('table'),
    NPagination: slotComponent('div'),
    NDropdown: slotComponent('div'),
    NRadioGroup: slotComponent('div'),
    NRadioButton: slotComponent('button'),
    NDivider: slotComponent('span'),
    NTag: slotComponent('span'),
    NDataTable: defineComponent({ name: 'NDataTable', setup: () => () => h('div', 'data-table') }),
    useMessage: () => mocks.message,
    useDialog: () => mocks.dialog,
  }
})

vi.mock('@/api/site-monitors', () => ({
  fetchSiteMonitors: mocks.fetchSiteMonitors,
  fetchMonitorGroups: mocks.fetchMonitorGroups,
  createSiteMonitor: mocks.createSiteMonitor,
  updateSiteMonitor: mocks.updateSiteMonitor,
  deleteSiteMonitor: mocks.deleteSiteMonitor,
  checkNow: mocks.checkNow,
  fetchHistory: mocks.fetchHistory,
  exportSla: mocks.exportSla,
  fetchHeatmap: mocks.fetchHeatmap,
  batchToggleAlert: mocks.batchToggleAlert,
  batchSetNotificationGroup: mocks.batchSetNotificationGroup,
  batchDeleteSiteMonitors: mocks.batchDeleteSiteMonitors,
}))

vi.mock('@/api/notification-groups', () => ({
  fetchGroups: mocks.fetchGroups,
}))

import SiteMonitorView from '@/views/SiteMonitorView.vue'

beforeEach(() => {
  vi.clearAllMocks()
  mocks.fetchSiteMonitors.mockResolvedValue({ data: [] })
  mocks.fetchMonitorGroups.mockResolvedValue({ data: [] })
  mocks.fetchGroups.mockResolvedValue({ data: [] })
  mocks.createSiteMonitor.mockResolvedValue({ data: { id: 1 } })
})

describe('SiteMonitorView input validation', () => {
  it('blocks invalid target locally and trims valid fields before submit', async () => {
    const wrapper = mount(SiteMonitorView)
    await flushPromises()

    const nameInput = wrapper.find('input[placeholder="如: 官网首页"]')
    const targetInput = wrapper.find('input[placeholder="https://example.com"]')
    expect(nameInput.exists()).toBe(true)
    expect(targetInput.exists()).toBe(true)

    await nameInput.setValue(' 官网 ')
    await targetInput.setValue('https://example.com/a b')
    const confirmButtons = wrapper.findAll('button').filter((button) => button.text().trim() === '确认')
    const confirm = confirmButtons[confirmButtons.length - 1]
    expect(confirm).toBeDefined()
    await confirm!.trigger('click')
    await flushPromises()

    expect(mocks.createSiteMonitor).not.toHaveBeenCalled()

    await targetInput.setValue('  https://example.com/a  ')
    await confirm!.trigger('click')
    await flushPromises()

    expect(mocks.createSiteMonitor).toHaveBeenCalledTimes(1)
    expect(mocks.createSiteMonitor.mock.calls[0][0]).toMatchObject({
      name: '官网',
      target: 'https://example.com/a',
      monitor_type: 'http',
    })
  })
})
