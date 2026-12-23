/**
 * Shared input validation helpers mirroring backend/app/schemas/validators.py.
 * Each check* returns null when valid, or a user-facing Chinese message.
 */
const CONTROL_RE = /[\x00-\x1f\x7f-\x9f]/
const INVISIBLE_RE = /[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]/
const WHITESPACE_RE = /\s/

const HOST_LABEL = '[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?'
const HOSTNAME_RE = new RegExp(`^(?:${HOST_LABEL})(?:\\.(?:${HOST_LABEL}))*$`)
export const DOMAIN_RE = /^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}$/
export const ENV_KEY_RE = /^[A-Za-z_][A-Za-z0-9_]*$/
const EMAIL_RE = /^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,}$/
const MOBILE_RE = /^1[3-9]\d{9}$/
const GITHUB_REPO_RE = /^https:\/\/github\.com\/([A-Za-z0-9_.-]+)\/([A-Za-z0-9_.-]+?)(?:\.git)?\/?$/
const REPO_PART_RE = /^[A-Za-z0-9_.-]+$/
const DINGTALK_SECRET_RE = /^SEC[0-9a-fA-F]{64}$/
export const VERSION_RE = /^[0-9A-Za-z][0-9A-Za-z._+~-]{0,63}$/
export const PACKAGE_RE = /^[A-Za-z0-9@][A-Za-z0-9@/._+:-]{0,127}$/
const IPV4_RE = /^(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$/
const AWS_REGION_RE = /^[a-z]{2}(?:-[a-z]+)+-\d+$/
const S3_BUCKET_LABEL_RE = /^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$/
const S3_PREFIX_RE = /^[A-Za-z0-9._/-]+$/

export function trimmed(value: unknown): string {
  return typeof value === 'string' ? value.trim() : ''
}

function hasControl(value: string): boolean {
  return CONTROL_RE.test(value) || INVISIBLE_RE.test(value)
}

function isIPv6(value: string): boolean {
  if (!value.includes(':')) return false
  try {
    const url = new URL(`http://[${value}]/`)
    return url.hostname === `[${value.toLowerCase()}]`
  } catch {
    return false
  }
}

function hostError(value: string, label: string): string | null {
  const host = trimmed(value)
  if (!host) return `${label}不能为空`
  if (host.length > 253) return `${label}长度不能超过253个字符`
  if (WHITESPACE_RE.test(host)) return `${label}不能包含空格、换行或制表符`
  if (hasControl(host)) return `${label}包含非法控制字符或不可见字符`
  if (/[/@?#%\[\]]/.test(host)) return `${label}格式不正确，不能包含协议、路径或参数`
  if (IPV4_RE.test(host) || isIPv6(host)) return null
  if (/^[0-9.]+$/.test(host)) return `${label}格式不正确，请输入有效的 IP 或域名`
  if (!HOSTNAME_RE.test(host)) return `${label}格式不正确，请输入有效的 IP 或域名`
  return null
}

export function checkName(
  value: string,
  label = '名称',
  maxLength = 128,
  required = true,
): string | null {
  const v = trimmed(value)
  if (!v) return required ? `${label}不能为空` : null
  if (v.length > maxLength) return `${label}长度不能超过${maxLength}个字符`
  if (hasControl(v)) return `${label}包含非法控制字符或不可见字符`
  return null
}

export function checkText(
  value: string,
  label = '文本',
  maxLength = 512,
  required = false,
): string | null {
  const v = trimmed(value)
  if (!v) return required ? `${label}不能为空` : null
  if (v.length > maxLength) return `${label}长度不能超过${maxLength}个字符`
  if (hasControl(v)) return `${label}包含非法控制字符或不可见字符`
  return null
}

export function checkUsername(value: string): string | null {
  const v = trimmed(value)
  if (!v) return '用户名不能为空'
  if (v.length > 64) return '用户名长度不能超过64个字符'
  if (WHITESPACE_RE.test(v)) return '用户名不能包含空格、换行或制表符'
  if (hasControl(v)) return '用户名包含非法控制字符或不可见字符'
  return null
}

export function checkHost(value: string, label = '主机地址'): string | null {
  return hostError(value, label)
}

export function checkMultiline(
  value: string,
  label = '内容',
  maxLength = 262144,
): string | null {
  if (value.length > maxLength) return `${label}长度不能超过${maxLength}个字符`
  if (/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/.test(value) || INVISIBLE_RE.test(value)) {
    return `${label}包含非法控制字符或不可见字符`
  }
  return null
}

export function checkSecretValue(
  value: string,
  label = '密钥值',
  maxLength = 65536,
): string | null {
  if (!value || !value.trim()) return `${label}不能为空`
  if (value.length > maxLength) return `${label}长度不能超过${maxLength}个字符`
  if (/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/.test(value) || INVISIBLE_RE.test(value)) {
    return `${label}包含非法控制字符或不可见字符`
  }
  return null
}

export function checkDomain(value: string, label = '域名'): string | null {
  const v = trimmed(value).toLowerCase()
  if (!v) return `${label}不能为空`
  if (v.length > 256) return `${label}长度不能超过256个字符`
  if (WHITESPACE_RE.test(v) || hasControl(v)) return `${label}不能包含空格、换行或非法字符`
  if (!DOMAIN_RE.test(v)) return `${label}格式不正确，示例：example.com`
  return null
}

export function checkDomainEntry(value: string): string | null {
  const v = trimmed(value)
  if (!v) return '域名不能为空'
  if (!v.includes(':')) return checkDomain(v)
  const idx = v.lastIndexOf(':')
  const domain = v.slice(0, idx).trim()
  const portPart = v.slice(idx + 1).trim()
  if (!/^\d+$/.test(portPart)) return '端口必须是数字'
  const port = Number(portPart)
  if (port < 1 || port > 65535) return '端口必须在 1-65535 之间'
  return checkDomain(domain)
}

export function checkEmail(value: string, maxLength = 254, label = '邮箱'): string | null {
  const v = trimmed(value)
  if (!v) return `${label}不能为空`
  if (v.length > maxLength) return `${label}长度不能超过${maxLength}个字符`
  if (WHITESPACE_RE.test(v) || hasControl(v)) return `${label}不能包含空格、换行或非法字符`
  if (!EMAIL_RE.test(v)) return `${label}格式不正确`
  const local = v.split('@')[0]
  if (local.startsWith('.') || local.endsWith('.') || local.includes('..')) {
    return `${label}格式不正确`
  }
  return null
}

function checkHttpUrl(
  value: string,
  label: string,
  maxLength: number,
  schemes: string[],
  allowUserinfo = false,
): string | null {
  const v = trimmed(value)
  if (!v) return `${label}不能为空`
  if (v.length > maxLength) return `${label}长度不能超过${maxLength}个字符`
  if (WHITESPACE_RE.test(v) || hasControl(v)) return `${label}不能包含空格、换行或非法字符`
  if (!schemes.some((scheme) => v.toLowerCase().startsWith(`${scheme}://`))) {
    return `${label}必须以 ${schemes.map((s) => `${s}://`).join(' / ')} 开头`
  }
  let url: URL
  try {
    url = new URL(v)
  } catch {
    return `${label}格式不正确`
  }
  if (!allowUserinfo && (url.username || url.password)) return `${label}不能包含用户名或密码`
  if (url.port) {
    const port = Number(url.port)
    if (!Number.isInteger(port) || port < 1 || port > 65535) return `${label}端口必须在 1-65535 之间`
  }
  const rawHost = url.hostname
  if (!rawHost) return `${label}格式不正确，缺少主机地址`
  const host = rawHost.startsWith('[') && rawHost.endsWith(']') ? rawHost.slice(1, -1) : rawHost
  return hostError(host, label)
}

export function checkUrl(value: string, label = 'URL', maxLength = 2048): string | null {
  return checkHttpUrl(value, label, maxLength, ['http', 'https'])
}

export function checkPanelUrl(value: string): string | null {
  const err = checkHttpUrl(value, '面板地址', 512, ['http', 'https'], false)
  if (err) return err
  try {
    const url = new URL(trimmed(value))
    if (url.search) return '面板地址不能包含查询参数'
    if (url.hash) return '面板地址不能包含 URL 片段'
  } catch {
    return '面板地址格式不正确'
  }
  return null
}

export function checkTokenValue(
  value: string,
  label = '标识',
  maxLength = 128,
): string | null {
  const v = trimmed(value)
  if (!v) return `${label}不能为空`
  if (v.length > maxLength) return `${label}长度不能超过${maxLength}个字符`
  if (WHITESPACE_RE.test(v)) return `${label}不能包含空格、换行或制表符`
  if (hasControl(v)) return `${label}包含非法控制字符或不可见字符`
  return null
}

function checkEndpoint(value: string, label: string): string | null {
  const v = trimmed(value)
  if (!v) return `${label}不能为空`
  if (v.length > 512) return `${label}长度不能超过512个字符`
  if (WHITESPACE_RE.test(v) || hasControl(v)) return `${label}不能包含空格、换行或不可见字符`
  if (/[/?#@]/.test(v)) return `${label}格式不正确，不能包含协议、路径或参数`
  const parsePort = (portStr: string): string | null => {
    if (!/^\d+$/.test(portStr)) return `${label}端口必须是数字`
    const port = Number(portStr)
    if (port < 1 || port > 65535) return `${label}端口必须在 1-65535 之间`
    return null
  }
  if (v.startsWith('[')) {
    const m = /^\[([^\]]+)\](?::([^:]*))?$/.exec(v)
    if (!m) return `${label}格式不正确，IPv6 端口格式为 [地址]:端口`
    if (!isIPv6(m[1])) return `${label}中的 IPv6 地址格式不正确`
    return m[2] !== undefined ? parsePort(m[2]) : null
  }
  if ((v.match(/:/g) || []).length >= 2) {
    return isIPv6(v) ? null : `${label}格式不正确，IPv6 带端口请写成 [地址]:端口`
  }
  if (v.includes(':')) {
    const idx = v.lastIndexOf(':')
    const hostPart = v.slice(0, idx)
    const portPart = v.slice(idx + 1)
    if (!hostPart) return `${label}格式不正确，缺少主机地址`
    return hostError(hostPart, label) || parsePort(portPart)
  }
  return hostError(v, label)
}

export function checkMonitorTarget(value: string, monitorType: string): string | null {
  const v = trimmed(value)
  if (!v) return '目标地址不能为空'
  if (v.length > 512) return '目标地址长度不能超过512个字符'
  if (monitorType === 'http') {
    return checkHttpUrl(v, '目标地址', 512, ['http', 'https'], false)
  }
  if (monitorType === 'tcp') return checkEndpoint(v, '目标地址')
  return '监控类型只能是 http 或 tcp'
}

export function checkStatusCodes(value: string): string | null {
  const v = trimmed(value)
  if (!v) return '期望状态码不能为空'
  if (v.length > 64) return '期望状态码长度不能超过64个字符'
  if (hasControl(v)) return '期望状态码包含非法控制字符或不可见字符'
  for (const raw of v.split(',')) {
    const part = raw.trim()
    if (!/^\d{3}$/.test(part)) return '期望状态码格式不正确，应为逗号分隔的 100-599，如 200,301'
    const code = Number(part)
    if (code < 100 || code > 599) return `期望状态码中的 ${code} 必须在 100-599 之间`
  }
  return null
}

export function checkEnvKey(value: string, label = '环境变量名'): string | null {
  const v = trimmed(value)
  if (!v) return `${label}不能为空`
  if (v.length > 128) return `${label}长度不能超过128个字符`
  if (WHITESPACE_RE.test(v)) return `${label}不能包含空格、换行或制表符`
  if (hasControl(v)) return `${label}包含非法控制字符或不可见字符`
  if (!ENV_KEY_RE.test(v)) return `${label}只能包含字母、数字和下划线，且不能以数字开头`
  return null
}

export function checkRepoUrl(value: string, label = '仓库地址'): string | null {
  const v = trimmed(value)
  if (!v) return `${label}不能为空`
  if (v.length > 512) return `${label}长度不能超过512个字符`
  if (WHITESPACE_RE.test(v) || hasControl(v)) return `${label}不能包含空格、换行或非法字符`
  const m = GITHUB_REPO_RE.exec(v)
  if (!m) return `${label}格式不正确，示例：https://github.com/owner/repo`
  for (const [part, partLabel] of [[m[1], '仓库所有者'], [m[2], '仓库名称']] as const) {
    if (part === '.' || part === '..' || !REPO_PART_RE.test(part) || part.length > 128) {
      return `${label}格式不正确，${partLabel}包含非法字符`
    }
  }
  return null
}

export function checkRecipientAddress(channel: string, value: string): string | null {
  if (channel === 'dingtalk') {
    const v = trimmed(value)
    if (!MOBILE_RE.test(v)) return '钉钉手机号格式不正确，请输入 11 位手机号'
    return null
  }
  return checkEmail(value, 128, '邮箱地址')
}

export function checkDingTalkWebhook(value: string): string | null {
  const urlError = checkHttpUrl(value, '钉钉 Webhook 地址', 512, ['https'], false)
  if (urlError) return urlError
  let url: URL
  try {
    url = new URL(trimmed(value))
  } catch {
    return '钉钉 Webhook 地址格式不正确'
  }
  if (url.hostname.toLowerCase() !== 'oapi.dingtalk.com') {
    return '钉钉 Webhook 地址域名必须是 oapi.dingtalk.com'
  }
  if (url.pathname !== '/robot/send') return '钉钉 Webhook 地址路径必须为 /robot/send'
  if (!url.searchParams.get('access_token')?.trim()) return '钉钉 Webhook 地址缺少 access_token 参数'
  return null
}

export function checkDingTalkSecret(value: string): string | null {
  const v = trimmed(value)
  if (!v) return null
  if (!DINGTALK_SECRET_RE.test(v)) {
    return '加签密钥格式不正确，应为 SEC 开头的 64 位十六进制字符串'
  }
  return null
}

export function checkVersion(value: string): string | null {
  const v = trimmed(value)
  if (!v) return '版本号不能为空'
  if (!VERSION_RE.test(v)) {
    return '版本号格式不正确，只能包含字母、数字和 . _ + ~ -，且以字母或数字开头'
  }
  return null
}

export function checkPackageName(value: string): string | null {
  const v = trimmed(value)
  if (!v) return null
  if (!PACKAGE_RE.test(v)) return '包名格式不正确'
  return null
}

export function checkDigits6(value: string, label = '验证码'): string | null {
  const v = trimmed(value)
  if (!/^\d{6}$/.test(v)) return `${label}必须是6位数字`
  return null
}

export function checkRecoveryCode(value: string): string | null {
  const v = trimmed(value).toUpperCase()
  if (!/^[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{2}$/.test(v)) {
    return '备用码格式不正确，示例：ABCD-EFGH-IJ'
  }
  return null
}

export function checkNewPassword(value: string): string | null {
  if (!value || !value.trim()) return '新密码不能全为空白'
  if (value.length < 6) return '新密码至少6位'
  const bytes = new TextEncoder().encode(value).length
  if (bytes > 72) return '新密码长度不能超过72字节'
  return null
}

export function checkAwsRegion(value: string, label = 'AWS 区域'): string | null {
  const v = trimmed(value).toLowerCase()
  if (!v) return `${label}不能为空`
  if (v.length > 32) return `${label}长度不能超过32个字符`
  if (WHITESPACE_RE.test(v) || hasControl(v)) return `${label}不能包含空格或非法字符`
  if (!AWS_REGION_RE.test(v)) return `${label}格式不正确，示例：ap-southeast-1`
  return null
}

export function checkS3Bucket(value: string, label = 'S3 桶名'): string | null {
  const v = trimmed(value)
  if (!v) return `${label}不能为空`
  if (v.length < 3 || v.length > 63) return `${label}长度必须在 3-63 个字符之间`
  if (WHITESPACE_RE.test(v) || hasControl(v) || !/^[a-z0-9.-]+$/.test(v)) {
    return `${label}只能包含小写字母、数字、点和短横线`
  }
  if (v.startsWith('.') || v.startsWith('-') || v.endsWith('.') || v.endsWith('-') || v.includes('..')) {
    return `${label}不能以点或短横线开头/结尾，也不能包含连续的点`
  }
  if (v.split('.').some((part) => !S3_BUCKET_LABEL_RE.test(part))) {
    return `${label}格式不正确，每段必须以字母或数字开头和结尾`
  }
  if (/^\d+\.\d+\.\d+\.\d+$/.test(v)) return `${label}不能是 IP 地址格式`
  return null
}

export function checkS3Prefix(value: string, label = 'S3 前缀', maxLength = 256): string | null {
  const v = trimmed(value).replace(/^\/+|\/+$/g, '')
  if (!v) return null
  if (v.length > maxLength) return `${label}长度不能超过${maxLength}个字符`
  if (WHITESPACE_RE.test(v) || hasControl(v) || !S3_PREFIX_RE.test(v)) {
    return `${label}只能包含字母、数字和 / _ . -`
  }
  if (v.includes('..') || v.includes('//') || v.includes('\\')) {
    return `${label}不能包含 ..、// 或反斜杠`
  }
  return null
}

export function checkIpAddress(value: string, label = 'IP 地址'): string | null {
  const v = trimmed(value)
  if (!v) return `${label}不能为空`
  if (WHITESPACE_RE.test(v) || hasControl(v)) return `${label}格式不正确，请输入单个 IPv4/IPv6 地址`
  if (IPV4_RE.test(v)) return null
  if (!v.includes('%') && v.includes(':') && isIPv6(v)) return null
  return `${label}格式不正确，请输入单个 IPv4/IPv6 地址`
}

export function buildAwsCredentialValue(form: {
  access_key_id: string
  secret_access_key: string
  region?: string
  session_token?: string
}): string {
  const region = trimmed(form.region || '')
  const sessionToken = trimmed(form.session_token || '')
  return JSON.stringify({
    access_key_id: trimmed(form.access_key_id),
    secret_access_key: trimmed(form.secret_access_key),
    ...(region ? { region } : {}),
    ...(sessionToken ? { session_token: sessionToken } : {}),
  })
}
