import { describe, expect, it } from 'vitest'
import {
  buildAwsCredentialValue,
  checkAwsRegion,
  checkDingTalkSecret,
  checkDingTalkWebhook,
  checkDigits6,
  checkDomain,
  checkDomainEntry,
  checkEmail,
  checkEnvKey,
  checkHost,
  checkIpAddress,
  checkMonitorTarget,
  checkMultiline,
  checkName,
  checkNewPassword,
  checkPackageName,
  checkPanelUrl,
  checkRecipientAddress,
  checkRecoveryCode,
  checkRepoUrl,
  checkS3Bucket,
  checkS3Prefix,
  checkSecretValue,
  checkStatusCodes,
  checkText,
  checkTokenValue,
  checkUsername,
  checkVersion,
  trimmed,
} from '@/utils/validation'

describe('input validation helpers', () => {
  it('normalizes outer whitespace and rejects control chars in names', () => {
    expect(trimmed('  abc  ')).toBe('abc')
    expect(checkName('  生产 Web  ', '名称', 128)).toBeNull()
    expect(checkName('   ', '名称')).toBe('名称不能为空')
    expect(checkName('a\nb', '名称')).toContain('控制字符')
    expect(checkName('a\u200bb', '名称')).toContain('不可见字符')
    expect(checkName('x'.repeat(129), '名称')).toContain('128')
    expect(checkName('', '分组', 64, false)).toBeNull()
    expect(checkText('a\nb', '描述')).toContain('控制字符')
  })

  it('validates site monitor targets', () => {
    expect(checkMonitorTarget('  https://example.com/a?x=1  ', 'http')).toBeNull()
    expect(checkMonitorTarget('http://1.2.3.4:8080/health', 'http')).toBeNull()
    expect(checkMonitorTarget('https://example.com/a b', 'http')).toContain('不能包含空格')
    expect(checkMonitorTarget('example.com', 'http')).toContain('http://')
    expect(checkMonitorTarget('https://user:pass@example.com', 'http')).toContain('用户名或密码')
    expect(checkMonitorTarget('https://example.com:99999', 'http')).not.toBeNull()
    expect(checkMonitorTarget('1.2.3.4:80', 'tcp')).toBeNull()
    expect(checkMonitorTarget('  example.com:443  ', 'tcp')).toBeNull()
    expect(checkMonitorTarget('[::1]:8443', 'tcp')).toBeNull()
    expect(checkMonitorTarget('example.com:abc', 'tcp')).toContain('端口')
    expect(checkMonitorTarget('example.com:70000', 'tcp')).toContain('1-65535')
    expect(checkMonitorTarget('https://example.com', 'tcp')).not.toBeNull()
    expect(checkMonitorTarget('exa mple.com:80', 'tcp')).not.toBeNull()
  })

  it('validates status codes', () => {
    expect(checkStatusCodes(' 200, 301,200 ')).toBeNull()
    expect(checkStatusCodes('')).not.toBeNull()
    expect(checkStatusCodes('200,abc')).not.toBeNull()
    expect(checkStatusCodes('200,,301')).not.toBeNull()
    expect(checkStatusCodes('600')).toContain('100-599')
  })

  it('validates hosts, domains and domain entries', () => {
    expect(checkHost(' 192.168.1.1 ')).toBeNull()
    expect(checkHost('example.com')).toBeNull()
    expect(checkHost('2001:db8::1')).toBeNull()
    expect(checkHost('exa mple.com')).not.toBeNull()
    expect(checkHost('https://example.com')).not.toBeNull()
    expect(checkHost('999.999.999.999')).not.toBeNull()
    expect(checkHost('example.com:22')).not.toBeNull()
    expect(checkHost('[::1]')).not.toBeNull()

    expect(checkDomain(' Example.COM ')).toBeNull()
    expect(checkDomain('exa mple.com')).not.toBeNull()
    expect(checkDomain('localhost')).not.toBeNull()
    expect(checkDomainEntry('example.com:8443')).toBeNull()
    expect(checkDomainEntry('example.com:70000')).toContain('1-65535')
    expect(checkDomainEntry('bad domain')).not.toBeNull()

    expect(checkUsername(' root ')).toBeNull()
    expect(checkUsername('ro ot')).not.toBeNull()
    expect(checkTokenValue(' key ', 'API 密钥', 256)).toBeNull()
    expect(checkTokenValue('bad key', 'API 密钥', 256)).not.toBeNull()
  })

  it('validates URLs, panels, emails and recipients', () => {
    expect(checkPanelUrl(' https://panel.example.com:8888/ ')).toBeNull()
    expect(checkPanelUrl('https://panel.example.com?x=1')).toContain('查询参数')
    expect(checkPanelUrl('https://panel.example.com#x')).toContain('片段')
    expect(checkPanelUrl('https://panel.example.com/a b')).not.toBeNull()
    expect(checkPanelUrl('ftp://panel.example.com')).not.toBeNull()

    expect(checkEmail(' a@example.com ', 128)).toBeNull()
    expect(checkEmail('not-an-email')).not.toBeNull()
    expect(checkEmail('a@b')).not.toBeNull()
    expect(checkEmail('a@b.com\nBcc: x@y.com')).not.toBeNull()
    expect(checkRecipientAddress('dingtalk', ' 13800138000 ')).toBeNull()
    expect(checkRecipientAddress('dingtalk', '12345')).not.toBeNull()
    expect(checkRecipientAddress('email', 'a@example.com')).toBeNull()
  })

  it('validates secrets, multiline content and env keys', () => {
    expect(checkSecretValue('  line1\nline2  ')).toBeNull()
    expect(checkSecretValue('   \n')).not.toBeNull()
    expect(checkSecretValue('bad\x00value')).toContain('控制字符')
    expect(checkMultiline('  hello\nworld\t!  ')).toBeNull()
    expect(checkMultiline('bad\x00value')).toContain('控制字符')
    expect(checkEnvKey(' API_TOKEN ')).toBeNull()
    expect(checkEnvKey('1TOKEN')).not.toBeNull()
    expect(checkEnvKey('API TOKEN')).not.toBeNull()
    expect(checkEnvKey('API=TOKEN')).not.toBeNull()
  })

  it('validates repo URLs, dingtalk and vulnerability patterns', () => {
    expect(checkRepoUrl(' https://github.com/Nginx/nginx.git/ ')).toBeNull()
    expect(checkRepoUrl('http://github.com/a/b')).not.toBeNull()
    expect(checkRepoUrl('https://github.com/a/b c')).not.toBeNull()
    expect(checkRepoUrl('https://gitlab.com/a/b')).not.toBeNull()

    expect(checkDingTalkWebhook('https://oapi.dingtalk.com/robot/send?access_token=abc')).toBeNull()
    expect(checkDingTalkWebhook('http://oapi.dingtalk.com/robot/send?access_token=abc')).not.toBeNull()
    expect(checkDingTalkWebhook('https://oapi.dingtalk.com/robot/send')).toContain('access_token')
    expect(checkDingTalkWebhook('https://example.com/robot/send?access_token=abc')).toContain('oapi.dingtalk.com')
    expect(checkDingTalkSecret('')).toBeNull()
    expect(checkDingTalkSecret('SEC' + 'a'.repeat(64))).toBeNull()
    expect(checkDingTalkSecret('SEC123')).not.toBeNull()

    expect(checkVersion(' 1.2.3-ee ')).toBeNull()
    expect(checkVersion('1.0 beta')).not.toBeNull()
    expect(checkVersion('')).not.toBeNull()
    expect(checkPackageName('@scope/pkg')).toBeNull()
    expect(checkPackageName('bad package')).not.toBeNull()
  })

  it('validates auth codes and passwords', () => {
    expect(checkDigits6(' 123456 ')).toBeNull()
    expect(checkDigits6('12ab56')).not.toBeNull()
    expect(checkRecoveryCode(' abcd-efgh-ij ')).toBeNull()
    expect(checkRecoveryCode('BAD')).not.toBeNull()
    expect(checkNewPassword('secret1')).toBeNull()
    expect(checkNewPassword('   ')).not.toBeNull()
    expect(checkNewPassword('12345')).not.toBeNull()
    expect(checkNewPassword('密码12')).not.toBeNull()
    expect(checkNewPassword('a'.repeat(73))).not.toBeNull()
    expect(checkNewPassword('密'.repeat(25))).toContain('72')
  })

  it('validates ALB S3 source and AWS credential helpers', () => {
    expect(checkS3Bucket(' my-alb-logs-bucket ')).toBeNull()
    expect(checkS3Bucket('My-Bucket')).not.toBeNull()
    expect(checkS3Bucket('a..b')).not.toBeNull()
    expect(checkS3Bucket('192.168.1.1')).not.toBeNull()
    expect(checkS3Bucket('ab')).not.toBeNull()

    expect(checkS3Prefix('/AWSLogs/123/elasticloadbalancing/ap-southeast-1/')).toBeNull()
    expect(checkS3Prefix('')).toBeNull()
    expect(checkS3Prefix('a/../b')).not.toBeNull()
    expect(checkS3Prefix('a//b')).not.toBeNull()
    expect(checkS3Prefix('a b')).not.toBeNull()

    expect(checkIpAddress(' 203.0.113.10 ')).toBeNull()
    expect(checkIpAddress('2001:db8::1')).toBeNull()
    expect(checkIpAddress('1.2.3.4/24')).not.toBeNull()
    expect(checkIpAddress('1.2.3.4:80')).not.toBeNull()
    expect(checkIpAddress('example.com')).not.toBeNull()

    expect(checkAwsRegion(' ap-southeast-1 ')).toBeNull()
    expect(checkAwsRegion('US-EAST-1')).toBeNull()
    expect(checkAwsRegion('bad region')).not.toBeNull()
    expect(checkAwsRegion('')).not.toBeNull()

    const value = JSON.parse(buildAwsCredentialValue({
      access_key_id: ' AKIA123 ',
      secret_access_key: ' secret ',
      region: 'ap-southeast-1',
      session_token: '',
    }))
    expect(value).toEqual({
      access_key_id: 'AKIA123',
      secret_access_key: 'secret',
      region: 'ap-southeast-1',
    })
  })
})
