# openAssassin

开源刺客平台 — 管理员登录、管理脚本(Shell/Python)、引用密钥执行、查看日志，支持 TOTP 双因素认证。Docker Compose 一键部署。

## 快速开始

```bash
# 克隆仓库
git clone https://github.com/githubliuyang777/openassassin.git
cd openassassin

# 构建并部署（无缓存构建前后端镜像 + 自动拉起）
bash deploy.sh

# 或直接拉取已有镜像启动
docker compose up -d

# 访问前端
open http://localhost:8080
```

**默认账号**: `admin` / `admin`

> 首次登录后建议立即修改密码。如忘记密码，可使用登录页的「忘记密码」功能（需配置 SMTP）。

## Kubernetes 部署

仓库提供 Kustomize 清单（`k8s/`），适用于已安装 NGINX Ingress Controller（IngressClass `nginx`）且存在块存储 StorageClass 的集群：

```bash
# 1. 创建 Namespace 与 Secret（MASTER_KEY 必须永久保存）
kubectl apply -f k8s/namespace.yaml
kubectl -n openassassin create secret generic openassassin-secrets \
  --from-literal=JWT_SECRET="$(openssl rand -hex 32)" \
  --from-literal=MASTER_KEY="$(openssl rand -hex 32)" \
  --from-literal=ADMIN_DEFAULT_PASSWORD='<强密码>' \
  --from-literal=SMTP_PASSWORD='' \
  --from-literal=SMTP_FALLBACK_PASSWORD=''

# 2. 修改 k8s/ingress.yaml 中的域名后部署
kubectl apply -k k8s
```

- SQLite 要求后端单副本（`Recreate`），数据保存在 PVC `openassassin-data`。
- K8s 环境默认通过 `SANDBOX_ENABLED=false` 关闭脚本沙箱执行，执行脚本会返回 `[SANDBOX_DISABLED]`，其余功能正常。
- 详细步骤、升级、备份与排障见 [k8s/README.md](k8s/README.md)。

## 界面预览

![openAssassin 仪表盘](assets/screenshot.png)

## 功能概览

| 模块 | 功能 |
|------|------|
| 概览 | 仪表盘首页 |
| 脚本管理 | 创建/编辑/删除 Shell 和 Python 脚本 |
| 脚本执行 | Docker 沙箱隔离执行，支持引用密钥作为环境变量 |
| 密钥管理 | AES-256-GCM 加密存储，支持密码/私钥/Token/Kubeconfig 等类型，到期告警 |
| 执行历史 | 查看历史执行记录和日志，按脚本筛选 |
| 主机运维 | 管理远程主机，WebSocket SSH 终端登录，操作审计，CPU/内存/磁盘状态 |
| 订阅 | 订阅开源组件 GitHub 仓库，自动检测新版本和安全公告 |
| 漏洞监控 | 登记组件/依赖包及版本，每日从 OSV/NVD 匹配已知漏洞，提示修复版本并汇总到顶部告警横幅 |
| 域名证书 | 批量导入域名，SSL 证书到期监控与证书链/主机名严格校验；可按域名接入宝塔面板自动续签，预留其它平台扩展 |
| 域名 WHOIS | 域名注册到期监控，告警开关 |
| ALB 访问日志 | 配置多个 AWS S3 ALB 日志源（复用加密 AWS 凭证），按时间段与精确 IP 查询请求，查看 IP 汇总（含 IP 归属地）与单 IP 的 URI 访问明细，按筛选条件导出请求明细 CSV |
| 网络测试 | TCP 端口连通性测试 |
| 审计日志 | 记录所有管理员操作（操作者/时间/IP/详情），180 天保留 |
| 链路追踪 | OpenTelemetry 采集 Ingress、前端代理、平台 API、脚本执行、站点巡检与外部调用；执行历史/审计日志深链到 Jaeger（K8s 内置） |
| 消息通知 | 双 SMTP 告警邮件（主故障自动切备用、熔断），覆盖密钥到期、主机资源、站点监控、证书续签等邮件告警；密码重置/MFA 事务邮件仍只走主 SMTP |
| 全局告警横幅 | 页面顶部居中显示告警摘要（含主机资源告警），按严重度着色，60s 轮询 |
| 输入格式校验 | 前端表单即时校验 + 后端 Pydantic 权威校验：统一处理首尾空格、控制/不可见字符、枚举白名单及 URL/域名/IP/端口/邮箱/环境变量名/状态码/Webhook 等格式，错误响应不回显敏感输入 |
| 批量删除 | 站点监控、域名证书、WHOIS、脚本、密钥、主机、订阅、漏洞组件、记事本、通知组/通知对象、宝塔面板支持多选批量删除；当前页全选、二次确认、引用保护 |
| 密码修改 | 登录后通过顶部栏下拉菜单修改密码 |
| 版本信息 | 管理员在个人中心查看当前部署版本，未登录不可见 |
| 忘记密码 | 邮箱验证码找回密码（需配置 SMTP） |
| 双因素认证 | TOTP (Google Authenticator) 二次验证，Email OTP 绑定过渡，8 个一次性备用码 |

