<template>
  <div>
    <n-space justify="space-between" style="margin-bottom: 16px">
      <n-h3 style="margin: 0">密钥管理</n-h3>
      <n-button type="primary" @click="showCreate = true">
        <template #icon><n-icon><AddOutline /></n-icon></template>
        新建密钥
      </n-button>
    </n-space>

    <div v-if="checkedRowKeys.length" style="display: flex; align-items: center; gap: 8px; margin-bottom: 12px; padding: 8px 12px; background: #f0f7ff; border-radius: 4px">
      <span>已选 {{ checkedRowKeys.length }} 项</span>
      <BatchDeleteButton
        noun="密钥"
        :count="checkedRowKeys.length"
        :action="handleBatchDelete"
      />
      <n-button size="small" quaternary @click="checkedRowKeys = []">取消选择</n-button>
    </div>

    <n-data-table
      v-model:checked-row-keys="checkedRowKeys"
      :columns="columns"
      :data="credentials"
      :loading="loading"
      :row-key="(r: any) => r.id"
    />

    <n-modal v-model:show="showCreate" preset="card" title="新建密钥" style="width: 520px">
      <n-form ref="createFormRef" :model="createForm" :rules="createRules" label-placement="top">
        <n-form-item path="name" label="名称">
          <n-input v-model:value="createForm.name" placeholder="如: K8s 集群 Token" />
        </n-form-item>
        <n-grid :cols="2" :x-gap="16">
          <n-grid-item>
            <n-form-item path="type" label="类型">
              <n-select v-model:value="createForm.type" :options="typeOptions" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item path="key" label="环境变量名">
              <n-input v-model:value="createForm.key" placeholder="如: K8S_TOKEN" />
            </n-form-item>
          </n-grid-item>
        </n-grid>
        <n-form-item v-if="createForm.type !== 'aws'" path="value" label="密钥值">
          <n-input type="textarea" v-model:value="createForm.value" placeholder="密钥内容" :rows="4" />
        </n-form-item>
        <template v-if="createForm.type === 'aws'">
          <n-form-item path="aws_access_key_id" label="Access Key ID">
            <n-input v-model:value="awsForm.access_key_id" placeholder="如: AKIA..." />
          </n-form-item>
          <n-form-item path="aws_secret_access_key" label="Secret Access Key">
            <n-input v-model:value="awsForm.secret_access_key" type="password" show-password-on="click" placeholder="Secret Access Key" />
          </n-form-item>
          <n-grid :cols="2" :x-gap="16">
            <n-grid-item>
              <n-form-item path="aws_region" label="默认 Region（可选）">
                <n-input v-model:value="awsForm.region" placeholder="ap-southeast-1" />
              </n-form-item>
            </n-grid-item>
            <n-grid-item>
              <n-form-item path="aws_session_token" label="Session Token（可选）">
                <n-input v-model:value="awsForm.session_token" type="password" show-password-on="click" placeholder="临时凭证选填" />
              </n-form-item>
            </n-grid-item>
          </n-grid>
        </template>
        <n-form-item path="expires_at" label="截止有效期">
          <n-space style="width: 100%">
            <n-date-picker v-model:formatted-value="createForm.expires_at" type="datetime"
              value-format="yyyy-MM-dd'T'HH:mm:ss" style="flex: 1" placeholder="选填，过期后可用于告警" />
            <n-button v-if="createForm.type === 'kubeconfig'" size="small" :loading="parsingKc" @click="handleParseKubeconfig">
              自动解析
            </n-button>
          </n-space>
        </n-form-item>
        <n-form-item path="alert_enabled" label="到期告警通知">
          <n-space align="center">
            <n-switch v-model:value="createForm.alert_enabled" />
            <n-text depth="3" style="font-size:12px">
              {{ createForm.alert_enabled ? '到期前 7 天发送通知' : '不通知' }}
            </n-text>
          </n-space>
        </n-form-item>
        <n-form-item v-if="createForm.alert_enabled" path="notification_group_id" label="通知组">
          <n-select v-model:value="createForm.notification_group_id" :options="groupOptions" placeholder="选择通知组（选填）" clearable style="width: 100%" />
        </n-form-item>
        <n-form-item path="description" label="描述">
          <n-input v-model:value="createForm.description" placeholder="用途说明" />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="showCreate = false">取消</n-button>
          <n-button type="primary" :loading="saving" @click="handleCreate">保存</n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal v-model:show="showReveal" title="查看密钥">
      <n-descriptions v-if="revealed" :columns="1" label-placement="left">
        <n-descriptions-item label="名称">{{ revealed.name }}</n-descriptions-item>
        <n-descriptions-item label="类型">{{ getTypeLabel(revealed.type) }}</n-descriptions-item>
        <n-descriptions-item label="环境变量">${{ revealed.key }}</n-descriptions-item>
        <n-descriptions-item label="值">
          <n-text code>{{ revealed.value }}</n-text>
        </n-descriptions-item>
        <n-descriptions-item v-if="revealed.expires_at" label="有效期">
          {{ formatExpiry(revealed.expires_at) }}
        </n-descriptions-item>
      </n-descriptions>
    </n-modal>

    <n-modal v-model:show="showDelete" preset="card" title="确认删除" style="width: 400px">
      <p>确定要删除密钥 "{{ deleting?.name }}" 吗？</p>
      <template #footer>
        <n-space justify="end">
          <n-button @click="showDelete = false">取消</n-button>
          <n-button type="error" :loading="deleting_loading" @click="confirmDelete">删除</n-button>
        </n-space>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { ref, h, computed, onMounted } from 'vue'
