<template>
  <div style="max-width: 640px">
    <n-h2>消息通知</n-h2>

    <!-- SMTP Status -->
    <n-card title="SMTP 配置状态" style="margin-bottom: 24px">
      <n-descriptions v-if="smtp" bordered :column="1" label-placement="left">
        <n-descriptions-item label="告警故障转移">
          <n-tag :type="smtp.alert_failover_enabled ? 'success' : 'default'">
            {{ smtp.alert_failover_enabled ? '已启用（主 → 备）' : '未启用（仅主）' }}
          </n-tag>
        </n-descriptions-item>
        <n-descriptions-item label="当前熔断">
          {{ smtp.active_circuit ? providerLabel(smtp.active_circuit) : '无' }}
        </n-descriptions-item>
        <n-descriptions-item label="主 SMTP">
          <n-space vertical size="small">
            <n-space size="small">
              <n-tag :type="smtp.primary.configured ? 'success' : 'error'" size="small">
                {{ smtp.primary.configured ? '已配置' : '未配置' }}
              </n-tag>
              <n-tag v-if="smtp.primary.configured" :type="healthType(smtp.primary.health)" size="small">
                {{ healthLabel(smtp.primary.health) }}
              </n-tag>
            </n-space>
            <div>服务器：{{ smtp.primary.host || '-' }}</div>
            <div>端口：{{ smtp.primary.port ?? '-' }}</div>
            <div>发件人：{{ smtp.primary.from || '-' }}</div>
            <div>TLS：{{ smtp.primary.use_tls ? '启用' : '未启用' }}</div>
            <div v-if="smtp.primary.last_success_at">最近成功：{{ smtp.primary.last_success_at }}</div>
            <div v-if="smtp.primary.last_error">最近错误：{{ smtp.primary.last_error }}</div>
          </n-space>
        </n-descriptions-item>
        <n-descriptions-item label="备用 SMTP">
          <n-space vertical size="small">
            <n-space size="small">
              <n-tag :type="smtp.fallback.configured ? 'success' : 'default'" size="small">
                {{ smtp.fallback.configured ? '已配置' : '未配置' }}
              </n-tag>
              <n-tag v-if="smtp.fallback.configured" :type="healthType(smtp.fallback.health)" size="small">
                {{ healthLabel(smtp.fallback.health) }}
              </n-tag>
            </n-space>
            <div>服务器：{{ smtp.fallback.host || '-' }}</div>
            <div>端口：{{ smtp.fallback.port ?? '-' }}</div>
            <div>发件人：{{ smtp.fallback.from || '-' }}</div>
            <div>TLS：{{ smtp.fallback.use_tls ? '启用' : '未启用' }}</div>
            <div v-if="smtp.fallback.last_success_at">最近成功：{{ smtp.fallback.last_success_at }}</div>
            <div v-if="smtp.fallback.last_error">最近错误：{{ smtp.fallback.last_error }}</div>
          </n-space>
        </n-descriptions-item>
      </n-descriptions>
      <div v-if="smtp" style="margin-top: 8px; color: #888; font-size: 12px">
        密码重置/MFA 验证码仍只使用主 SMTP；备用 SMTP 仅用于告警邮件。
      </div>
      <n-spin v-else size="small" />
    </n-card>

    <!-- Test Email -->
    <n-card title="发送测试邮件" style="margin-bottom: 24px">
      <n-form ref="formRef" :model="form" :rules="rules" label-placement="top">
        <n-form-item path="email" label="收件人邮箱地址">
          <n-input v-model:value="form.email" placeholder="请输入收件人邮箱，例如 user@example.com" />
        </n-form-item>
        <n-form-item path="provider" label="发送通道">
          <n-select v-model:value="form.provider" :options="providerOptions" style="width: 220px" />
        </n-form-item>
      </n-form>
      <n-button type="primary" :loading="sending" @click="handleSend">
        发送测试邮件
      </n-button>
      <n-alert v-if="result" :type="result.type" :title="result.title" style="margin-top: 16px" closable @close="result = null">
        {{ result.message }}
      </n-alert>
    </n-card>

    <!-- DingTalk Config Status -->
    <n-card title="钉钉配置状态" style="margin-bottom: 24px">
      <n-descriptions v-if="dingtalkStatus" bordered :column="1" label-placement="left">
        <n-descriptions-item label="状态">
          <n-tag :type="dingtalkStatus.configured ? 'success' : 'error'">
            {{ dingtalkStatus.configured ? '已配置' : '未配置' }}
          </n-tag>
        </n-descriptions-item>
        <n-descriptions-item label="启用">
          <n-tag :type="dingtalkStatus.enabled ? 'success' : 'default'">
            {{ dingtalkStatus.enabled ? '已启用' : '未启用' }}
          </n-tag>
        </n-descriptions-item>
        <n-descriptions-item label="Webhook 地址">
          {{ dingtalkStatus.webhook_masked || '-' }}
        </n-descriptions-item>
      </n-descriptions>
      <n-spin v-else size="small" />
    </n-card>

    <!-- DingTalk Config Form -->
    <n-card title="钉钉配置" style="margin-bottom: 24px">
      <n-form ref="dtFormRef" :model="dtForm" :rules="dtRules" label-placement="top">
        <n-form-item path="webhook_url" label="Webhook 地址">
          <n-input v-model:value="dtForm.webhook_url" placeholder="https://oapi.dingtalk.com/robot/send?access_token=..." />
        </n-form-item>
        <n-form-item path="secret" label="加签密钥（可选）">
          <n-input v-model:value="dtForm.secret" type="password" show-password-on="click" placeholder="SEC 开头的加签密钥，机器人开启加签时必填" />
        </n-form-item>
        <n-form-item path="is_enabled" label="启用钉钉通知">
          <n-switch v-model:value="dtForm.is_enabled" />
        </n-form-item>
      </n-form>
      <n-space>
        <n-button type="primary" :loading="savingDt" @click="handleSaveDtConfig">保存配置</n-button>
        <n-button :loading="testingDt" @click="handleTestDt">测试连接</n-button>
      </n-space>
      <n-alert v-if="dtResult" :type="dtResult.type" :title="dtResult.title" style="margin-top: 16px" closable @close="dtResult = null">
        {{ dtResult.message }}
      </n-alert>
    </n-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  NButton, NCard, NDescriptions, NDescriptionsItem, NTag, NSpace,
  NForm, NFormItem, NInput, NAlert, NH2, NSpin, NSwitch, NSelect,
} from 'naive-ui'
import {
  getSmtpStatus, sendTestEmail, getDingTalkStatus, getDingTalkConfig,
  updateDingTalkConfig, testDingTalk,
} from '@/api/notifications'
import type { CircuitHealth, SmtpStatus, SmtpTestProvider } from '@/api/notifications'
import { checkDingTalkSecret, checkDingTalkWebhook, checkEmail, trimmed } from '@/utils/validation'