> 域名证书的自动续签按域名单独开启：编辑域名 → 选择「宝塔面板」→ 选择面板/站点。宝塔面板需在后台开启 API 接口并把本平台服务器 IP 加入白名单。普通网站优先复用宝塔 ACME 订单（按域名自动匹配最新有效订单，也可手工填写订单 ID），没有订单时才新申请；新申请需要站点 ID/根目录，可在域名编辑的“高级”字段手工填写。Docker/反向代理项目选择「Docker/反向代理项目（重新申请）」后，平台自动读取宝塔 Docker 站点列表并按域名展示，选择站点即自动填充 Docker 站点 ID 和站点名（接口不可用时仍可手工填写站点 ID），再调用宝塔 Docker 模块的重新申请接口，不再依赖站点列表或 ACME 订单。面板管理中的「测试」会弹出分步骤诊断日志（证书订单/站点、耗时、脱敏错误），可一键复制，失败时无需进入容器查日志。证书进入到期告警阈值后触发，使用 HTTP-01 验证；无法读取证书到期时间时仍会按 72 小时冷却尝试。同一宝塔站点只建议为一个域名开启自动续签。后端通过 Provider 注册表扩展其它证书维护平台，新增平台不需要修改域名表结构。
>
> 刷新域名时使用系统 CA 做严格 TLS 握手与主机名校验，检查服务端实际下发的证书链（缺少中间证书、重复下发叶子证书、自签名/未知 CA、域名不匹配等），列表展示证书链状态与最近校验时间；探测失败会清空旧证书信息并显示探测失败。证书链异常、探测失败和证书过期会进入顶部告警横幅，并按域名的通知组（或 `ALERT_EMAIL`）发送邮件/钉钉通知，同一问题 24 小时内不重复提醒。

### 输入格式校验

平台所有用户输入在前后端使用同一套规则预检查（后端 `backend/app/schemas/validators.py`，前端 `frontend/src/utils/validation.ts`）：

- 显示名称、标题、分组等自动去除首尾空白，允许内部空格，但拒绝换行、控制字符和零宽/双向不可见字符，长度对齐数据库列。
- 站点监控目标按类型校验：HTTP 必须为绝对 `http(s)://` URL（主机、端口合法，禁止用户名密码和内部空白），TCP 为 `host[:port]`（支持 IPv6 `[地址]:端口`，端口 1-65535）；期望状态码为逗号分隔的 100-599。探针同时防御历史脏数据，解析失败返回明确错误而不会中断巡检循环。
- 主机地址、域名、邮箱、环境变量名、仓库地址、钉钉 Webhook/加签密钥、AWS 实例/区域、版本号/包名、验证码/备用码均做格式与允许字符校验；脚本/密钥类型、HTTP 方法、通知渠道等仅接受白名单值。
- 密码、密钥值、脚本内容、记事本内容保持原文不改写（不 trim）；密码限制 bcrypt 72 字节上限；内容字段仅限制大小并拒绝非法控制字符。
- 批量导入逐行 trim 并校验端口范围，非法行计入 `invalid`；存量历史数据无需迁移且仍可读取，仅在实际修改相关字段时要求格式合法。
- 校验失败返回 422，`detail` 为可读中文消息（含 `errors` 字段定位），且不回显提交的敏感输入。

### ALB 访问日志查询