import axios from 'axios'
import {
  NH3, NSpace, NButton, NIcon, NDataTable, NModal, NForm, NFormItem,
  NInput, NSelect, NDatePicker, NGrid, NGridItem, NSwitch,
  NDescriptions, NDescriptionsItem, NText, NTag, useMessage,
} from 'naive-ui'
import { AddOutline, AlertCircleOutline } from '@vicons/ionicons5'
import {
  fetchCredentials, createCredential, revealCredential, deleteCredential, toggleCredentialAlert,
  batchDeleteCredentials, type Credential, type CredentialReveal, CREDENTIAL_TYPES, getTypeLabel,
} from '@/api/credentials'
import BatchDeleteButton from '@/components/BatchDeleteButton.vue'
import { fetchGroups } from '@/api/notification-groups'
import type { NotificationGroup } from '@/api/notification-groups'
import { buildAwsCredentialValue, checkAwsRegion, checkEnvKey, checkName, checkSecretValue, checkText, checkTokenValue, trimmed } from '@/utils/validation'

const message = useMessage()

const credentials = ref<Credential[]>([])
const checkedRowKeys = ref<number[]>([])
const loading = ref(false)
const showCreate = ref(false)
const showReveal = ref(false)
const showDelete = ref(false)
const saving = ref(false)
const parsingKc = ref(false)
const deleting_loading = ref(false)
const deleting = ref<Credential | null>(null)
const revealed = ref<CredentialReveal | null>(null)
const groups = ref<NotificationGroup[]>([])

const typeOptions = CREDENTIAL_TYPES.map(t => ({ label: t.label, value: t.value }))
const groupOptions = computed(() =>
  groups.value.map((g) => ({ label: g.name, value: g.id }))
)

