<template>
  <div>
    <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px">
      <n-h3 style="margin: 0">域名证书</n-h3>
      <n-space>
        <n-button v-if="isAdmin" @click="openPanelModal">
          <template #icon><n-icon><ServerOutline /></n-icon></template>
          宝塔面板
        </n-button>
        <n-button @click="showAddModal = true">
          <template #icon><n-icon><AddOutline /></n-icon></template>
          添加域名
        </n-button>
        <n-button @click="showImportModal = true">
          <template #icon><n-icon><CloudUploadOutline /></n-icon></template>
          批量导入
        </n-button>
        <n-button :loading="refreshing" @click="handleRefreshAll">
          <template #icon><n-icon><RefreshOutline /></n-icon></template>
          刷新全部
        </n-button>
      </n-space>
    </div>

    <div v-if="checkedRowKeys.length" style="display: flex; align-items: center; gap: 8px; margin-bottom: 12px; padding: 8px 16px; background: #f0f9eb; border-radius: 8px; border: 1px solid #b9e6a0">
      <span style="font-size: 13px; color: #3c6e1f">已选 {{ checkedRowKeys.length }} 项</span>
      <n-button size="tiny" @click="checkedRowKeys = domains.map(d => d.id)">全选</n-button>
      <n-button size="tiny" @click="checkedRowKeys = []">取消选择</n-button>
      <n-button size="tiny" type="primary" @click="handleBatchToggleAlert(true)">启用告警</n-button>
      <n-button size="tiny" type="warning" @click="handleBatchToggleAlert(false)">停用告警</n-button>
      <n-divider vertical />
      <n-select v-model:value="selectedNotifGroup" :options="notifGroupOptions" placeholder="通知组" size="tiny" style="width: 160px" clearable />
      <n-button size="tiny" type="info" @click="handleBatchSetNotifGroup">设置通知组</n-button>
      <n-divider vertical />
      <BatchDeleteButton
        size="tiny"
        noun="域名"
        :count="checkedRowKeys.length"
        :action="handleBatchDelete"
      />
    </div>

    <n-data-table
      :columns="columns"
      :data="domains"
      :loading="loading"
      :pagination="false"
      size="small"
      :scroll-x="2040"
      :row-key="(row: any) => row.id"
      v-model:checked-row-keys="checkedRowKeys"
    />

    <!-- Add Domain Modal -->
    <n-modal v-model:show="showAddModal" preset="card" title="添加域名" style="width: 420px">
      <n-form ref="addFormRef" :model="addForm" :rules="addRules" label-placement="top">
        <n-form-item path="domain" label="域名">
          <n-input v-model:value="addForm.domain" placeholder="example.com" />
        </n-form-item>
        <n-form-item path="port" label="端口">
          <n-input-number v-model:value="addForm.port" :min="1" :max="65535" style="width: 100%" />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="showAddModal = false">取消</n-button>
          <n-button type="primary" :loading="adding" @click="handleAdd">确认添加</n-button>
        </n-space>
      </template>
    </n-modal>

    <!-- Batch Import Modal -->
    <n-modal v-model:show="showImportModal" preset="card" title="批量导入域名" style="width: 520px">
      <n-form label-placement="top">
        <n-form-item label="域名列表（每行一个，支持 domain:port 格式）">
          <n-input
            v-model:value="importText"
            type="textarea"
            :rows="8"
            placeholder="example.com&#10;api.example.com:8443&#10;www.example.com"
          />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="showImportModal = false">取消</n-button>
          <n-button type="primary" :loading="importing" @click="handleBatchImport">确认导入</n-button>
        </n-space>
      </template>
    </n-modal>

    <!-- Edit Domain Modal -->
    <n-modal v-model:show="showEditModal" preset="card" title="编辑域名" style="width: 580px">
      <n-form :model="editForm" label-placement="top">
        <n-form-item label="域名">
          <n-input :value="editForm.domain" disabled />
        </n-form-item>
        <n-form-item label="端口">
          <n-input-number v-model:value="editForm.port" :min="1" :max="65535" style="width: 100%" />
        </n-form-item>
        <n-form-item label="到期告警">
          <n-switch v-model:value="editForm.alert_enabled" />
        </n-form-item>
        <n-form-item label="通知组">
          <n-select v-model:value="editForm.notification_group_id" :options="notifGroupOptions" clearable placeholder="默认（管理员邮箱）" />
        </n-form-item>
        <n-divider style="margin: 8px 0" />
        <n-form-item label="证书维护平台">
          <n-space vertical style="width: 100%">
            <n-select v-model:value="editForm.cert_provider" :options="providerOptions" @update:value="onProviderChange" />
            <span style="font-size: 12px; color: #999">其它平台可通过后端 Provider 注册表扩展，无需修改域名表结构</span>
          </n-space>
        </n-form-item>
        <template v-if="editForm.cert_provider === 'baota'">
          <n-form-item label="宝塔面板">
            <n-select v-model:value="editForm.panel_id" :options="panelOptions" placeholder="选择宝塔面板" @update:value="onPanelChange" />
          </n-form-item>
          <n-form-item label="续签方式">
            <n-select v-model:value="editForm.renew_mode" :options="renewModeOptions" @update:value="onRenewModeChange" />
          </n-form-item>
          <template v-if="editForm.renew_mode === 'docker'">
            <n-form-item label="Docker/反向代理站点">
              <n-space vertical style="width: 100%">
                <n-space>
                  <n-input-number
                    v-if="showManualDockerInput"
                    :value="editForm.docker_id"
                    :min="1"
                    :precision="0"
                    placeholder="手工填写宝塔 Docker 站点 ID"
                    style="width: 260px"
                    @update:value="onManualDockerIdChange"
                  />
                  <n-select
                    v-else
                    :value="editForm.docker_id"
                    :options="dockerSiteOptions"
                    :loading="loadingDockerSites"
                    filterable
                    clearable
                    placeholder="按域名选择 Docker/反向代理站点"
                    style="min-width: 360px"
                    @update:value="onDockerSiteChange"
                  />
                  <n-button :loading="loadingDockerSites" :disabled="!editForm.panel_id" @click="loadDockerSites">刷新站点</n-button>
                  <n-button
                    v-if="editForm.panel_id && !dockerSitesError && !(dockerSitesLoaded && dockerSites.length === 0)"
                    quaternary
                    @click="manualDockerId = !manualDockerId"
                  >{{ manualDockerId ? '从列表选择' : '手工填写' }}</n-button>
                </n-space>
                <span v-if="!editForm.panel_id" style="font-size: 12px; color: #999">请先选择宝塔面板，选择后自动读取 Docker 站点</span>
                <span v-else-if="dockerSitesError" style="font-size: 12px; color: #d03050">{{ dockerSitesError }}</span>
                <span v-else-if="dockerSitesLoaded && dockerSites.length === 0" style="font-size: 12px; color: #999">该面板未发现 Docker 站点，可手工填写站点 ID</span>
                <span v-else-if="savedDockerIdMissing" style="font-size: 12px; color: #d03050">该 ID 不在站点列表中，可能不是 Docker 站点 ID，请重新选择</span>
                <span v-else-if="dockerSiteNameMismatch" style="font-size: 12px; color: #d03050">
                  当前站点名与所选站点不一致
                  <n-button text size="tiny" type="primary" @click="useSelectedDockerSiteName">使用站点名</n-button>
                </span>
                <span v-else-if="dockerDomainMismatch" style="font-size: 12px; color: #d03050">所选站点名与监控域名不一致，请确认是否是该域名的 Docker 站点</span>
                <span v-else style="font-size: 12px; color: #999">
                  {{ manualDockerId
                    ? '手工填写 Docker 站点 ID，可随时切回列表选择'
                    : `从站点列表选择，站点 ID 和站点名自动填充${editForm.docker_id ? '：' + editForm.docker_id : ''}` }}
                </span>
              </n-space>
            </n-form-item>
            <n-form-item v-if="showManualDockerInput" label="Docker 站点名（手工模式）">
              <n-space vertical style="width: 100%">
                <n-input v-model:value="editForm.site_name" placeholder="站点主域名，例如 dashboard.example.com" />
                <span style="font-size: 12px; color: #999">必须与宝塔 Docker 站点的主域名一致；留空则使用当前域名</span>
              </n-space>
            </n-form-item>
          </template>
          <template v-else>
            <n-form-item label="部署站点名（可选）">
              <n-space vertical style="width: 100%">
                <n-space>
                  <n-select
                    v-model:value="editForm.site_name"
                    :options="siteOptions"
                    filterable
                    tag
                    clearable
                    placeholder="留空使用 ACME 订单域名"
                    style="min-width: 260px"
                  />
                  <n-button
                    :loading="loadingSites"
                    :disabled="!editForm.panel_id"
                    @click="handleLoadSites"
                  >读取站点/订单</n-button>
                </n-space>
                <span style="font-size: 12px; color: #999">优先按 ACME 订单域名匹配；无订单时按该名称匹配宝塔站点</span>
              </n-space>
            </n-form-item>
            <n-form-item label="ACME 订单 ID（可选）">
              <n-input v-model:value="editForm.order_index" placeholder="留空自动匹配该域名最新的有效订单" />
            </n-form-item>
            <n-space>
              <n-form-item label="站点 ID（可选）">
                <n-input-number v-model:value="editForm.site_id" :min="1" placeholder="无订单时新申请需要" style="width: 180px" />
              </n-form-item>
              <n-form-item label="站点根目录（可选）">
                <n-input v-model:value="editForm.site_path" placeholder="/www/wwwroot/example.com" style="width: 280px" />
              </n-form-item>
            </n-space>
          </template>
          <n-form-item label="自动续签">
            <n-switch v-model:value="editForm.cert_auto_renew" />
            <span style="font-size: 12px; color: #999; margin-left: 8px">证书进入到期告警阈值后自动触发</span>
          </n-form-item>
        </template>
        <div v-else style="font-size: 12px; color: #999; padding-left: 4px">
          该域名不通过本平台自动续签，仍保留证书到期监控。
        </div>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="showEditModal = false">取消</n-button>
          <n-button type="primary" :loading="editSaving" @click="handleSaveEdit">保存</n-button>
        </n-space>
      </template>
    </n-modal>

    <!-- Baota Panel Management Modal -->
    <n-modal v-model:show="showPanelModal" preset="card" title="宝塔面板管理" style="width: 820px">
      <n-space justify="space-between" align="center" style="margin-bottom: 12px">
        <span style="font-size: 12px; color: #999">面板需开启 API 接口并将本平台服务器 IP 加入白名单</span>
        <n-space align="center">
          <span v-if="panelCheckedKeys.length" style="font-size: 12px; color: #3c6e1f">
            已选 {{ panelCheckedKeys.length }} 项
          </span>
          <BatchDeleteButton
            v-if="panelCheckedKeys.length"
            size="small"
            noun="宝塔面板"
            :count="panelCheckedKeys.length"
            :action="handleBatchDeletePanels"
          />
          <n-button size="small" type="primary" @click="openPanelCreate">添加面板</n-button>
        </n-space>
      </n-space>
      <n-data-table
        :columns="panelColumns"
        :data="panels"
        :loading="panelLoading"
        :row-key="(r: BaotaPanel) => r.id"
        v-model:checked-row-keys="panelCheckedKeys"
        size="small"
      />
      <template v-if="showPanelForm">
        <n-divider />
        <n-form :model="panelForm" label-placement="top">
          <n-form-item label="名称">
            <n-input v-model:value="panelForm.name" placeholder="如：生产宝塔" />
          </n-form-item>
          <n-form-item label="面板地址">
            <n-input v-model:value="panelForm.panel_url" placeholder="https://1.2.3.4:8888" />
          </n-form-item>
          <n-form-item :label="editingPanelId ? 'API 密钥（留空不修改）' : 'API 密钥'">
            <n-input v-model:value="panelForm.api_key" type="password" show-password-on="click" placeholder="面板设置 → API 接口" />
          </n-form-item>
          <n-space>
            <n-form-item label="校验面板 TLS 证书">
              <n-switch v-model:value="panelForm.verify_tls" />
            </n-form-item>
            <n-form-item label="启用">
              <n-switch v-model:value="panelForm.enabled" />
            </n-form-item>
          </n-space>
          <div style="font-size: 12px; color: #999">自签证书面板可关闭 TLS 校验；HTTP 面板的 API 密钥可能被窃听，建议使用 HTTPS 或仅在内网访问。</div>
        </n-form>
      </template>
      <template #footer>
        <n-space justify="end">
          <n-button @click="showPanelModal = false">关闭</n-button>
          <n-button v-if="showPanelForm" type="primary" :loading="panelSaving" @click="handleSavePanel">保存面板</n-button>
        </n-space>
      </template>
    </n-modal>

    <!-- Baota Panel Test Log Modal -->
    <n-modal v-model:show="showTestLogModal" preset="card" title="宝塔面板连接测试" style="width: 760px">
      <n-space vertical :size="12">
        <n-alert v-if="testResult" :type="testAlertType" :title="testAlertTitle">
          {{ testResult.message }}
        </n-alert>
        <n-log :log="testLogText" :rows="16" :loading="testingPanel" />
        <n-space justify="end">
          <n-button :disabled="!testLogText" @click="copyTestLog">复制日志</n-button>
          <n-button type="primary" @click="showTestLogModal = false">关闭</n-button>
        </n-space>
      </n-space>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, h, onMounted, onUnmounted, ref } from 'vue'