- 先在「密钥管理」新建类型为「AWS 凭证」的密钥（Access Key ID、Secret Access Key，可选 Session Token 和默认 Region），再进入「日志 → ALB 访问日志 → 日志源管理」添加日志源：选择 AWS 凭证、S3 桶所在区域、桶名和可选对象前缀（推荐填写到账号/区域目录，如 `AWSLogs/123456789012/elasticloadbalancing/ap-southeast-1/`）。
- IAM 权限：读取桶内对象需要 `s3:ListBucket`（桶与前缀范围）和 `s3:GetObject`（桶/对象）；如桶使用 SSE-KMS 加密，还需相应 `kms:Decrypt` 权限。平台不提供自定义 S3 endpoint，只通过 AWS SDK 访问 S3。
- 查询按 ALB 日志行内的 UTC 时间过滤（界面按本地时间选择，最多 7 天，默认最近 24 小时）；支持精确匹配单个 IPv4/IPv6，展示每个 IP 的请求数、独立 URI 数、4xx/5xx、发送字节与首末访问时间，点击可查看该 IP 的 URI 聚合明细（方法/URI/请求数/状态/流量/最后访问）。
- 进入页面不会自动查询，需选择日志源/时间范围/IP 后点击「查询」执行（「重置」仅清空条件与结果）。查询结果在后端进程内缓存 5 分钟（LRU 最多 8 个查询，单副本部署），IP 翻页、仅看该 IP、URI 明细及翻页直接复用缓存，避免重复扫描 S3；修改或删除日志源会清理该日志源缓存，导出仍实时扫描 S3。
- IP 汇总表展示「归属地」列：本机/内网/保留地址由本地判断，不上传第三方；公网 IP 仅针对当前页（每批最多 100 个）批量请求 `IP_GEOLOCATION_API_URL`（默认为 `ip-api.com` 兼容批量接口，结果进程内缓存 24 小时，失败结果短暂缓存 60 秒并在 60 秒内熔断避免重复等待）。该查询会将当前页公网客户端 IP 发送至配置的第三方接口，可通过 `IP_GEOLOCATION_ENABLED=false` 关闭（公网显示“未启用”）或指向自建兼容代理；查询失败不影响日志查询结果，显示“未知”。
- 导出生成请求明细 CSV（时间、IP、方法、URI、查询串、协议、状态码、流量、处理耗时、User-Agent），使用 UTF-8 BOM 并防护表格公式注入。日志内容不落库，仅实时读取 S3；配置变更、连接测试和导出记录审计日志。
- 同步扫描设置安全上限：单次最多 7 天、列举 10,000 个 key、处理 2,000 个对象、压缩 128MB、解压 512MB、扫描 200 万行；仅读取 `.log`/`.log.gz` 对象，并按标准 ALB 文件名时间戳（±15 分钟）与日期目录筛选目标文件；查询触及上限会返回截断警告，导出超过上限或 50,000 行会直接报错。遇到上限时请缩小时间范围、细化 S3 前缀或按 IP 筛选。

### 链路追踪

K8s 部署内置 Jaeger v2 接收 OTLP。后端 API、脚本执行、站点巡检与出站 HTTP 调用自动产出 trace；K8s 下 Ingress Controller 和前端 nginx 也通过 OTel 上报，完整链路为 `nginx-ingress → openassassin-frontend → openassassin-backend`。执行历史/审计日志显示 `trace_id` 并深链到 Jaeger UI。Jaeger 默认保留 7 天（Badger + PVC），由 `k8s/jaeger-config.yaml` 调整；Docker Compose / 本地开发默认关闭（`TRACING_ENABLED=false`）。Jaeger UI 无内置登录，必须通过 basic auth 或内网访问，详见 [k8s/README.md](k8s/README.md)。

### SMTP 告警故障转移

配置 `SMTP_FALLBACK_HOST` 后，**告警邮件**按主 → 备顺序发送：主 SMTP 连接、TLS、认证或服务端错误时自动改用备用；`SMTP_FALLBACK_HOST` 留空即关闭故障转移。密码重置、MFA 验证码等事务邮件始终只走主 SMTP，备用配置不能替代主 SMTP。