const createForm = ref({
  name: '', key: '', value: '', description: '',
  type: 'generic', expires_at: null as string | null,
  alert_enabled: true,
  notification_group_id: null as number | null,
})
const awsForm = ref({
  access_key_id: '',
  secret_access_key: '',
  region: 'ap-southeast-1',
  session_token: '',
})
const createFormRef = ref()
const createRules = {
  name: [
    { required: true, message: '请输入名称', trigger: ['input', 'blur'] },
    {
      validator: (_rule: unknown, value: string) => {
        const msg = checkName(value, '名称', 128)
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
  key: [
    { required: true, message: '请输入环境变量名', trigger: ['input', 'blur'] },
    {
      validator: (_rule: unknown, value: string) => {
        const msg = checkEnvKey(value)
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
  value: [
    {
      validator: (_rule: unknown, value: string) => {
        if (createForm.value.type === 'aws') return true
        const msg = checkSecretValue(value)
        return msg ? new Error(msg) : true
      },
      trigger: ['blur'],
    },
  ],
  aws_access_key_id: [
    {
      validator: () => {
        const msg = checkTokenValue(awsForm.value.access_key_id, 'Access Key ID', 256)
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
  aws_secret_access_key: [
    {
      validator: () => {
        const msg = checkTokenValue(awsForm.value.secret_access_key, 'Secret Access Key', 512)
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
  aws_region: [
    {
      validator: () => {
        const region = trimmed(awsForm.value.region)
        if (!region) return true
        const msg = checkAwsRegion(region, '默认 Region')
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
  aws_session_token: [
    {
      validator: () => {
        const token = trimmed(awsForm.value.session_token)
        if (!token) return true
        const msg = checkTokenValue(token, 'Session Token', 4096)
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
  description: [
    {
      validator: (_rule: unknown, value: string) => {
        const msg = checkText(value, '描述', 512)
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
}

function daysLeft(expiresAt: string | null): number | null {
  if (!expiresAt) return null
  const now = Date.now()
  const exp = new Date(expiresAt).getTime()
  return Math.ceil((exp - now) / (1000 * 60 * 60 * 24))
}

function formatExpiry(isoStr: string | null): string {
  if (!isoStr) return '—'
  return isoStr.replace('T', ' ').slice(0, 16)
}

type TagColor = 'warning' | 'error' | 'info' | 'default'
function typeColor(type: string): TagColor {
  const colors: Record<string, TagColor> = {
    kubeconfig: 'warning',
    tls_cert: 'error',
    api_token: 'info',
    aws: 'info',
    generic: 'default',
  }
  return colors[type] || 'default'
}

const columns = computed(() => [
  { type: 'selection' as const },
  { title: '名称', key: 'name', ellipsis: true, width: 140 },
  {
    title: '类型', key: 'type', width: 90,
    render: (r: any) => h(NTag, { type: typeColor(r.type), size: 'small' }, () => getTypeLabel(r.type)),
  },
  { title: '环境变量', key: 'key', width: 110, render: (r: any) => h(NText, { code: true }, () => `$${r.key}`) },
  {
    title: '有效期', key: 'expires_at', width: 160,
    render: (r: any) => {
      if (!r.expires_at) return h(NText, { depth: 3 }, () => '—')
      const d = daysLeft(r.expires_at)
      const children: any[] = [h('span', null, formatExpiry(r.expires_at))]
      if (d !== null && d <= 7 && d > 0) {
        children.push(h(NIcon, { size: 14, color: '#f0a020', style: 'margin-left:6px;vertical-align:middle' }, () => h(AlertCircleOutline)))
        children.push(h(NText, { type: 'warning', style: 'margin-left:2px' }, () => `${d}d`))
      }
      if (d !== null && d <= 0) {
        children.push(h(NText, { type: 'error', style: 'margin-left:6px' }, () => '已过期'))
      }
      return h('div', { style: 'display:flex;align-items:center' }, children)
    },
  },
  { title: '描述', key: 'description', ellipsis: true, width: 120 },
  {
    title: '告警', key: 'alert_enabled', width: 70,
    render: (r: any) => {
      if (!r.expires_at) return h(NText, { depth: 3 }, () => '—')
      return h(NSwitch, {
        size: 'small',
        value: r.alert_enabled,
        'onUpdate:value': (val: boolean) => handleToggleAlert(r, val),
      })
    },
  },
  { title: '更新时间', key: 'updated_at', width: 160 },
  {
    title: '操作', key: 'actions', width: 160,
    render: (r: any) => h(NSpace, null, () => [
      h(NButton, { size: 'small', onClick: () => handleReveal(r.id) }, () => '查看'),
      h(NButton, { size: 'small', type: 'error', onClick: () => { deleting.value = r; showDelete.value = true } }, () => '删除'),
    ]),
  },
])

async function handleToggleAlert(cred: Credential, enabled: boolean) {
  try {
    await toggleCredentialAlert(cred.id, enabled)
    cred.alert_enabled = enabled
    message.success(enabled ? '已开启告警通知' : '已关闭告警通知')
  } catch (e: any) {
    message.error(e.message || '操作失败')
    load()
  }
}

async function handleParseKubeconfig() {
  if (!createForm.value.value.trim()) {
    message.warning('请先填入 kubeconfig 内容')
    return
  }
  parsingKc.value = true
  try {
    const resp = await axios.post('/api/v1/credentials/parse-kubeconfig', {
      value: createForm.value.value,
    })
    createForm.value.expires_at = resp.data.expires_at
    message.success(`已解析有效期: ${formatExpiry(resp.data.expires_at)} (剩余 ${resp.data.days_left} 天)`)
  } catch (e: any) {
    message.error(e.response?.data?.detail || '解析失败')
  } finally {
    parsingKc.value = false
  }
}

async function load() {
  loading.value = true
  try {
    const res = await fetchCredentials()
    credentials.value = res.data
  } finally {
    loading.value = false
  }
}

async function loadGroups() {
  try {
    const resp = await fetchGroups()
    groups.value = resp.data
  } catch { /* ignore */ }
}

async function handleCreate() {
  const valid = await createFormRef.value?.validate().catch(() => false)
  if (!valid) return
  saving.value = true
  try {
    const payload: any = {
      ...createForm.value,
      name: trimmed(createForm.value.name),
      key: trimmed(createForm.value.key),
      description: trimmed(createForm.value.description),
    }
    if (createForm.value.type === 'aws') {
      payload.value = buildAwsCredentialValue(awsForm.value)
    }
    if (!payload.expires_at) payload.expires_at = null
    await createCredential(payload)
    message.success('创建成功')
    showCreate.value = false
    createForm.value = { name: '', key: '', value: '', description: '', type: 'generic', expires_at: null, alert_enabled: true, notification_group_id: null }
    awsForm.value = { access_key_id: '', secret_access_key: '', region: 'ap-southeast-1', session_token: '' }
    load()
  } catch (e: any) {
    message.error(e.message)
  } finally {
    saving.value = false
  }
}

async function handleReveal(id: number) {
  try {
    const res = await revealCredential(id)
    revealed.value = res.data
    showReveal.value = true
  } catch (e: any) {
    message.error(e.message)
  }
}

async function confirmDelete() {
  if (!deleting.value) return
  deleting_loading.value = true
  try {
    const deletedId = deleting.value.id
    await deleteCredential(deletedId)
    message.success('删除成功')
    checkedRowKeys.value = checkedRowKeys.value.filter(id => id !== deletedId)
    showDelete.value = false
    load()
  } catch (e: any) {
    message.error(e.message)
  } finally {
    deleting_loading.value = false
  }
}

async function handleBatchDelete() {
  try {
    const resp = await batchDeleteCredentials([...checkedRowKeys.value])
    message.success(`已删除 ${resp.data.deleted} 个密钥`)
    if (resp.data.missing.length) {
      message.warning(`${resp.data.missing.length} 项已不存在，已跳过`)
    }
    checkedRowKeys.value = []
    load()
  } catch (e: any) {
    message.error(e.message || '删除失败')
  }
}

onMounted(() => {
  load()
  loadGroups()
})
</script>