import { useMessage, NTag, NButton, NIcon, NSpace, NDataTable, NModal, NForm, NFormItem, NInput, NInputNumber, NH3, NSwitch, NSelect, NDivider, NEllipsis, NAlert, NLog, useDialog } from 'naive-ui'
import { AddOutline, CloudUploadOutline, RefreshOutline, ServerOutline } from '@vicons/ionicons5'
import {
  fetchDomains, addDomain, batchImportDomains, refreshAllDomains, refreshDomain,
  deleteDomain, toggleDomainAlert, batchToggleDomainAlert, batchSetNotificationGroup,
  updateDomain, renewDomainCert, batchDeleteDomains,
} from '@/api/domains'
import BatchDeleteButton from '@/components/BatchDeleteButton.vue'
import { fetchGroups } from '@/api/notification-groups'
import { fetchBaotaPanels, createBaotaPanel, updateBaotaPanel, deleteBaotaPanel, testBaotaPanel, fetchBaotaDockerSites, batchDeleteBaotaPanels } from '@/api/baota'
import { fetchCertProviders } from '@/api/cert-providers'
import { useAuthStore } from '@/stores/auth'
import type { DomainInfo, DomainUpdate } from '@/api/domains'
import type { BaotaPanel, BaotaPanelUpdate, BaotaDockerSite, BaotaTestResult } from '@/api/baota'
import type { CertProvider } from '@/api/cert-providers'
import type { NotificationGroup } from '@/api/notification-groups'
import type { DataTableColumn } from 'naive-ui'
import { checkDomain, checkDomainEntry, checkName, checkPanelUrl, checkTokenValue, trimmed } from '@/utils/validation'