- 收件人级拒绝（550/551/553）不切换、不计入熔断；其他服务商级错误才切换并累计失败。
- 主 SMTP 连续失败 `SMTP_ALERT_CIRCUIT_FAILURES` 次后熔断 `SMTP_ALERT_CIRCUIT_OPEN_SECONDS` 秒，期间告警直接走备用；冷却后放行一次探测，成功即恢复。
- 单次尝试超时 `SMTP_ALERT_TIMEOUT_SECONDS`，一次告警主备合计不超过 `SMTP_ALERT_TOTAL_BUDGET_SECONDS`；批量告警复用同一连接，主连接中途失败只把未送达收件人交给备用。
- 只有确认送达才推进告警去重/冷却状态；投递失败会在后续检查周期重试（主机事件、证书续签通知等无状态提醒仍为尽力而为）。
- 「消息通知」页面展示主/备配置、熔断状态、最近错误，并可按 `auto` / `primary` / `fallback` 发送测试邮件；状态接口不返回用户名和密码。
- 投递语义为至少一次：主 SMTP 已接收但连接中断时，重试备用可能产生重复告警。
- 熔断状态与站点告警重试标记保存在进程内，重启后清零；后端需保持单副本。
- TLS 默认使用系统 CA 校验证书；自签名/内部 SMTP 需通过 `SSL_CERT_FILE` 指定 CA。生产环境同时应配置 SPF、DKIM、DMARC，并确认主备服务商的数据地域与合规要求。

## 技术栈

| 层 | 技术 | 版本 |
|---|------|------|
| 后端 | Python FastAPI + SQLAlchemy + SQLite | 3.12+ |
| 前端 | Vue 3 + Vite + TypeScript + Naive UI + Pinia | 3.5+ |
| 加密 | AES-256-GCM (cryptography) | — |
| 认证 | JWT (python-jose + bcrypt) + TOTP (pyotp) | — |
| 沙箱 | Docker SDK for Python | — |
| 链路追踪 | OpenTelemetry SDK + Jaeger v2 (OTLP) | — |
| AWS SDK | boto3 / botocore（S3 ALB 日志读取） | — |
| 部署 | Docker Compose / Kubernetes (Kustomize) | — |

## 目录结构

