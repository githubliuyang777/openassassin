<template>
  <div>
    <n-space justify="space-between" align="center" style="margin-bottom: 12px">
      <n-space align="center" :size="8">
        <n-h3 style="margin: 0">ALB 访问日志</n-h3>
        <n-text depth="3" style="font-size: 12px">日志 / ALB 访问日志</n-text>
      </n-space>
      <n-button v-if="isAdmin" @click="openSourceModal">日志源管理</n-button>
    </n-space>

    <div v-if="sources.length > 0" class="filter-sticky">
      <n-card size="small" style="margin-bottom: 12px">
        <n-grid :cols="24" :x-gap="12" :y-gap="8">
          <n-grid-item :span="6">
            <n-form-item label="日志源" style="margin-bottom: 0">
              <n-select
                v-model:value="sourceId"
                :options="sourceOptions"
                :loading="sourcesLoading"
                placeholder="选择 ALB 日志源"
                style="width: 100%"
              />
            </n-form-item>
          </n-grid-item>
          <n-grid-item :span="10">
            <n-form-item label="时间范围（UTC 日志，界面按本地时间显示，最多 7 天）" style="margin-bottom: 0">
              <n-date-picker
                v-model:value="range"
                type="datetimerange"
                :shortcuts="rangeShortcuts"
                clearable
                style="width: 100%"
              />
            </n-form-item>
          </n-grid-item>
          <n-grid-item :span="8">
            <n-form-item label="IP 筛选（精确匹配，可留空）" style="margin-bottom: 0">
              <n-input
                v-model:value="ipFilter"
                placeholder="如 203.0.113.10 或 2001:db8::1"
                clearable
                @keyup.enter="handleQuery"
              />
            </n-form-item>
          </n-grid-item>
        </n-grid>
        <div class="filter-actions">
          <n-text v-if="appliedText" depth="3" style="font-size: 12px">{{ appliedText }}</n-text>
          <n-text v-else depth="3" style="font-size: 12px">选择条件后点击查询（单次最多 7 天）</n-text>
          <n-space>
            <n-button size="small" :disabled="loading" @click="handleReset">重置</n-button>
            <n-button size="small" type="primary" :loading="loading" @click="handleQuery">查询</n-button>
            <n-button size="small" :loading="exporting" @click="handleExport()">导出 CSV</n-button>
          </n-space>
        </div>
      </n-card>
    </div>

    <n-empty
      v-if="!sourcesLoading && sources.length === 0"
      description="尚未配置 ALB 日志源"
      style="margin: 40px 0"
    >
      <template #extra>
        <n-button v-if="isAdmin" type="primary" @click="openSourceModal">配置日志源</n-button>
      </template>
    </n-empty>

    <template v-else>
      <n-alert v-if="summary?.truncated" type="warning" style="margin-bottom: 12px" title="结果可能不完整">
        {{ truncationText }}
      </n-alert>

      <n-grid v-if="summary" :cols="5" :x-gap="12" :y-gap="12" style="margin-bottom: 12px">
        <n-grid-item>
          <n-card size="small"><n-statistic label="独立 IP" :value="formatNumber(ipPagination.itemCount)" /></n-card>
        </n-grid-item>
        <n-grid-item>
          <n-card size="small"><n-statistic label="匹配请求" :value="formatNumber(summary.matched_requests)" /></n-card>
        </n-grid-item>
        <n-grid-item>
          <n-card size="small"><n-statistic label="扫描对象" :value="formatNumber(summary.scanned_objects)" /></n-card>
        </n-grid-item>
        <n-grid-item>
          <n-card size="small"><n-statistic label="扫描行数" :value="formatNumber(summary.scanned_lines)" /></n-card>
        </n-grid-item>
        <n-grid-item>
          <n-card size="small"><n-statistic label="跳过异常行" :value="formatNumber(summary.skipped_lines)" /></n-card>
        </n-grid-item>
      </n-grid>

      <n-empty
        v-if="!summary && !loading && !sourcesLoading"
        description="设置筛选条件后点击「查询」查看 ALB 访问日志"
        style="margin: 40px 0"
      />

      <n-data-table
        v-if="summary || loading"
        remote
        :columns="ipColumns"
        :data="ips"
        :loading="loading"
        :pagination="ipPagination"
        :row-props="ipRowProps"
        :row-key="(r: AlbLogIpItem) => r.ip"
        size="small"
        @update:page="handleIpPageChange"
        @update:page-size="handleIpPageSizeChange"
      />
    </template>

    <n-drawer v-model:show="showUris" :width="860">
      <n-drawer-content :title="`IP ${uriIp} 的 URI 访问明细`" closable>
        <n-space justify="space-between" align="center" :wrap="true" style="margin-bottom: 12px">
          <n-text depth="3">按 URI 聚合，按请求数降序</n-text>
          <n-space>
            <n-button size="small" @click="copyUriIp">复制 IP</n-button>
            <n-button size="small" @click="filterByUriIp">仅看此 IP</n-button>
            <n-button size="small" :loading="exporting" @click="handleExport(uriIp)">导出该 IP 明细 CSV</n-button>
          </n-space>
        </n-space>
        <n-data-table
          remote
          :columns="uriColumns"
          :data="uriItems"
          :loading="uriLoading"
          :pagination="uriPagination"
          :row-key="(r: AlbLogUriItem) => `${r.method}-${r.uri}`"
          size="small"
          @update:page="handleUriPageChange"
        />
      </n-drawer-content>
    </n-drawer>

    <n-modal v-model:show="showSourceModal" preset="card" title="ALB 日志源管理" style="width: 820px">
      <n-space justify="space-between" align="center" style="margin-bottom: 12px">
        <n-text depth="3">仅保存桶配置并引用 AWS 凭证，不保存密钥或日志内容</n-text>
        <n-button size="small" type="primary" @click="openSourceCreate">添加日志源</n-button>
      </n-space>
      <n-data-table
        :columns="sourceColumns"
        :data="sources"
        :loading="sourcesLoading"
        :row-key="(r: AlbLogSource) => r.id"
        size="small"
        :pagination="false"
      />

      <template v-if="showSourceForm">
        <n-divider />
        <n-form ref="sourceFormRef" :model="sourceForm" :rules="sourceRules" label-placement="top">
          <n-grid :cols="2" :x-gap="16">
            <n-grid-item>
              <n-form-item path="name" label="名称">
                <n-input v-model:value="sourceForm.name" placeholder="如: 生产环境 ALB" />
              </n-form-item>
            </n-grid-item>
            <n-grid-item>
              <n-form-item path="credential_id" label="AWS 凭证">
                <n-select
                  v-model:value="sourceForm.credential_id"
                  :options="awsCredentialOptions"
                  placeholder="选择 AWS 凭证"
                  filterable
                  style="width: 100%"
                />
              </n-form-item>
            </n-grid-item>
          </n-grid>
          <n-alert v-if="awsCredentials.length === 0" type="info" style="margin-bottom: 12px">
            暂无 AWS 凭证，请先到
            <router-link to="/credentials" @click="showSourceModal = false">密钥管理</router-link>
            创建类型为“AWS 凭证”的密钥（填写 Access Key ID / Secret Access Key）。
          </n-alert>
          <n-grid :cols="2" :x-gap="16">
            <n-grid-item>
              <n-form-item path="region" label="S3 桶区域">
                <n-select
                  v-model:value="sourceForm.region"
                  :options="regionOptions"
                  placeholder="选择 S3 区域"
                  filterable
                  tag
                  style="width: 100%"
                />
              </n-form-item>
            </n-grid-item>
            <n-grid-item>
              <n-form-item path="bucket" label="S3 桶名">
                <n-input v-model:value="sourceForm.bucket" placeholder="如: my-alb-access-logs" />
              </n-form-item>
            </n-grid-item>
          </n-grid>
          <n-form-item path="prefix" label="对象前缀（可选）">
            <n-input
              v-model:value="sourceForm.prefix"
              placeholder="推荐填写到账号/区域目录，如: AWSLogs/123456789012/elasticloadbalancing/ap-southeast-1/"
            />
          </n-form-item>
          <n-space justify="end">
            <n-button @click="showSourceForm = false">取消</n-button>
            <n-button type="primary" :loading="sourceSaving" @click="handleSaveSource">保存日志源</n-button>
          </n-space>
        </n-form>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, h, onMounted, reactive, ref } from 'vue'