const message = useMessage()
const dialog = useDialog()
const auth = useAuthStore()
const isAdmin = computed(() => auth.user?.role === 'admin')

const domains = ref<DomainInfo[]>([])
const loading = ref(false)
const refreshing = ref(false)
const adding = ref(false)
const importing = ref(false)
const panels = ref<BaotaPanel[]>([])
const providers = ref<CertProvider[]>([])

const showAddModal = ref(false)
const addForm = ref({ domain: '', port: 443 })
const addFormRef = ref()
const addRules = {
  domain: [
    { required: true, message: '请输入域名', trigger: ['input', 'blur'] },
    {
      validator: (_rule: unknown, value: string) => {
        const msg = checkDomain(value, '域名')
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
  port: [
    { required: true, type: 'number' as const, message: '请输入端口', trigger: ['change', 'blur'] },
    {
      validator: (_rule: unknown, value: number | null) => {
        if (value === null || value === undefined) return new Error('请输入端口')
        if (!Number.isInteger(value) || value < 1 || value > 65535) return new Error('端口必须在 1-65535 之间')
        return true
      },
      trigger: ['change', 'blur'],
    },
  ],
}

const showImportModal = ref(false)
const importText = ref('')
const checkedRowKeys = ref<number[]>([])
const panelCheckedKeys = ref<number[]>([])
const selectedNotifGroup = ref<number | null>(null)
const notificationGroups = ref<NotificationGroup[]>([])
const notifGroupOptions = computed(() =>
  notificationGroups.value.map((g) => ({ label: g.name, value: g.id }))
)

const showEditModal = ref(false)
const editSaving = ref(false)
const loadingSites = ref(false)
const siteOptions = ref<{ label: string; value: string }[]>([])
const editForm = ref({
  id: 0,
  domain: '',
  port: 443,
  alert_enabled: true,
  notification_group_id: null as number | null,
  cert_provider: 'none',
  panel_id: null as number | null,
  site_name: '',
  renew_mode: 'auto',
  docker_id: null as number | null,
  order_index: '',
  site_id: null as number | null,
  site_path: '',
  cert_auto_renew: false,
})
const renewModeOptions = [
  { label: '自动（优先 ACME 订单）', value: 'auto' },
  { label: 'Docker/反向代理项目（重新申请）', value: 'docker' },
]

const dockerSites = ref<BaotaDockerSite[]>([])
const loadingDockerSites = ref(false)
const dockerSitesLoaded = ref(false)
const dockerSitesError = ref('')
const manualDockerId = ref(false)
const dockerIdTouched = ref(false)
let dockerSitesRequestId = 0
let previousRenewMode = ''

function findDockerSite(siteId: number | null) {
  if (siteId == null) return null
  return dockerSites.value.find((s) => s.id === siteId) || null
}

function dockerDomainMatches(siteName: string, domain: string) {
  const site = siteName.trim().toLowerCase()
  const host = domain.trim().toLowerCase()
  return !!site && !!host && (
    site === host ||
    site === `www.${host}` ||
    host === `www.${site}`
  )
}

const dockerSiteOptions = computed(() => {
  const options = dockerSites.value.map((s) => ({
    label: [s.name + ` (#${s.id})`, s.type, s.project_name].filter(Boolean).join(' · '),
    value: s.id,
  }))
  const current = editForm.value.docker_id
  if (current != null && !findDockerSite(current)) {
    options.push({ label: `已保存站点 #${current}`, value: current })
  }
  return options
})
const selectedDockerSite = computed(() => findDockerSite(editForm.value.docker_id))
const dockerSiteNameMismatch = computed(() => {
  const site = selectedDockerSite.value
  return !!site && !!editForm.value.site_name &&
    editForm.value.site_name.toLowerCase() !== site.name.toLowerCase()
})
const dockerDomainMismatch = computed(() => {
  const site = selectedDockerSite.value
  return !!site && !dockerDomainMatches(site.name, editForm.value.domain)
})
const savedDockerIdMissing = computed(() =>
  editForm.value.docker_id != null &&
  dockerSitesLoaded.value &&
  !findDockerSite(editForm.value.docker_id)
)
const showManualDockerInput = computed(() =>
  editForm.value.renew_mode === 'docker' &&
  (manualDockerId.value ||
   !editForm.value.panel_id ||
   dockerSitesError.value !== '' ||
   (dockerSitesLoaded.value && dockerSites.value.length === 0))
)

const renewingIds = ref<number[]>([])
const renewTimers: Record<number, ReturnType<typeof setInterval>> = {}

function stopRenewPolling(id: number) {
  const timer = renewTimers[id]
  if (timer) {
    clearInterval(timer)
    delete renewTimers[id]
  }
}

const showPanelModal = ref(false)
const showPanelForm = ref(false)
const editingPanelId = ref<number | null>(null)
const panelSaving = ref(false)
const panelLoading = ref(false)
const panelForm = ref({ name: '', panel_url: '', api_key: '', verify_tls: true, enabled: true })

const showTestLogModal = ref(false)
const testingPanel = ref(false)
const testResult = ref<BaotaTestResult | null>(null)

const testAllStepsOk = computed(() => {
  const steps = (testResult.value?.logs || []).filter(
    (log) => log.step === 'orders' || log.step === 'sites',
  )
  return steps.length > 0 && steps.every((log) => log.ok)
})

const testAlertType = computed<'success' | 'warning' | 'error'>(() => {
  if (testResult.value?.ok) return 'success'
  return testAllStepsOk.value ? 'warning' : 'error'
})

const testAlertTitle = computed(() => {
  if (testResult.value?.ok) return '连接成功'
  return testAllStepsOk.value ? '连接成功，但无可用数据' : '连接失败'
})

const testLogText = computed(() => {
  if (testResult.value) return buildTestLogText(testResult.value)
  return testingPanel.value ? '正在测试连接...' : ''
})

const panelOptions = computed(() =>
  panels.value.map((p) => ({ label: p.enabled ? p.name : `${p.name}（已禁用）`, value: p.id }))
)
const providerOptions = computed(() => [
  { label: '未接入', value: 'none' },
  ...providers.value.filter((p) => p.enabled).map((p) => ({ label: p.name, value: p.key })),
  { label: '其它平台（预留）', value: '__other__', disabled: true },
])

function statusTag(info: DomainInfo) {
  if (info.ssl_probe_ok === false) {
    return h(NTag, { type: 'error', size: 'small', title: info.ssl_probe_error || '探测失败' }, { default: () => '探测失败' })
  }
  if (info.ssl_expired) {
    return h(NTag, { type: 'error', size: 'small' }, { default: () => '已过期' })
  }
  if (info.ssl_chain_valid === false) {
    return h(NTag, { type: 'error', size: 'small', title: info.ssl_chain_error || '证书链校验失败' }, { default: () => '证书链异常' })
  }
  if (info.ssl_not_after === null) {
    return h(NTag, { type: 'default', size: 'small' }, { default: () => '未检测' })
  }
  if (info.days_remaining !== null && info.days_remaining <= 30) {
    return h(NTag, { type: 'warning', size: 'small' }, { default: () => '即将过期' })
  }
  return h(NTag, { type: 'success', size: 'small' }, { default: () => '有效' })
}

function chainTooltip(row: DomainInfo) {
  if (row.ssl_probe_ok === false) return row.ssl_probe_error || '证书探测失败'
  const parts: string[] = []
  if (row.ssl_chain_error) parts.push(row.ssl_chain_error)
  if (row.ssl_chain_certs) parts.push(`服务端下发 ${row.ssl_chain_certs} 张证书`)
  const subjects = (row.ssl_chain_info || [])
    .map((item) => item.subject)
    .filter((subject): subject is string => Boolean(subject))
  if (subjects.length) parts.push(`证书链: ${subjects.join(' → ')}`)
  return parts.join('\n') || '尚未进行证书链校验'
}

function chainTag(row: DomainInfo) {
  const title = chainTooltip(row)
  if (row.ssl_probe_ok === false) {
    return h(NTag, { type: 'default', size: 'small', title }, () => '未校验')
  }
  if (row.ssl_chain_valid === true) {
    return h(NTag, { type: 'success', size: 'small', title }, () => '正常')
  }
  if (row.ssl_chain_valid === false) {
    return h(NTag, { type: 'error', size: 'small', title }, () => '异常')
  }
  return h(NTag, { type: 'default', size: 'small', title }, () => '未检测')
}

function formatTime(val: string | null) {
  if (!val) return '-'
  const d = new Date(val)
  return d.toLocaleString('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit',
  })
}

function daysRemaining(info: DomainInfo) {
  if (info.days_remaining === null) return '-'
  if (info.days_remaining < 0) return `${Math.abs(info.days_remaining)}天前`
  return `${info.days_remaining} 天`
}

function providerCell(row: DomainInfo) {
  const provider = row.cert_provider || 'none'
  if (provider === 'none') {
    return h(NTag, { type: 'default', size: 'small' }, () => '未接入')
  }
  if (provider !== 'baota') {
    return h(NTag, { type: 'info', size: 'small' }, () => provider)
  }
  const panel = panels.value.find((p) => p.id === row.cert_provider_config?.panel_id)
  if (!panel) {
    return h(NTag, { type: 'info', size: 'small' }, () => '宝塔面板')
  }
  // 面板名最长 128 字符，用省略号限制在列宽内，悬浮显示全名
  return h('div', { style: 'display: flex; align-items: center; gap: 6px; min-width: 0; overflow: hidden' }, [
    h(NTag, { type: 'info', size: 'small', style: { flexShrink: 0 } }, () => '宝塔'),
    h(NEllipsis, { tooltip: true, style: { minWidth: 0 } }, () => panel.name),
  ])
}

function renewStatusType(status: string): 'success' | 'error' | 'info' | 'warning' | 'default' {
  if (status === 'success') return 'success'
  if (status === 'failed') return 'error'
  if (status === 'pending') return 'info'
  if (status === 'skipped') return 'warning'
  return 'default'
}

function renewStatusTag(row: DomainInfo) {
  const labels: Record<string, string> = { pending: '进行中', success: '成功', failed: '失败', skipped: '跳过' }
  const title = row.last_renew_error || (row.last_renew_attempt_at ? `最近尝试: ${formatTime(row.last_renew_attempt_at)}` : '')
  return h(
    NTag,
    { type: renewStatusType(row.last_renew_status), size: 'small', title },
    () => labels[row.last_renew_status] || '未尝试',
  )
}

const columns: DataTableColumn<DomainInfo>[] = [
  { type: 'selection' as const },
  { title: '域名', key: 'domain', width: 200, ellipsis: { tooltip: true } },
  { title: '端口', key: 'port', width: 70 },
  { title: '证书主题', key: 'ssl_subject', width: 200, ellipsis: { tooltip: true }, render: (r) => r.ssl_subject || '-' },
  { title: '颁发者', key: 'ssl_issuer', width: 180, ellipsis: { tooltip: true }, render: (r) => r.ssl_issuer || '-' },
  { title: '生效时间', key: 'ssl_not_before', width: 170, render: (r) => formatTime(r.ssl_not_before) },
  { title: '过期时间', key: 'ssl_not_after', width: 170, render: (r) => formatTime(r.ssl_not_after) },
  { title: '剩余', key: 'days_remaining', width: 80, render: (r) => daysRemaining(r) },
  { title: '维护平台', key: 'cert_provider', width: 170, render: providerCell },
  { title: '续签状态', key: 'last_renew_status', width: 110, render: renewStatusTag },
  { title: '告警', key: 'alert_enabled', width: 70,
    render: (row) => h(NSwitch, { size: 'small', value: row.alert_enabled, onUpdateValue: () => handleToggleAlert(row) }),
  },
  { title: '证书链', key: 'ssl_chain_valid', width: 90, render: (r) => chainTag(r) },
  { title: '状态', key: 'ssl_expired', width: 90, render: (r) => statusTag(r) },
  { title: '最近校验', key: 'last_checked_at', width: 170, render: (r) => formatTime(r.last_checked_at) },
  {
    title: '操作', key: 'actions', width: 230,
    render: (row) => {
      const actions = [
        h(NButton, { size: 'small', quaternary: true, onClick: () => handleRefresh(row.id) },
          { icon: () => h(NIcon, null, () => h(RefreshOutline)) }),
      ]
      if (isAdmin.value) {
        actions.push(h(NButton, {
          size: 'small',
          quaternary: true,
          type: 'primary',
          loading: renewingIds.value.includes(row.id),
          disabled: row.cert_provider === 'none' || renewingIds.value.includes(row.id),
          onClick: () => handleRenew(row),
        }, { default: () => '续签' }))
        actions.push(h(NButton, { size: 'small', quaternary: true, onClick: () => openEdit(row) },
          { default: () => '编辑' }))
      }
      actions.push(h(NButton, { size: 'small', quaternary: true, type: 'error', onClick: () => handleDelete(row) },
        { default: () => '删除' }))
      return h(NSpace, { size: 'small' }, { default: () => actions })
    },
  },
]

const panelColumns: DataTableColumn<BaotaPanel>[] = [
  { type: 'selection' as const },
  { title: '名称', key: 'name', width: 130, ellipsis: { tooltip: true } },
  { title: '面板地址', key: 'panel_url', ellipsis: { tooltip: true } },
  {
    title: '密钥', key: 'api_key_configured', width: 80,
    render: (r) => h(NTag, { type: r.api_key_configured ? 'success' : 'warning', size: 'small' }, () => r.api_key_configured ? '已配置' : '未配置'),
  },
  {
    title: '状态', key: 'enabled', width: 70,
    render: (r) => h(NTag, { type: r.enabled ? 'success' : 'default', size: 'small' }, () => r.enabled ? '启用' : '禁用'),
  },
  {
    title: '操作', key: 'actions', width: 170,
    render: (r) => h(NSpace, { size: 'small' }, () => [
      h(NButton, { size: 'tiny', quaternary: true, onClick: () => handleTestPanel(r) }, () => '测试'),
      h(NButton, { size: 'tiny', quaternary: true, onClick: () => openPanelEdit(r) }, () => '编辑'),
      h(NButton, { size: 'tiny', quaternary: true, type: 'error', onClick: () => handleDeletePanel(r) }, () => '删除'),
    ]),
  },
]

async function loadMeta() {
  try {
    notificationGroups.value = (await fetchGroups()).data
  } catch (_e) { /* ignore */ }
  try {
    const [panelResp, providerResp] = await Promise.all([fetchBaotaPanels(), fetchCertProviders()])
    panels.value = panelResp.data
    providers.value = providerResp.data
  } catch (_e) {
    // 非管理员无法读取面板详情，但平台列表仍用于表单展示
    try { providers.value = (await fetchCertProviders()).data } catch (_e2) { /* ignore */ }
  }
}

async function loadDomains(silent = false) {
  if (!silent) loading.value = true
  try {
    domains.value = (await fetchDomains()).data
  } catch (e: any) {
    message.error(e.response?.data?.detail || '加载失败')
  } finally {
    if (!silent) loading.value = false
  }
}

async function handleAdd() {
  const valid = await addFormRef.value?.validate().catch(() => false)
  if (!valid) return
  adding.value = true
  try {
    await addDomain(trimmed(addForm.value.domain).toLowerCase(), addForm.value.port)
    message.success('添加成功')
    showAddModal.value = false
    addForm.value = { domain: '', port: 443 }
    await loadDomains()
  } catch (e: any) {
    message.error(e.message || e.response?.data?.detail || '添加失败')
  } finally {
    adding.value = false
  }
}

async function handleBatchImport() {
  const lines = importText.value.split('\n').map(s => s.trim()).filter(s => s)
  if (!lines.length) {
    message.warning('请输入至少一个域名')
    return
  }
  if (lines.length > 500) {
    message.warning('单次最多导入 500 个域名')
    return
  }
  const invalidLine = lines.findIndex((line) => checkDomainEntry(line) !== null)
  if (invalidLine >= 0) {
    message.warning(`第 ${invalidLine + 1} 个域名格式不正确：${checkDomainEntry(lines[invalidLine])}`)
    return
  }
  importing.value = true
  try {
    const resp = await batchImportDomains(lines)
    const r = resp.data.result
    message.success(`导入完成：新增 ${r.added}，跳过 ${r.skipped}，无效 ${r.invalid}`)
    showImportModal.value = false
    importText.value = ''
    domains.value = resp.data.domains
  } catch (e: any) {
    message.error(e.response?.data?.detail || '导入失败')
  } finally {
    importing.value = false
  }
}

async function handleRefreshAll() {
  refreshing.value = true
  try {
    const resp = await refreshAllDomains()
    domains.value = resp.data.domains
    message.success(`已刷新 ${resp.data.refreshed} 个域名`)
  } catch (e: any) {
    message.error(e.response?.data?.detail || '刷新失败')
  } finally {
    refreshing.value = false
  }
}

async function handleRefresh(id: number) {
  try {
    await refreshDomain(id)
    message.success('刷新成功')
    await loadDomains()
  } catch (e: any) {
    message.error(e.response?.data?.detail || '刷新失败')
  }
}

function handleDelete(row: DomainInfo) {
  dialog.warning({
    title: '确认删除',
    content: `确定要删除域名 "${row.domain}" 吗？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await deleteDomain(row.id)
        message.success('删除成功')
        checkedRowKeys.value = checkedRowKeys.value.filter(id => id !== row.id)
        await loadDomains()
      } catch (e: any) {
        message.error(e.message || '删除失败')
      }
    },
  })
}

async function handleBatchDelete() {
  try {
    const resp = await batchDeleteDomains([...checkedRowKeys.value])
    message.success(`已删除 ${resp.data.deleted} 个域名`)
    if (resp.data.missing.length) {
      message.warning(`${resp.data.missing.length} 项已不存在，已跳过`)
    }
    checkedRowKeys.value = []
    await loadDomains()
  } catch (e: any) {
    message.error(e.message || '删除失败')
  }
}

async function handleToggleAlert(row: DomainInfo) {
  try {
    await toggleDomainAlert(row.id)
    await loadDomains()
  } catch (e: any) {
    message.error(e.response?.data?.detail || '操作失败')
  }
}

async function handleBatchToggleAlert(enabled: boolean) {
  try {
    const resp = await batchToggleDomainAlert(checkedRowKeys.value, enabled)
    domains.value = resp.data.domains
    checkedRowKeys.value = []
    message.success(`已${enabled ? '启用' : '停用'} ${resp.data.updated} 个域名的告警`)
  } catch (e: any) {
    message.error(e.response?.data?.detail || '操作失败')
  }
}

async function handleBatchSetNotifGroup() {
  try {
    const resp = await batchSetNotificationGroup(checkedRowKeys.value, selectedNotifGroup.value ?? null)
    await loadDomains()
    checkedRowKeys.value = []
    message.success(`已更新 ${resp.data.updated} 个域名的通知组`)
  } catch (e: any) {
    message.error(e.response?.data?.detail || '操作失败')
  }
}

function openEdit(row: DomainInfo) {
  const config = row.cert_provider_config || {}
  editForm.value = {
    id: row.id,
    domain: row.domain,
    port: row.port,
    alert_enabled: row.alert_enabled,
    notification_group_id: row.notification_group_id ?? null,
    cert_provider: row.cert_provider || 'none',
    panel_id: config.panel_id ?? null,
    site_name: config.site_name || '',
    renew_mode: config.mode || 'auto',
    docker_id: config.docker_id ?? null,
    order_index: config.order_index || '',
    site_id: config.site_id ?? null,
    site_path: config.site_path || '',
    cert_auto_renew: row.cert_auto_renew,
  }
  previousRenewMode = editForm.value.renew_mode
  siteOptions.value = config.site_name ? [{ label: config.site_name, value: config.site_name }] : []
  showEditModal.value = true
  clearDockerSiteState()
  if (editForm.value.cert_provider === 'baota' && editForm.value.renew_mode === 'docker' && editForm.value.panel_id) {
    void loadDockerSites()
  }
}

function clearDockerSiteState() {
  dockerSitesRequestId += 1
  manualDockerId.value = false
  dockerIdTouched.value = false
  dockerSites.value = []
  dockerSitesLoaded.value = false
  dockerSitesError.value = ''
  loadingDockerSites.value = false
}

function isDockerSitesRequestStale(requestId: number, panelId: number) {
  return requestId !== dockerSitesRequestId ||
    editForm.value.panel_id !== panelId ||
    editForm.value.renew_mode !== 'docker'
}

function applyDockerSiteMatch() {
  if (manualDockerId.value || dockerIdTouched.value) return
  const domain = editForm.value.domain.trim().toLowerCase()
  if (!domain) return
  const current = findDockerSite(editForm.value.docker_id)
  if (current) {
    if (!editForm.value.site_name) editForm.value.site_name = current.name
    return
  }
  const matches = dockerSites.value.filter((s) => dockerDomainMatches(s.name, domain))
  if (matches.length === 1) {
    editForm.value.docker_id = matches[0].id
    editForm.value.site_name = matches[0].name
  }
}

function onDockerSiteChange(siteId: number | null) {
  dockerIdTouched.value = true
  editForm.value.docker_id = siteId
  const site = findDockerSite(siteId)
  editForm.value.site_name = site ? site.name : ''
}

function onManualDockerIdChange(value: number | null) {
  const previousSite = selectedDockerSite.value
  dockerIdTouched.value = true
  editForm.value.docker_id = value
  const site = findDockerSite(value)
  if (site) {
    editForm.value.site_name = site.name
  } else if (previousSite) {
    editForm.value.site_name = ''
  }
}

function useSelectedDockerSiteName() {
  if (selectedDockerSite.value) editForm.value.site_name = selectedDockerSite.value.name
}

async function loadDockerSites() {
  const panelId = editForm.value.panel_id
  if (editForm.value.cert_provider !== 'baota' || editForm.value.renew_mode !== 'docker' || !panelId) {
    return
  }
  const requestId = ++dockerSitesRequestId
  loadingDockerSites.value = true
  dockerSitesError.value = ''
  try {
    const resp = await fetchBaotaDockerSites(panelId)
    if (isDockerSitesRequestStale(requestId, panelId)) return
    dockerSites.value = resp.data || []
    dockerSitesLoaded.value = true
    applyDockerSiteMatch()
  } catch (e: any) {
    if (isDockerSitesRequestStale(requestId, panelId)) return
    dockerSites.value = []
    dockerSitesLoaded.value = true
    dockerSitesError.value = e.message || '读取 Docker 站点列表失败'
  } finally {
    if (requestId === dockerSitesRequestId) loadingDockerSites.value = false
  }
}

function onRenewModeChange(value: string) {
  if (value === previousRenewMode) return
  previousRenewMode = value
  editForm.value.site_name = ''
  if (value === 'docker') {
    if (editForm.value.panel_id) void loadDockerSites()
  } else {
    clearDockerSiteState()
  }
}

function onProviderChange(value: string) {
  if (value !== 'baota') {
    editForm.value.panel_id = null
    editForm.value.site_name = ''
    editForm.value.docker_id = null
    editForm.value.order_index = ''
    editForm.value.site_id = null
    editForm.value.site_path = ''
    editForm.value.cert_auto_renew = false
    siteOptions.value = []
    clearDockerSiteState()
  }
}

function onPanelChange() {
  editForm.value.site_name = ''
  editForm.value.docker_id = null
  editForm.value.order_index = ''
  editForm.value.site_id = null
  editForm.value.site_path = ''
  siteOptions.value = []
  clearDockerSiteState()
  if (editForm.value.renew_mode === 'docker') void loadDockerSites()
}

function buildTestLogText(result: BaotaTestResult) {
  const labels: Record<string, string> = {
    context: '连接信息',
    orders: '读取证书订单',
    sites: '读取站点列表',
    request: '请求',
  }
  const lines = [
    `面板连接测试：${result.ok ? '成功' : '失败'}`,
    `结果：${result.message}`,
    '----------------------------------------',
    ...(result.logs || []).map((log) => {
      const status = log.ok ? '[OK]  ' : '[FAIL]'
      const duration = log.duration_ms > 0 ? ` (${log.duration_ms}ms)` : ''
      return `${status} ${labels[log.step] || log.step}${duration}: ${log.message}`
    }),
  ]
  return lines.join('\n')
}

async function fetchPanelTest(panelId: number): Promise<BaotaTestResult> {
  try {
    const resp = await testBaotaPanel(panelId)
    return resp.data
  } catch (e: any) {
    const detail = e.message || '连接失败'
    return {
      ok: false,
      message: detail,
      sites: [],
      orders: [],
      logs: [{ step: 'request', ok: false, message: detail, duration_ms: 0 }],
    }
  }
}

function showTestResult(result: BaotaTestResult) {
  testResult.value = result
  const text = buildTestLogText(result)
  if (result.ok) console.info('[baota-test]', text)
  else console.error('[baota-test]', text)
  showTestLogModal.value = true
}

async function copyTestLog() {
  try {
    await navigator.clipboard.writeText(testLogText.value)
    message.success('日志已复制')
  } catch {
    message.warning('复制失败，请手动选择日志')
  }
}

async function handleLoadSites() {
  if (!editForm.value.panel_id) return
  loadingSites.value = true
  try {
    const result = await fetchPanelTest(editForm.value.panel_id)
    if (!result.ok) {
      showTestResult(result)
      return
    }
    const sites = result.sites || []
    const orders = result.orders || []
    if (sites.length) {
      siteOptions.value = sites.map((s) => ({ label: s.name, value: s.name }))
    } else if (orders.length) {
      const domains = Array.from(new Set(orders.flatMap((o) => o.domains)))
      siteOptions.value = domains.map((d) => ({ label: d, value: d }))
    } else {
      siteOptions.value = []
    }
    message.success(result.message || `读取到 ${sites.length} 个站点`)
  } finally {
    loadingSites.value = false
  }
}

function handleSaveEdit() {
  if (editForm.value.cert_provider === 'baota' && !editForm.value.panel_id) {
    message.warning('请选择宝塔面板')
    return
  }
  if (editForm.value.cert_provider === 'baota') {
    const siteNameError = checkName(editForm.value.site_name || '', '站点名', 256, false)
    if (siteNameError) { message.warning(siteNameError); return }
    if (editForm.value.renew_mode === 'auto') {
      const orderIndex = (editForm.value.order_index || '').trim()
      if (orderIndex && !/^[A-Za-z0-9._-]{1,64}$/.test(orderIndex)) {
        message.warning('ACME 订单 ID 格式不正确')
        return
      }
      const sitePath = (editForm.value.site_path || '').trim()
      const pathError = checkName(sitePath, '站点根目录', 512, false)
      if (pathError) { message.warning(pathError); return }
      if (sitePath && !sitePath.startsWith('/')) {
        message.warning('站点根目录必须以 / 开头')
        return
      }
    }
  }
  if (editForm.value.cert_provider === 'baota' && editForm.value.renew_mode === 'docker' && !editForm.value.docker_id) {
    message.warning('请选择或填写 Docker 站点')
    return
  }
  if (editForm.value.cert_provider === 'baota' && editForm.value.renew_mode === 'docker' && dockerSiteNameMismatch.value) {
    message.warning('当前站点名与所选 Docker 站点不一致，请点击“使用站点名”或重新选择站点')
    return
  }
  if (
    editForm.value.cert_provider === 'baota' &&
    editForm.value.renew_mode === 'docker' &&
    dockerSitesLoaded.value &&
    !dockerSitesError.value &&
    savedDockerIdMissing.value
  ) {
    dialog.warning({
      title: '站点 ID 不在列表中',
      content: '当前站点 ID 不在该面板的 Docker 站点列表中，可能无法续签。仍要保存吗？',
      positiveText: '仍要保存',
      negativeText: '取消',
      onPositiveClick: () => { void doSaveEdit() },
    })
    return
  }
  void doSaveEdit()
}

async function doSaveEdit() {
  editSaving.value = true
  try {
    const payload: DomainUpdate = {
      port: editForm.value.port,
      alert_enabled: editForm.value.alert_enabled,
      notification_group_id: editForm.value.notification_group_id,
      cert_provider: editForm.value.cert_provider,
      cert_provider_config: editForm.value.cert_provider === 'baota'
        ? {
            panel_id: editForm.value.panel_id!,
            site_name: (editForm.value.site_name || '').trim(),
            mode: editForm.value.renew_mode,
            docker_id: editForm.value.renew_mode === 'docker' ? editForm.value.docker_id : null,
            order_index: editForm.value.renew_mode === 'auto' ? (editForm.value.order_index || '').trim() : '',
            site_id: editForm.value.renew_mode === 'auto' ? editForm.value.site_id : null,
            site_path: editForm.value.renew_mode === 'auto' ? (editForm.value.site_path || '').trim() : '',
          }
        : {},
      cert_auto_renew: editForm.value.cert_provider === 'baota' ? editForm.value.cert_auto_renew : false,
    }
    await updateDomain(editForm.value.id, payload)
    message.success('保存成功')
    showEditModal.value = false
    await loadDomains()
  } catch (e: any) {
    message.error(e.response?.data?.detail || e.message || '保存失败')
  } finally {
    editSaving.value = false
  }
}

async function handleRenew(row: DomainInfo) {
  const beforeAttempt = row.last_renew_attempt_at
  try {
    await renewDomainCert(row.id)
    message.info('已开始续签，请稍候')
    stopRenewPolling(row.id)
    if (!renewingIds.value.includes(row.id)) {
      renewingIds.value = [...renewingIds.value, row.id]
    }
    const started = Date.now()
    renewTimers[row.id] = setInterval(async () => {
      await loadDomains(true)
      const current = domains.value.find((d) => d.id === row.id)
      const changed = current && current.last_renew_attempt_at !== beforeAttempt && current.last_renew_status !== 'pending'
      if (changed || Date.now() - started > 300000) {
        stopRenewPolling(row.id)
        renewingIds.value = renewingIds.value.filter((id) => id !== row.id)
        if (current?.last_renew_status === 'success') {
          message.success('证书续签成功')
        } else if (current?.last_renew_status === 'failed') {
          message.error(current.last_renew_error || '证书续签失败')
        } else if (current?.last_renew_status === 'skipped') {
          message.warning(current.last_renew_error || '续签已跳过')
        } else if (!changed) {
          message.warning('续签仍在后台进行，请稍后刷新')
        }
      }
    }, 3000)
  } catch (e: any) {
    message.error(e.response?.data?.detail || e.message || '续签失败')
  }
}

function openPanelModal() {
  showPanelModal.value = true
  showPanelForm.value = false
  panelCheckedKeys.value = []
  void loadMeta()
}

function openPanelCreate() {
  editingPanelId.value = null
  panelForm.value = { name: '', panel_url: '', api_key: '', verify_tls: true, enabled: true }
  showPanelForm.value = true
}

function openPanelEdit(panel: BaotaPanel) {
  editingPanelId.value = panel.id
  panelForm.value = {
    name: panel.name,
    panel_url: panel.panel_url,
    api_key: '',
    verify_tls: panel.verify_tls,
    enabled: panel.enabled,
  }
  showPanelForm.value = true
}

async function handleSavePanel() {
  const nameError = checkName(panelForm.value.name, '面板名称', 128)
  if (nameError) { message.warning(nameError); return }
  const urlError = checkPanelUrl(panelForm.value.panel_url)
  if (urlError) { message.warning(urlError); return }
  if (!editingPanelId.value) {
    const keyError = checkTokenValue(panelForm.value.api_key, 'API 密钥', 256)
    if (keyError) { message.warning(keyError); return }
  } else if (panelForm.value.api_key.trim()) {
    const keyError = checkTokenValue(panelForm.value.api_key, 'API 密钥', 256)
    if (keyError) { message.warning(keyError); return }
  }
  panelSaving.value = true
  try {
    if (editingPanelId.value) {
      const payload: BaotaPanelUpdate = {
        name: trimmed(panelForm.value.name),
        panel_url: trimmed(panelForm.value.panel_url),
        verify_tls: panelForm.value.verify_tls,
        enabled: panelForm.value.enabled,
      }
      if (panelForm.value.api_key.trim()) payload.api_key = trimmed(panelForm.value.api_key)
      await updateBaotaPanel(editingPanelId.value, payload)
    } else {
      await createBaotaPanel({
        name: trimmed(panelForm.value.name),
        panel_url: trimmed(panelForm.value.panel_url),
        api_key: trimmed(panelForm.value.api_key),
        verify_tls: panelForm.value.verify_tls,
        enabled: panelForm.value.enabled,
      })
    }
    message.success('保存成功')
    showPanelForm.value = false
    await loadMeta()
    await loadDomains(true)
  } catch (e: any) {
    message.error(e.response?.data?.detail || e.message || '保存失败')
  } finally {
    panelSaving.value = false
  }
}

async function handleBatchDeletePanels() {
  try {
    const resp = await batchDeleteBaotaPanels([...panelCheckedKeys.value])
    message.success(`已删除 ${resp.data.deleted} 个宝塔面板`)
    if (resp.data.missing.length) {
      message.warning(`${resp.data.missing.length} 项已不存在，已跳过`)
    }
    panelCheckedKeys.value = []
    await loadMeta()
    await loadDomains(true)
  } catch (e: any) {
    message.error(e.message || '删除失败')
  }
}

function handleDeletePanel(panel: BaotaPanel) {
  dialog.warning({
    title: '确认删除',
    content: `确定要删除宝塔面板 "${panel.name}" 吗？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await deleteBaotaPanel(panel.id)
        message.success('删除成功')
        panelCheckedKeys.value = panelCheckedKeys.value.filter(id => id !== panel.id)
        await loadMeta()
        await loadDomains(true)
      } catch (e: any) {
        message.error(e.message || '删除失败')
      }
    },
  })
}

async function handleTestPanel(panel: BaotaPanel) {
  testResult.value = null
  testingPanel.value = true
  showTestLogModal.value = true
  try {
    showTestResult(await fetchPanelTest(panel.id))
  } finally {
    testingPanel.value = false
  }
}

onMounted(async () => {
  if (!auth.user) {
    try { await auth.fetchMe() } catch (_e) { /* ignore */ }
  }
  loadMeta()
  loadDomains()
})

onUnmounted(() => {
  Object.keys(renewTimers).forEach((id) => stopRenewPolling(Number(id)))
})
</script>