```
openassassin/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI 入口
│   │   ├── tracing.py              # OpenTelemetry 初始化/trace_id/脱敏
│   │   ├── config.py               # pydantic-settings 配置
│   │   ├── database.py             # SQLAlchemy engine + session
│   │   ├── models/                 # User / Script / Credential / Execution
│   │   ├── schemas/                # Pydantic request/response + 共享输入校验
│   │   ├── api/                    # REST 路由
│   │   ├── services/               # 业务逻辑 + 沙箱 + 加密 + 邮件
│   │   └── middleware/             # JWT Bearer 鉴权
│   ├── tests/                      # pytest 测试 (455 用例)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── router/                 # Vue Router + beforeEach 守卫
│   │   ├── stores/                 # Pinia 状态管理
│   │   ├── api/                    # Axios client + 模块 API
│   │   ├── views/                  # 页面组件 (20 个)
│   │   ├── layouts/                # MainLayout (侧边栏 + 顶栏)
│   │   ├── utils/                  # 输入格式校验工具
│   │   └── __tests__/              # vitest 测试 (64 用例)
│   └── package.json
├── tests/
│   └── smoke.sh                    # curl 冒烟测试
├── k8s/                             # Kustomize 清单 (Namespace/Deployment/Service/Ingress/Jaeger)
├── deploy.sh                        # 一键构建部署脚本
├── docker-compose.yml
└── .github/workflows/ci.yml        # CI 门禁
```

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `APP_VERSION` | `dev` | 构建版本号；CD 自动注入 Git tag 或 `sha-<前12位>`，本地构建可显式指定 |
| `ENABLE_API_DOCS` | `false` | 是否公开 `/docs`、`/redoc`、`/openapi.json`；安全默认关闭 |
| `JWT_SECRET` | `change-me-in-production` | JWT 签名密钥 (生产环境务必修改) |
| `MASTER_KEY` | `change-me-master-key-32-bytes!!` | AES 加密主密钥 (≥32 字节) |
| `ADMIN_DEFAULT_PASSWORD` | `admin` | 初次启动时创建的 admin 密码 |
| `DATABASE_URL` | `sqlite:///./data/ops.db` | 数据库连接 |
| `SANDBOX_ENABLED` | `true` | 是否启用 Docker 沙箱执行；无 Docker socket 的环境（如 K8s）设为 `false` |
| `SANDBOX_IMAGE_SHELL` | `alpine:3.20` | Shell 沙箱镜像 |
| `SANDBOX_IMAGE_PYTHON` | `python:3.12-alpine` | Python 沙箱镜像 |
| `SANDBOX_MEMORY_LIMIT` | `256m` | 沙箱内存限制 |
| `SANDBOX_CPU_LIMIT` | `0.5` | 沙箱 CPU 限制 |
| `SANDBOX_DEFAULT_TIMEOUT` | `300` | 脚本默认超时 (秒) |
| `SANDBOX_MAX_TIMEOUT` | `3600` | 脚本最大超时 (秒) |
| `SMTP_HOST` | — | 主 SMTP 服务器地址 (密码找回/MFA/告警) |
| `SMTP_PORT` | `587` | 主 SMTP 端口；465 使用 SSL，其他端口按 `SMTP_USE_TLS` 走 STARTTLS |
| `SMTP_USERNAME` | — | 主 SMTP 用户名，留空则不登录 |
| `SMTP_PASSWORD` | — | 主 SMTP 密码 |
| `SMTP_FROM` | — | 主 SMTP 发件人地址 |
| `SMTP_USE_TLS` | `true` | 主 SMTP 是否启用 STARTTLS |
| `SMTP_FALLBACK_HOST` | — | 备用 SMTP 地址；留空则仅告警邮件走主 SMTP |
| `SMTP_FALLBACK_PORT` | `587` | 备用 SMTP 端口 |
| `SMTP_FALLBACK_USERNAME` | — | 备用 SMTP 用户名，留空则不登录 |
| `SMTP_FALLBACK_PASSWORD` | — | 备用 SMTP 密码（K8s 放 Secret） |
| `SMTP_FALLBACK_FROM` | — | 备用发件人；留空时使用备用用户名 |
| `SMTP_FALLBACK_USE_TLS` | `true` | 备用 SMTP 是否启用 STARTTLS |
| `SMTP_TIMEOUT_SECONDS` | `15` | 事务邮件单次 SMTP 操作超时 (秒) |
| `SMTP_ALERT_TIMEOUT_SECONDS` | `10` | 告警邮件单次尝试超时 (秒) |
| `SMTP_ALERT_TOTAL_BUDGET_SECONDS` | `25` | 一次告警主备合计发送预算 (秒) |
| `SMTP_ALERT_CIRCUIT_FAILURES` | `3` | 主/备 SMTP 连续失败多少次后熔断 |
| `SMTP_ALERT_CIRCUIT_OPEN_SECONDS` | `300` | 熔断冷却时间 (秒) |
| `ALERT_EMAIL` | — | 密钥到期告警收件邮箱 |
| `ALERT_BEFORE_DAYS` | `7` | 提前多少天触发到期告警 |
| `ALERT_CHECK_INTERVAL_MINUTES` | `60` | 后台告警检查间隔 (分钟) |
| `OSV_API_BASE` | `https://api.osv.dev` | OSV 漏洞数据源地址 (可配置镜像/代理) |
| `NVD_API_BASE` | `https://services.nvd.nist.gov` | NVD 漏洞数据源地址 |
| `NVD_API_KEY` | — | NVD API Key (可选，配置后请求限速从 5 次/30s 提升到 50 次/30s) |
| `SSH_CONNECT_TIMEOUT` | `10` | SSH 连接超时 (秒) |
| `SSH_TERMINAL_IDLE_TIMEOUT` | `3600` | SSH 终端空闲超时 (秒) |
| `AUDIT_ENABLED` | `true` | 是否启用审计日志 |
| `AUDIT_LOG_RETENTION_DAYS` | `180` | 审计日志保留天数 |
| `AUDIT_IP_SOURCE` | `direct` | 审计 IP 来源: direct / forwarded / header 名 |
| `IP_GEOLOCATION_ENABLED` | `true` | ALB 访问日志公网 IP 归属地查询开关；设为 `false` 时仅显示本机/内网/保留地址，公网显示“未启用” |
| `IP_GEOLOCATION_API_URL` | `http://ip-api.com/batch?lang=zh-CN&fields=status,message,country,regionName,city,query` | 公网 IP 批量归属地接口（ip-api 兼容格式，可指向自建代理） |
| `IP_GEOLOCATION_TIMEOUT_SECONDS` | `3` | 归属地查询超时时间 (秒) |
| `TRACING_ENABLED` | `false` | 是否启用 OpenTelemetry 链路追踪；K8s 清单默认开启 |
| `TRACING_UI_URL` | — | 浏览器可访问的 Jaeger UI 地址（如 `https://jaeger.example.com`），留空则不显示链路链接 |
| `OTEL_SERVICE_NAME` | `openassassin-backend` | 上报的 service.name |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | — | OTLP HTTP 端点；K8s 为 `http://jaeger:4318` |
| `OTEL_BSP_MAX_QUEUE_SIZE` | `2048` | span 导出队列上限，满后丢弃，不阻塞业务 |
| `OTEL_BSP_MAX_EXPORT_BATCH_SIZE` | `512` | 单批导出 span 数 |