import {
  NAlert, NButton, NCard, NDataTable, NDatePicker,
  NDivider, NDrawer, NDrawerContent, NEmpty, NForm, NFormItem, NGrid, NGridItem,
  NH3, NInput, NModal, NSelect, NSpace, NStatistic, NText, useDialog, useMessage,
} from 'naive-ui'
import type { DataTableColumn } from 'naive-ui'
import {
  createAlbLogSource, deleteAlbLogSource, exportAlbLogCsv, fetchAlbLogIpUris,
  fetchAlbLogIps, fetchAlbLogRegions, fetchAlbLogSources, testAlbLogSource, updateAlbLogSource,
} from '@/api/alb-logs'
import type {
  AlbLogExportPayload, AlbLogIpItem, AlbLogIpListResponse, AlbLogQueryParams,
  AlbLogSource, AlbLogSummary, AlbLogUriItem,
} from '@/api/alb-logs'
import { fetchCredentials } from '@/api/credentials'
import type { Credential } from '@/api/credentials'
import { useAuthStore } from '@/stores/auth'
import {
  checkAwsRegion, checkIpAddress, checkName, checkS3Bucket, checkS3Prefix, trimmed,
} from '@/utils/validation'

const message = useMessage()
const dialog = useDialog()
const auth = useAuthStore()
const isAdmin = computed(() => auth.user?.role === 'admin')

