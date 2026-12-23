import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { defineComponent, h } from 'vue'

const mocks = vi.hoisted(() => ({
  message: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() },
  dialog: { warning: vi.fn() },
  fetchCredentials: vi.fn(),
  createCredential: vi.fn(),
  revealCredential: vi.fn(),
  deleteCredential: vi.fn(),
  toggleCredentialAlert: vi.fn(),
  batchDeleteCredentials: vi.fn(),
  fetchGroups: vi.fn(),
}))

vi.mock('naive-ui', async () => {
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
          for (const [path, rawRules] of Object.entries(props.rules as Record<string, any>)) {
            const fieldRules = Array.isArray(rawRules) ? rawRules : [rawRules]
            const value = (props.model as Record<string, any>)[path]
            for (const rule of fieldRules) {
              if (rule.required && (value === undefined || value === null || String(value).trim() === '')) {
                throw [new Error(rule.message || 'required')]
              }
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

  const NSelect = defineComponent({
    name: 'NSelect',
    props: {
      value: { type: [String, Number], default: null },
      options: { type: Array, default: () => [] },
    },
    emits: ['update:value'],
    setup(props, { emit, attrs }) {
      return () => h(
        'select',
        {
          ...attrs,
          value: props.value ?? '',
          onChange: (event: Event) => emit('update:value', (event.target as HTMLSelectElement).value),
        },
        (props.options as any[]).map((option) => h('option', { value: option.value }, option.label))
      )
    },
  })

  return {
    NButton: slotComponent('button'),
    NIcon: slotComponent('span'),
    NDataTable: slotComponent('div'),
    NModal: defineComponent({
      name: 'NModal',
      setup(_, { slots, attrs }) {
        return () => h('div', attrs, [slots.default?.(), slots.footer?.()])
      },
    }),
    NForm,
    NFormItem: slotComponent('div'),
    NInput,
    NSelect,
    NDatePicker: slotComponent('div'),
    NGrid: slotComponent('div'),
    NGridItem: slotComponent('div'),
    NSwitch: slotComponent('span'),
    NDescriptions: slotComponent('div'),
    NDescriptionsItem: slotComponent('div'),
    NText: slotComponent('span'),
    NTag: slotComponent('span'),
    NH3: slotComponent('h3'),
    NSpace: slotComponent('div'),
    useMessage: () => mocks.message,
    useDialog: () => mocks.dialog,
  }
})

vi.mock('@/api/credentials', () => ({
  fetchCredentials: mocks.fetchCredentials,
  createCredential: mocks.createCredential,
  revealCredential: mocks.revealCredential,
  deleteCredential: mocks.deleteCredential,
  toggleCredentialAlert: mocks.toggleCredentialAlert,
  batchDeleteCredentials: mocks.batchDeleteCredentials,
  CREDENTIAL_TYPES: [
    { label: '通用密钥', value: 'generic' },
    { label: 'AWS 凭证', value: 'aws' },
    { label: 'Kubeconfig', value: 'kubeconfig' },
  ],
  getTypeLabel: (type: string) => type,
}))

vi.mock('@/api/notification-groups', () => ({
  fetchGroups: mocks.fetchGroups,
}))

import CredentialListView from '@/views/CredentialListView.vue'

beforeEach(() => {
  vi.clearAllMocks()
  mocks.fetchCredentials.mockResolvedValue({ data: [] })
  mocks.fetchGroups.mockResolvedValue({ data: [] })
  mocks.createCredential.mockResolvedValue({ data: { id: 1 } })
})

describe('CredentialListView AWS credential', () => {
  it('assembles AWS JSON value and trims fields on submit', async () => {
    const wrapper = mount(CredentialListView)
    await flushPromises()

    const nameInput = wrapper.find('input[placeholder="如: K8s 集群 Token"]')
    const keyInput = wrapper.find('input[placeholder="如: K8S_TOKEN"]')
    expect(nameInput.exists()).toBe(true)
    expect(keyInput.exists()).toBe(true)
    await nameInput.setValue(' AWS 生产 ')
    await keyInput.setValue(' AWS_PROD ')

    const typeSelect = wrapper.findAll('select')[0]
    await typeSelect.setValue('aws')
    await flushPromises()

    const accessKeyInput = wrapper.find('input[placeholder="如: AKIA..."]')
    const secretInput = wrapper.find('input[placeholder="Secret Access Key"]')
    const regionInput = wrapper.find('input[placeholder="ap-southeast-1"]')
    const sessionInput = wrapper.find('input[placeholder="临时凭证选填"]')
    expect(accessKeyInput.exists()).toBe(true)
    expect(secretInput.exists()).toBe(true)
    expect(regionInput.exists()).toBe(true)
    expect(sessionInput.exists()).toBe(true)

    await accessKeyInput.setValue(' AKIAEXAMPLE123 ')
    await secretInput.setValue(' secret-key ')
    await sessionInput.setValue(' token-value ')

    const saveButton = wrapper.findAll('button').find((button) => button.text().trim() === '保存')
    expect(saveButton).toBeDefined()
    await saveButton!.trigger('click')
    await flushPromises()

    expect(mocks.createCredential).toHaveBeenCalledTimes(1)
    const payload = mocks.createCredential.mock.calls[0][0]
    expect(payload.name).toBe('AWS 生产')
    expect(payload.key).toBe('AWS_PROD')
    expect(payload.type).toBe('aws')
    expect(JSON.parse(payload.value)).toEqual({
      access_key_id: 'AKIAEXAMPLE123',
      secret_access_key: 'secret-key',
      region: 'ap-southeast-1',
      session_token: 'token-value',
    })
  })
})