### Secret 变量 (支持 Docker Swarm / K8s)

在 Docker Compose 中可通过 docker secrets 方式注入敏感变量，例如：

```yaml
secrets:
  - jwt_secret
  - master_key
```

## 开发

### 后端

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

> 默认关闭 FastAPI 文档。需要 Swagger UI 时使用：
> `ENABLE_API_DOCS=true uvicorn app.main:app --reload --port 8000`
>
> 本地未指定 `APP_VERSION` 时，个人中心显示的版本为 `dev`。

### 前端

```bash
cd frontend
npm install
npm run dev       # 开发服务器 :5173
npm run build     # 生产构建
npm run test      # 运行测试
```

### 测试

```bash
# 后端测试
cd backend && pytest tests/ -v

# 前端测试
cd frontend && npm run test

# Host Agent 构建与测试
cd host-agent && go mod tidy && go build ./... && go test ./...

# 冒烟测试 (Docker Compose 启动后)
bash tests/smoke.sh
```

## CI 门禁

每次 PR 自动触发门禁，全部通过方可合入：

```
PR → backend-tests   ──┐
    frontend-tests   ──┤
    host-agent-build ──┤
                       ├── build-and-smoke → Merge
```

## 依赖更新

仓库通过 GitHub Dependabot 每天 03:00（Asia/Shanghai）检查版本更新并自动创建 PR，不自动合并。版本更新默认有 3 天 cooldown，安全更新不受此限制。

覆盖范围：

- npm：`/frontend`
- pip：`/backend`
- Go modules：`/host-agent`
- Docker：`/backend`（Python 基础镜像）
- Docker：`/frontend`（Node 构建镜像、nginx `-alpine-otel` 运行镜像）
- Docker：`/k8s`（仅 `jaegertracing/jaeger`，不处理自发布应用镜像）
- GitHub Actions：`.github/workflows/*.yml`

Dependabot PR 由 `dependabot[bot]` 创建，会自动触发 CI Gate；其只读 token/受限 secrets 不影响当前不依赖 secrets 的测试与冒烟作业。

需要人工同步的项目：

- `.env.example`、`docker-compose*.yml`、`backend/app/config.py`、本 README 中的 `SANDBOX_IMAGE_SHELL/PYTHON` 默认值不在 Dependabot 覆盖范围，修改时需一起更新。
- `amazon/aws-cli:2.x` 是浮动 major tag，保持浮动，不单独做版本 PR。
- `backend/Dockerfile` 中 `apk add docker-cli` 等 Alpine 包没有独立版本，随基础镜像更新，不单独检查。
- Node/Python 基础镜像 major 更新时，同步 `.github/workflows/ci.yml` 的 `node-version`/`python-version`；Go 工具链版本（`go.mod` 的 `go 1.26` 和 release workflows）不由 Dependabot 管理，需人工评估。

查看或手动触发：GitHub `Insights → Dependency graph → Dependabot`，点击 “Check for updates”。Docker 更新会保留镜像 tag 的相同前后缀，例如 nginx 仍为 `*-alpine-otel`。