const sources = ref<AlbLogSource[]>([])
const sourcesLoading = ref(false)
const awsCredentials = ref<Credential[]>([])
const regions = ref<string[]>([])
const sourceId = ref<number | null>(null)
const now = Date.now()
const range = ref<[number, number] | null>([now - 24 * 3600 * 1000, now])
const ipFilter = ref('')
const loading = ref(false)
const exporting = ref(false)
const testingId = ref<number | null>(null)
const summary = ref<AlbLogSummary | null>(null)
const ips = ref<AlbLogIpItem[]>([])
const activeQuery = ref<AlbLogQueryParams | null>(null)

const rangeShortcuts: Record<string, () => [number, number]> = {
  '最近 1 小时': () => [Date.now() - 3600 * 1000, Date.now()],
  '最近 6 小时': () => [Date.now() - 6 * 3600 * 1000, Date.now()],
  '最近 24 小时': () => [Date.now() - 24 * 3600 * 1000, Date.now()],
  '最近 3 天': () => [Date.now() - 3 * 24 * 3600 * 1000, Date.now()],
  '最近 7 天': () => [Date.now() - 7 * 24 * 3600 * 1000, Date.now()],
}

const ipPagination = reactive({
  page: 1,
  pageSize: 20,
  itemCount: 0,
  showSizePicker: true,
  pageSizes: [20, 50, 100],
})

const sourceOptions = computed(() =>
  sources.value.map((source) => ({
    label: `${source.name}（${source.bucket} / ${source.region}）`,
    value: source.id,
  }))
)

const awsCredentialOptions = computed(() =>
  awsCredentials.value.map((cred) => ({ label: cred.name, value: cred.id }))
)
const regionOptions = computed(() => {
  const values = [...regions.value]
  if (sourceForm.value.region && !values.includes(sourceForm.value.region)) {
    values.unshift(sourceForm.value.region)
  }
  return values.map((region) => ({ label: region, value: region }))
})