const formRef = ref()
const sending = ref(false)
const smtp = ref<SmtpStatus | null>(null)
const result = ref<{ type: 'success' | 'error'; title: string; message: string } | null>(null)

const form = ref<{ email: string; provider: SmtpTestProvider }>({ email: '', provider: 'auto' })
const providerOptions = computed(() => [
  { label: '自动（主 → 备）', value: 'auto' },
  { label: '主 SMTP', value: 'primary' },
  { label: '备用 SMTP', value: 'fallback', disabled: !smtp.value?.fallback.configured },
])
const rules = {
  email: [
    { required: true, message: '请输入收件人邮箱', trigger: ['input', 'blur'] },
    {
      validator: (_rule: unknown, value: string) => {
        const msg = checkEmail(value, 254, '收件人邮箱')
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
}

onMounted(async () => {
  try {
    smtp.value = await getSmtpStatus()
  } catch {
    // ignore
  }
  await loadDingTalk()
})

function healthType(health: CircuitHealth) {
  if (health === 'closed') return 'success'
  if (health === 'half_open') return 'warning'
  return 'error'
}

function healthLabel(health: CircuitHealth) {
  if (health === 'closed') return '正常'
  if (health === 'half_open') return '探测中'
  return '熔断'
}

function providerLabel(provider: 'primary' | 'fallback') {
  return provider === 'primary' ? '主 SMTP' : '备用 SMTP'
}

async function handleSend() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return
  sending.value = true
  result.value = null
  try {
    const data = await sendTestEmail(trimmed(form.value.email), form.value.provider)
    result.value = { type: 'success', title: '发送成功', message: data.message }
  } catch (e: any) {
    result.value = { type: 'error', title: '发送失败', message: e.message || '未知错误' }
  } finally {
    sending.value = false
  }
}

// ── DingTalk ──────────────────────────────────────────────────────────────────

const dtFormRef = ref()
const savingDt = ref(false)
const testingDt = ref(false)
const dingtalkStatus = ref<any>(null)
const dtResult = ref<{ type: 'success' | 'error'; title: string; message: string } | null>(null)

const dtForm = ref({
  webhook_url: '',
  secret: '',
  is_enabled: false,
})

const dtRules = {
  webhook_url: [
    { required: true, message: '请输入钉钉 Webhook 地址', trigger: ['input', 'blur'] },
    {
      validator: (_rule: unknown, value: string) => {
        const msg = checkDingTalkWebhook(value)
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
  secret: [
    {
      validator: (_rule: unknown, value: string) => {
        const msg = checkDingTalkSecret(value)
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
}

async function loadDingTalk() {
  try {
    const [status, config] = await Promise.all([
      getDingTalkStatus(),
      getDingTalkConfig(),
    ])
    dingtalkStatus.value = status
    dtForm.value.webhook_url = config.webhook_url || ''
    dtForm.value.is_enabled = config.is_enabled || false
  } catch {
    // ignore
  }
}

async function handleSaveDtConfig() {
  const valid = await dtFormRef.value?.validate().catch(() => false)
  if (!valid) return
  savingDt.value = true
  dtResult.value = null
  try {
    await updateDingTalkConfig({
      webhook_url: trimmed(dtForm.value.webhook_url),
      secret: trimmed(dtForm.value.secret) || undefined,
      is_enabled: dtForm.value.is_enabled,
    })
    dtResult.value = { type: 'success', title: '保存成功', message: '钉钉配置已更新' }
    await loadDingTalk()
  } catch (e: any) {
    dtResult.value = { type: 'error', title: '保存失败', message: e.message || '未知错误' }
  } finally {
    savingDt.value = false
  }
}

async function handleTestDt() {
  testingDt.value = true
  dtResult.value = null
  try {
    const data = await testDingTalk()
    dtResult.value = { type: 'success', title: '发送成功', message: data.message }
  } catch (e: any) {
    dtResult.value = { type: 'error', title: '发送失败', message: e.message || '未知错误' }
  } finally {
    testingDt.value = false
  }
}
</script>