## API 概览

### 批量删除

所有业务配置列表支持 `POST /api/v1/<resource>/batch-delete`：

```json
{"ids": [1, 2, 3]}
```

成功返回 `{"deleted": 2, "missing": [3]}`；单次最多 500 个 ID，空列表返回 422，不存在的 ID 幂等忽略。删除在单个事务内完成，子记录（站点检查历史、主机指标/事件、订阅动态、漏洞明细、通知组成员）同步清理。被主机引用的密钥、被业务对象引用的通知组、被域名引用的宝塔面板返回 409，需要先解除引用。

| 资源 | 路径 |
|---|---|
| 站点监控 | `/api/v1/site-monitors/batch-delete` |
| 域名证书 | `/api/v1/domains/batch-delete` |
| 域名 WHOIS | `/api/v1/whois-domains/batch-delete` |
| 脚本 | `/api/v1/scripts/batch-delete` |
| 密钥 | `/api/v1/credentials/batch-delete` |
| 主机 | `/api/v1/hosts/batch-delete` |
| 订阅 | `/api/v1/subscriptions/batch-delete` |
| 漏洞组件 | `/api/v1/vulnerabilities/components/batch-delete` |
| 记事本 | `/api/v1/notepads/batch-delete` |
| 通知组 | `/api/v1/notification-groups/batch-delete` |
| 通知对象 | `/api/v1/notification-recipients/batch-delete` |
| 宝塔面板（管理员） | `/api/v1/baota/panels/batch-delete` |

### 认证与用户

| 方法 | 路径 | 说明 | 认证 |
|------|------|------|------|
| POST | `/api/v1/auth/login` | 登录 | 否 |
| GET | `/api/v1/auth/me` | 当前用户信息 | 是 |
| PUT | `/api/v1/auth/password` | 修改密码 | 是 |
| POST | `/api/v1/auth/forgot-password` | 发送重置验证码 | 否 |
| POST | `/api/v1/auth/reset-password` | 验证码重置密码 | 否 |
| POST | `/api/v1/auth/mfa/verify` | 验证 TOTP 码 | MFA Token |
| POST | `/api/v1/auth/mfa/recovery` | 备用码验证 | MFA Token |
| GET | `/api/v1/auth/mfa/status` | 查询 MFA 状态 | 是 |
| POST | `/api/v1/auth/mfa/setup/init` | 发送 Email OTP 绑定验证码 | 是 |
| POST | `/api/v1/auth/mfa/setup/verify-email` | 验证 Email OTP 并获取二维码 | 是 |
| POST | `/api/v1/auth/mfa/setup/confirm` | 确认 TOTP 绑定 | Setup Token |
| POST | `/api/v1/auth/mfa/disable` | 禁用 TOTP（需密码） | 是 |

### 脚本与执行

| 方法 | 路径 | 说明 | 认证 |
|------|------|------|------|
| GET/POST | `/api/v1/scripts` | 脚本列表 / 创建 | 是 |
| GET/PUT/DELETE | `/api/v1/scripts/{id}` | 脚本详情 / 更新 / 删除 | 是 |
| POST | `/api/v1/scripts/{id}/execute` | 执行脚本 | 是 |
| GET | `/api/v1/executions` | 执行历史 | 是 |
| GET | `/api/v1/executions/{id}` | 执行详情 | 是 |
| GET | `/api/v1/executions/{id}/log` | 执行日志 | 是 |

### 密钥管理

| 方法 | 路径 | 说明 | 认证 |
|------|------|------|------|
| GET/POST | `/api/v1/credentials` | 密钥列表 / 创建 | 是 |
| GET/DELETE | `/api/v1/credentials/{id}` | 密钥详情(解密) / 删除 | 是 |

### 主机运维

| 方法 | 路径 | 说明 | 认证 |
|------|------|------|------|
| GET/POST | `/api/v1/hosts` | 主机列表 / 创建 | 是 |
| GET/PUT/DELETE | `/api/v1/hosts/{id}` | 主机详情 / 更新 / 删除 | 是 |
| WebSocket | `/api/v1/hosts/{id}/terminal` | SSH 终端连接 | 是 |

### 监控