const REASON_LABELS: Record<string, string> = {
  listed_keys: '列举对象数量超限',
  objects: '日志对象数量超限',
  compressed_bytes: '日志文件总大小超限',
  decompressed_bytes: '解压后总大小超限',
  lines: '扫描行数超限',
  matched_rows: '匹配请求数量超限',
  result_limit: '聚合结果数量超限',
  decompress_error: '部分日志文件解压失败',
}

const truncationText = computed(() => {
  if (!summary.value?.truncated) return ''
  const reasons = summary.value.truncation_reasons
    .map((reason) => REASON_LABELS[reason] || reason)
    .join('、')
  return `由于${reasons || '数据量限制'}，当前结果可能不完整，请缩小时间范围、细化 S3 前缀或按 IP 筛选。`
})

const appliedText = computed(() => {
  const query = activeQuery.value
  if (!query) return ''
  const source = sources.value.find((item) => item.id === query.source_id)
  const format = (value: string) => new Date(value).toLocaleString('zh-CN', {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
  })
  return `已应用：${source?.name || `#${query.source_id}`} · ${format(query.start)} ~ ${format(query.end)} · IP：${query.ip || '全部'}`
})

function formatNumber(value: number): string {
  return Number(value || 0).toLocaleString('zh-CN')
}

function formatBytes(value: number): string {
  const size = Number(value || 0)
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  if (size < 1024 * 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`
  return `${(size / 1024 / 1024 / 1024).toFixed(2)} GB`
}

function formatTime(value: string | null): string {
  if (!value) return '-'
  return new Date(value).toLocaleString('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
  })
}

function buildQuery(): AlbLogQueryParams | null {
  if (sourceId.value === null) {
    message.warning('请先配置并选择 ALB 日志源')
    return null
  }
  if (!range.value || range.value.length !== 2) {
    message.warning('请选择查询时间范围')
    return null
  }
  const [startMs, endMs] = range.value
  if (startMs >= endMs) {
    message.warning('结束时间必须晚于开始时间')
    return null
  }
  if (endMs - startMs > 7 * 24 * 3600 * 1000) {
    message.warning('查询时间范围不能超过 7 天')
    return null
  }
  const ip = trimmed(ipFilter.value)
  if (ip) {
    const error = checkIpAddress(ip)
    if (error) {
      message.warning(error)
      return null
    }
  }
  return {
    source_id: sourceId.value,
    start: new Date(startMs).toISOString(),
    end: new Date(endMs).toISOString(),
    ...(ip ? { ip } : {}),
  }
}

async function fetchIps(page: number) {
  if (!activeQuery.value) return
  loading.value = true
  try {
    const resp = await fetchAlbLogIps({
      ...activeQuery.value,
      page,
      page_size: ipPagination.pageSize,
    })
    const data: AlbLogIpListResponse = resp.data
    ips.value = data.items
    summary.value = data.summary
    ipPagination.page = data.page
    ipPagination.itemCount = data.total
  } catch (e: any) {
    message.error(e.message || '查询失败')
  } finally {
    loading.value = false
  }
}

async function handleQuery() {
  const query = buildQuery()
  if (!query) return
  activeQuery.value = query
  ipPagination.page = 1
  await fetchIps(1)
}

function handleReset() {
  const current = Date.now()
  range.value = [current - 24 * 3600 * 1000, current]
  ipFilter.value = ''
  activeQuery.value = null
  summary.value = null
  ips.value = []
  ipPagination.page = 1
  ipPagination.itemCount = 0
  showUris.value = false
  uriItems.value = []
  uriPagination.page = 1
  uriPagination.itemCount = 0
}

function ipRowProps(row: AlbLogIpItem) {
  return {
    style: 'cursor: pointer;',
    onClick: (event: MouseEvent) => {
      const target = event.target as HTMLElement | null
      if (target?.closest('button, a')) return
      openUris(row)
    },
  }
}

function handleIpPageChange(page: number) {
  ipPagination.page = page
  void fetchIps(page)
}

function handleIpPageSizeChange(pageSize: number) {
  ipPagination.pageSize = pageSize
  ipPagination.page = 1
  void fetchIps(1)
}

// ── URI detail drawer ────────────────────────────────────────────────────────

const showUris = ref(false)
const uriIp = ref('')
const uriItems = ref<AlbLogUriItem[]>([])
const uriLoading = ref(false)
const uriPagination = reactive({ page: 1, pageSize: 20, itemCount: 0 })

async function fetchUris(page: number) {
  if (!activeQuery.value || !uriIp.value) return
  uriLoading.value = true
  try {
    const resp = await fetchAlbLogIpUris({
      ...activeQuery.value,
      ip: uriIp.value,
      page,
      page_size: uriPagination.pageSize,
    })
    uriItems.value = resp.data.items
    uriPagination.page = resp.data.page
    uriPagination.itemCount = resp.data.total
  } catch (e: any) {
    message.error(e.message || '加载 URI 明细失败')
  } finally {
    uriLoading.value = false
  }
}

function openUris(row: AlbLogIpItem) {
  if (!activeQuery.value) return
  uriIp.value = row.ip
  uriPagination.page = 1
  showUris.value = true
  void fetchUris(1)
}

function handleUriPageChange(page: number) {
  uriPagination.page = page
  void fetchUris(page)
}

async function copyUriIp() {
  try {
    await navigator.clipboard.writeText(uriIp.value)
    message.success('IP 已复制')
  } catch (_e) {
    message.warning('复制失败，请手动复制')
  }
}

function filterByUriIp() {
  if (!uriIp.value) return
  ipFilter.value = uriIp.value
  showUris.value = false
  void handleQuery()
}

const ipColumns: DataTableColumn<AlbLogIpItem>[] = [
  { title: 'IP', key: 'ip', width: 150, ellipsis: { tooltip: true } },
  { title: '归属地', key: 'ip_location', width: 150, ellipsis: { tooltip: true }, render: (r) => r.ip_location || '-' },
  { title: '请求数', key: 'requests', width: 90, render: (r) => formatNumber(r.requests) },
  { title: '独立 URI', key: 'distinct_uris', width: 90, render: (r) => formatNumber(r.distinct_uris) },
  { title: '4xx', key: 'status_4xx', width: 70, render: (r) => r.status_4xx || '-' },
  { title: '5xx', key: 'status_5xx', width: 70, render: (r) => r.status_5xx || '-' },
  { title: '发送字节', key: 'bytes_sent', width: 105, render: (r) => formatBytes(r.bytes_sent) },
  { title: '首次访问', key: 'first_seen', width: 165, render: (r) => formatTime(r.first_seen) },
  { title: '最后访问', key: 'last_seen', width: 165, render: (r) => formatTime(r.last_seen) },
  {
    title: '操作', key: 'actions', width: 110,
    render: (row) => h(
      NButton,
      { size: 'small', type: 'primary', ghost: true, onClick: () => openUris(row) },
      () => '查看 URI'
    ),
  },
]

const uriColumns: DataTableColumn<AlbLogUriItem>[] = [
  { title: '方法', key: 'method', width: 75, render: (r) => r.method || '-' },
  { title: 'URI', key: 'uri', ellipsis: { tooltip: true } },
  { title: '请求数', key: 'requests', width: 85, render: (r) => formatNumber(r.requests) },
  { title: '4xx', key: 'status_4xx', width: 65, render: (r) => r.status_4xx || '-' },
  { title: '5xx', key: 'status_5xx', width: 65, render: (r) => r.status_5xx || '-' },
  { title: '发送字节', key: 'bytes_sent', width: 100, render: (r) => formatBytes(r.bytes_sent) },
  { title: '最后访问', key: 'last_seen', width: 160, render: (r) => formatTime(r.last_seen) },
]

async function handleExport(ipOverride?: string) {
  let base: AlbLogQueryParams | null
  if (ipOverride) {
    base = activeQuery.value
    if (!base) {
      message.warning('请先查询日志')
      return
    }
  } else {
    base = buildQuery()
    if (!base) return
  }
  const ip = ipOverride || base.ip
  const payload: AlbLogExportPayload = {
    source_id: base.source_id,
    start: base.start,
    end: base.end,
    ...(ip ? { ip } : {}),
  }
  exporting.value = true
  try {
    const resp = await exportAlbLogCsv(payload)
    const blob = resp.data instanceof Blob ? resp.data : new Blob([resp.data as BlobPart])
    let filename = `alb-logs-${(ip || 'all').replace(/:/g, '-')}.csv`
    const disposition = String((resp.headers as Record<string, string> | undefined)?.['content-disposition'] || '')
    const match = /filename="?([^";]+)"?/i.exec(disposition)
    if (match?.[1]) filename = match[1]
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    link.click()
    URL.revokeObjectURL(url)
    message.success('导出成功')
  } catch (e: any) {
    message.error(e.message || '导出失败')
  } finally {
    exporting.value = false
  }
}

// ── Source management ────────────────────────────────────────────────────────

const showSourceModal = ref(false)
const showSourceForm = ref(false)
const sourceSaving = ref(false)
const sourceFormRef = ref()
const sourceForm = ref({
  id: null as number | null,
  name: '',
  credential_id: null as number | null,
  region: '',
  bucket: '',
  prefix: '',
})

const sourceRules = {
  name: [
    {
      validator: (_rule: unknown, value: string) => {
        const msg = checkName(value, '日志源名称', 128)
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
  credential_id: [
    {
      validator: () => {
        if (!sourceForm.value.credential_id) return new Error('请选择 AWS 凭证')
        return true
      },
      trigger: ['change', 'blur'],
    },
  ],
  region: [
    {
      validator: (_rule: unknown, value: string) => {
        const msg = checkAwsRegion(value || '', 'S3 区域')
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur', 'change'],
    },
  ],
  bucket: [
    {
      validator: (_rule: unknown, value: string) => {
        const msg = checkS3Bucket(value || '', 'S3 桶名')
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
  prefix: [
    {
      validator: (_rule: unknown, value: string) => {
        const msg = checkS3Prefix(value || '', 'S3 前缀')
        return msg ? new Error(msg) : true
      },
      trigger: ['input', 'blur'],
    },
  ],
}

const sourceColumns: DataTableColumn<AlbLogSource>[] = [
  { title: '名称', key: 'name', width: 120, ellipsis: { tooltip: true } },
  { title: 'S3 桶', key: 'bucket', width: 150, ellipsis: { tooltip: true } },
  { title: '区域', key: 'region', width: 120 },
  { title: '前缀', key: 'prefix', width: 170, ellipsis: { tooltip: true }, render: (r) => r.prefix || '-' },
  { title: 'AWS 凭证', key: 'credential_name', width: 110, render: (r) => r.credential_name || '-' },
  {
    title: '操作', key: 'actions', width: 190,
    render: (row) => h(NSpace, { size: 'small' }, () => [
      h(
        NButton,
        {
          size: 'tiny', quaternary: true, loading: testingId.value === row.id,
          onClick: () => handleTestSource(row),
        },
        () => '测试'
      ),
      h(NButton, { size: 'tiny', quaternary: true, onClick: () => openSourceEdit(row) }, () => '编辑'),
      h(
        NButton,
        { size: 'tiny', quaternary: true, type: 'error', onClick: () => handleDeleteSource(row) },
        () => '删除'
      ),
    ]),
  },
]

async function loadSources() {
  sourcesLoading.value = true
  try {
    const resp = await fetchAlbLogSources()
    sources.value = resp.data
    if (sourceId.value === null || !sources.value.some((source) => source.id === sourceId.value)) {
      sourceId.value = sources.value[0]?.id ?? null
    }
  } catch (e: any) {
    message.error(e.message || '加载日志源失败')
  } finally {
    sourcesLoading.value = false
  }
}

async function loadAwsCredentials() {
  try {
    awsCredentials.value = (await fetchCredentials()).data.filter((cred) => cred.type === 'aws')
  } catch (_e) {
    awsCredentials.value = []
  }
}

async function loadRegions() {
  try {
    regions.value = (await fetchAlbLogRegions()).data.regions || []
  } catch (_e) {
    regions.value = []
  }
  if (regions.value.length === 0) regions.value = ['ap-southeast-1', 'us-east-1', 'eu-west-1']
}

function openSourceModal() {
  showSourceModal.value = true
  showSourceForm.value = false
  void Promise.all([loadSources(), loadAwsCredentials(), loadRegions()])
}

function openSourceCreate() {
  sourceForm.value = {
    id: null,
    name: '',
    credential_id: awsCredentials.value[0]?.id ?? null,
    region: regions.value[0] || 'ap-southeast-1',
    bucket: '',
    prefix: '',
  }
  showSourceForm.value = true
}

function openSourceEdit(row: AlbLogSource) {
  sourceForm.value = {
    id: row.id,
    name: row.name,
    credential_id: row.credential_id,
    region: row.region,
    bucket: row.bucket,
    prefix: row.prefix || '',
  }
  showSourceForm.value = true
}

async function handleSaveSource() {
  const valid = await sourceFormRef.value?.validate().catch(() => false)
  if (!valid) return
  sourceSaving.value = true
  try {
    const payload = {
      name: trimmed(sourceForm.value.name),
      credential_id: sourceForm.value.credential_id!,
      region: trimmed(sourceForm.value.region).toLowerCase(),
      bucket: trimmed(sourceForm.value.bucket),
      prefix: trimmed(sourceForm.value.prefix),
    }
    if (sourceForm.value.id) {
      await updateAlbLogSource(sourceForm.value.id, payload)
    } else {
      const resp = await createAlbLogSource(payload)
      sourceId.value = resp.data.id
    }
    message.success('日志源保存成功')
    showSourceForm.value = false
    await loadSources()
  } catch (e: any) {
    message.error(e.message || '保存失败')
  } finally {
    sourceSaving.value = false
  }
}

function handleDeleteSource(row: AlbLogSource) {
  dialog.warning({
    title: '确认删除',
    content: `确定要删除日志源“${row.name}”吗？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await deleteAlbLogSource(row.id)
        message.success('删除成功')
        if (sourceId.value === row.id) {
          sourceId.value = null
          activeQuery.value = null
          summary.value = null
          ips.value = []
        }
        await loadSources()
      } catch (e: any) {
        message.error(e.message || '删除失败')
      }
    },
  })
}

async function handleTestSource(row: AlbLogSource) {
  testingId.value = row.id
  try {
    const resp = await testAlbLogSource(row.id)
    message.success(resp.data.message || '连接成功')
  } catch (e: any) {
    message.error(e.message || '连接测试失败')
  } finally {
    testingId.value = null
  }
}

onMounted(async () => {
  if (!auth.user) {
    try {
      await auth.fetchMe()
    } catch (_e) {
      /* 401 由 API 拦截器处理 */
    }
  }
  await Promise.all([loadSources(), loadAwsCredentials(), loadRegions()])
})
</script>

<style scoped>
.filter-sticky {
  position: sticky;
  top: 0;
  z-index: 20;
  padding-top: 2px;
}

.filter-actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: 10px;
}

@media (max-width: 900px) {
  .filter-actions {
    justify-content: flex-start;
  }
}
</style>