| 方法 | 路径 | 说明 | 认证 |
|------|------|------|------|
| GET | `/api/v1/alerts/summary` | 告警聚合摘要 | 是 |
| GET/POST | `/api/v1/domains` | 域名证书列表 / 添加 | 是 |
| PUT | `/api/v1/domains/{id}` | 编辑域名、证书维护平台及自动续签配置 | 是 |
| PUT | `/api/v1/domains/{id}/toggle-alert` | 切换域名证书告警开关 | 是 |
| POST | `/api/v1/domains/{id}/renew-cert` | 手动触发证书续签 | 管理员 |
| GET/POST | `/api/v1/whois-domains` | WHOIS 域名列表 / 添加 | 是 |
| PUT | `/api/v1/whois-domains/{id}/toggle-alert` | 切换 WHOIS 告警开关 | 是 |

### 证书维护平台

| 方法 | 路径 | 说明 | 认证 |
|------|------|------|------|
| GET | `/api/v1/cert-providers` | 已实现的证书维护平台列表 | 是 |
| GET/POST | `/api/v1/baota/panels` | 宝塔面板列表 / 新增 | 是 / 管理员 |
| PUT/DELETE | `/api/v1/baota/panels/{id}` | 更新 / 删除宝塔面板 | 管理员 |
| POST | `/api/v1/baota/panels/{id}/test` | 验证 API 并返回订单/站点分步骤诊断日志 | 管理员 |
| GET | `/api/v1/baota/panels/{id}/docker-sites` | 读取面板的 Docker 站点列表（含域名） | 管理员 |

### 订阅

| 方法 | 路径 | 说明 | 认证 |
|------|------|------|------|
| GET/POST | `/api/v1/subscriptions` | 订阅列表 / 创建 | 是 |
| PUT/DELETE | `/api/v1/subscriptions/{id}` | 更新 / 删除订阅 | 是 |
| GET | `/api/v1/subscriptions/{id}/alerts` | 订阅告警列表 | 是 |
| PUT | `/api/v1/subscriptions/alerts/{id}/read` | 标记告警已读 | 是 |
| POST | `/api/v1/subscriptions/lookup` | 查询仓库信息 | 是 |

### 漏洞监控

| 方法 | 路径 | 说明 | 认证 |
|------|------|------|------|
| GET | `/api/v1/vulnerabilities/catalog` | 支持的组件类型目录 | 是 |
| GET/POST | `/api/v1/vulnerabilities/components` | 组件列表 / 添加组件 | 是 |
| PUT/DELETE | `/api/v1/vulnerabilities/components/{id}` | 更新 / 删除组件 | 是 |
| GET | `/api/v1/vulnerabilities/components/{id}/findings` | 组件漏洞详情 | 是 |
| POST | `/api/v1/vulnerabilities/components/{id}/check` | 后台检查单个组件 | 是 |
| POST | `/api/v1/vulnerabilities/check-all` | 后台检查全部组件 | 是 |
| PUT | `/api/v1/vulnerabilities/findings/{id}/status` | 忽略 / 恢复漏洞 | 是 |

数据源：Go/npm/PyPI/Composer/Go Module 等包生态使用 [OSV](https://osv.dev)，Node.js/PHP/NGINX/Jenkins/GitLab 等运行环境使用 NVD CPE。每日 09:00 (北京时间) 自动检查，失败原因会显示在组件列表中，不影响上一次结果。

### 系统

| 方法 | 路径 | 说明 | 认证 |
|------|------|------|------|
| POST | `/api/v1/audit-logs/cleanup` | 清理过期审计日志 | 是 |
| POST | `/api/v1/network/test` | TCP 端口连通性测试 | 是 |
| GET | `/api/v1/notifications/smtp-status` | 主/备 SMTP 配置与熔断状态（不含用户名密码） | 是 |
| POST | `/api/v1/notifications/test-email` | 发送测试邮件，`provider` 可选 `auto` / `primary` / `fallback` | 是 |
| GET | `/api/v1/system/version` | 当前部署版本 | 管理员 |
| GET | `/api/v1/system/tracing` | 链路追踪开关与 Jaeger UI 地址 | 是 |
| GET | `/api/health` | 健康检查 | 否 |

## License

MIT
