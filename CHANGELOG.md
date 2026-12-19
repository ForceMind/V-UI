# 变更日志

## 0.4.32 — 发布候选

- 订阅页收到退出通知时清除地址。换址结果未知时先核对记录，列表刷新超时仍可保存已签发的地址。
- 从订阅返回节点时恢复定位和筛选。面板和终端区分维护链接与会话状态，优先展示仍占用额度的授权。[候选说明](docs/RELEASE_NOTES.md)

## 0.4.31 — 系统 Python 更新后的维护恢复

- 新增 `v-ui doctor`，在系统 Python 更新后校验来源并恢复远程维护；遇到未知变更时拒绝写入。
- 终端状态和授权失败时提示检查入口。[发布说明](docs/RELEASE_NOTES.md)

## 0.4.30 — 一键诊断与升级中断恢复

- 远程维护增加一键诊断，终端菜单 10 可在面板不可用时检查网络。
- 受管 systemd 升级增加独立监护。工作进程中断时按未完成事务恢复，无法确认时保留现场。
- 候选验收覆盖公开 v0.4.29 保数据升级、中断回退和再次升级。 [发布说明](docs/RELEASE_NOTES.md)

## 0.4.29 — 180 天维护链接复用

- 仍有效的 180 天普通维护链接可重新打开并建立新会话。每个会话沿用原截止时间和权限。
- 到期或管理员撤销后，链接和已有会话均失效。
- 候选验收覆盖从公开 v0.4.28 保数据升级和已兑换旧链接的复用。 [发布说明](docs/RELEASE_NOTES.md)

## 0.4.28 — 面板、安装与恢复

- 整理总览、节点创建、分享和订阅流程，简化终端常用菜单和恢复入口。
- YAML 草稿、证书与远程维护显示具体结果，失败后可返回原位置或原任务。
- 加入 Cloudflare DNS-01 首装选项，以及限定范围的 Mihomo HTTPUpgrade YAML 分享。
- 公开 v0.4.27 保数据升级已验收。 [发布说明](docs/RELEASE_NOTES.md)

## 0.4.27 — 分享链接导入

- 管理员可预览并导入受支持的 3x-ui 与 x-ui 分享链接作为上游。预览逐项报告拒绝原因，UDP 和无法保留的字段继续明确拒绝。
- 一键安装 CI 使用只读令牌获取固定元数据，公开下载安装继续匿名；从公开 v0.4.26 到 v0.4.27 的保数据升级验收通过。 [发布说明](docs/RELEASE_NOTES.md)

## 0.4.26 — XHTTP 分享

- 新增经验证 TLS 的 Xray VLESS XHTTP stream-one/h2 分享，支持固定 Mihomo 的 YAML 和 URI 路径，限 HTTP/TCP。
- 公开 v0.4.25 加入保数据升级矩阵，验收保存的 YAML 计划、私有输入和既有 Root 来源。四目标应用包已公开。 [发布说明](docs/RELEASE_NOTES.md)

## 0.4.25 — 受管 sing-box 的 YAML 应用

- 管理员可私有合并、检查并显式应用已保存的 YAML 草稿，实际运行修订可回读，失败和中断按持久记录恢复。
- 新增公开 v0.4.24 保数据升级角色，核对旧版及候选的 Root 来源记录和 YAML 控制读取器。四目标应用包已正式公开。 [发布说明](docs/RELEASE_NOTES.md)

## 0.4.24 — 核心独立维护

- 接通 sing-box 与 Xray 独立更新、回退及双域备份恢复，按实际应用来源检查官方组件兼容性，保持原节点、配置和停止意图。
- 独立 Root 授权、持久任务、同请求核对、维护页面与停服时的终端恢复接通；旧用途不扩权，数据恢复后须重新登录与授权。
- 升级验收覆盖公开 v0.4.23，核对原 DNS 和业务数据。应用、独立组件与短入口已验收并公开。浏览器未验证。 [发布记录](docs/RELEASING.md#当前稳定版)

## 0.4.23 — Cloudflare DNS-01与通配符

- 新增管理员Cloudflare凭据、DNS单域/根域+一级通配符申请与续期，保存仅作Zone只读核对；实际连接域名/SNI显式填写。
- 保留旧HTTP记录及全部ID/材料，三类身份同根共存。只换证书不改变协议、传输、UUID或未知字段，停止核心不自动启动。
- 新增持久挑战清理、未知写入恢复及明确人工无残留确认，仅处理own TXT；维护授权不扩大DNS写权限。
- DNS私有备份使用`backup-dns01-v1`（0600 ZIP、未加密），旧22 reader拒绝；恢复profile待管理员验证，auto_renew偏好保持，含DNS数据拒绝旧运行时回退。
- 受支持升级复用有效DNS面板绑定的已应用旧revision；同ID待应用保留desired/error，不提升为生效；ID冲突或坏材料拒绝混用、不重签或改联系人。
- 应用与安装兼容实现及独审收口；准确main be5d845九组/21 jobs、10份同源收据、四目标、新装/八旧版升级通过，晋升42612414262公开19项资产；匿名公共安装通过，来源与历史失败见[记录](docs/DNS01_CLOUDFLARE_CONTRACT.md#公开发布与短入口)。
- 公开状态及制品以[官方Release](https://github.com/ForceMind/V-UI/releases/latest)为准；本版浏览器和真实Cloudflare账号签发未验证，不包含核心独立更新或YAML应用，不自动升级生产实例。

- 修正正式发布工作流的模块启动方式，补充隔离子进程回归；权限、源码/制品门禁、应用与安装器行为保持，准确主线重新验收后晋升。

## 开源与发布维护（已集成主线，不单独发布应用）

- P0整理用户入口、历史归档、贡献/安全/支持和协作模板；经PR141/142合入准确main59fc1cc，29线上文件读回匹配。
- P1一次构建/独立安装角色、同source/run/attempt收据、四目标与未来policy已在main3606cad按九组/20 jobs收口，22个线上文件读回一致；不重发或覆盖公开22。
- [oneclick42457488310](https://github.com/ForceMind/V-UI/actions/runs/42457488310)的attempt1因旧19元数据HTTP403在安装前失败，同源码整组attempt2通过；失败保留，不称限流永久修复。准确dev2bd6ed3的[90分钟受限回归](https://github.com/ForceMind/V-UI/actions/runs/42455561022)另验通过，不扩大为物理整机或24小时资格。
- P0/P1阶段原文与边界分别保留在[固定文档提交](https://github.com/ForceMind/V-UI/blob/59fc1cce15df8da850dd0a13d58b4efe6879a6be/CHANGELOG.md)、[固定P1主线](https://github.com/ForceMind/V-UI/blob/3606cad/CHANGELOG.md)及[历史索引](docs/history/README.md)。

## 0.4.22 — 维护普通分享查询参数修复

- 仅让维护Bearer的精确GET分享接口接受已有实例/内容修订参数，保留全部未知/重复/query凭据和权限/来源拒绝及端点原子条件。
- 新增真实ASGI/SQLite/维护授权HTTP正负回归，保留旧客户端兼容，不更改节点配置、凭据、证书、协议、proxy或核心。
- 独审及准确候选/dev/main各自九组12 jobs通过，同源四目标已公开，新装和公开14/15/16/17/19/20/21保数据升级全部成功；短入口准确候选/dev/main及实际main URL验收完成，原配置和数据读回保持，不覆盖旧资产。浏览器未验证。[记录](docs/MAINTENANCE_SHARE_0422.md)。

## 0.4.21 — 简单操作完整改版

- 三个任务预置名称、建议端口和可用证书，内部串联导入/保存/检查/应用，不要求用户输入修订与任务ID。
- 同页授权维护、简单节点设置、普通/TCP交付、证书/订阅/备份任务和中文操作说明统一。
- 节点内容与出口条件、运行停止偏好、实例原子分享、范围确认和不确定写入核对保护。旧配置、凭据、证书、协议与权限保持。
- 准确候选/dev/main各自独审与非浏览器门禁完成，同源制品已公开；短入口另验，不浏览器、不本机构建安装；远程更新已有后续要求，须按严格发布、真实摘要与备份流程实施。[记录](docs/SIMPLE_OPERATIONS_PROGRESS.md)。

## 0.4.20 — systemd / sing-box 网络监控（发布准备）

- 仅受管panel服务增加AF_NETLINK，保持非root、NoNewPrivileges、空能力集和其他hardening；HTTP01/OpenRC字节与权限不变。
- 补固定核心真实systemd对照、安装后SingBox/Xray共存、TLS/认证转发及公开19升级回归；原14/15/16/17保数据检查保持。
- 180天授权、节点凭据/证书与代理开关不迁移或重置；构建安装仅Actions，浏览器未验证。尚未公开，不覆盖旧资产。[进度](docs/SING_BOX_SYSTEMD_0420.md)。

## 0.4.19 — 180天维护授权

- 网页新增180天选项，终端支持180天/180d及对应分钟数，默认30分钟；API/服务/受限终端启动器统一180天上限。
- 链接保持一次兑换，会话沿原截止；撤销、改密、停用及原有权限/Origin/完整性保护保持，旧授权与数据不迁移或续期。
- 已从准确main a2b9c188658f082b189e77d237787a96eb9cf921公开，19资产和真实摘要已匿名核验，旧18资产保持。候选/dev/main独审及四目标、真实安装升级由Actions验收；首败和额外未完成观察分别保留。短入口独立验证，浏览器未验证。[进度](docs/LONG_MAINTENANCE_0419.md)。

## 0.4.18 — 简单节点向导

- 按“给手机或电脑用”/“给另一台服务器用”选择用途，以简短配置完成节点创建，成功后明确分享或复制上游配置。
- 复用正式证书选择和凭据生成；推荐配置只用于新节点，旧核心、配置、证书、凭据和路由保留。
- 列表按真实导出资格显示分享/上游操作；“连接其他服务器”页面分清方向，保留原导入、修订、确认及应用保护。
- 已从准确main27862759d0d73a36fa1a7bdccf165d35a3b851b5公开，19资产和真实摘要已匿名核验，旧17资产保持。独审、四目标、完整链路、真实安装及公开14/15/16/17保数据升级由Actions验收；网络下载首败与后续复验分别保留。短入口另验自身提交与实际main URL；浏览器未验证，不操作用户VPS。[记录](docs/SIMPLE_NODE_WIZARD_PROGRESS.md)。

## 0.4.17 — 临时远程维护与终端在线升级

- 新增一次兑换、限时、可撤销维护授权，按权限管理节点、分享/订阅、中转和已有证书，保留实例修订与 If-Match。
- 独立受限系统组件执行持久任务、备份/固定ID恢复、启停与正式稳定版升级；仅下载本架构包，原配置、账户与数据保持。
- `v-ui` 增加12在线升级和13中文维护授权，打开菜单不下载；节点/分享/中转入口明确，分享失败显示安全中文原因。
- Xray普通分享限定单用户VLESS RAW/TCP TLS空flow，URI订阅/YAML真实转发及错误CA拒绝验收，不扩大Xray中转或应用UDP。
- 已从准确main95c201c公开，19项资产及摘要已核验。构建、四目标、真实安装/维护及公开14/15/16保数据升级仅Actions；采用本版严格非浏览器例外，浏览器未验证。短入口冻结应用源与其后自身验收分别记录，旧资产保持；准确状态与历史失败见[记录](docs/REMOTE_MAINTENANCE_PROGRESS.md)。

## 0.4.16 — TLS节点托管证书绑定

- 新建TLS节点按适用正式证书自动选择或明确选择，补充空SNI；编辑保留已有绑定与手工路径。
- 固定Xray的VLESS RAW/TCP TLS无flow支持托管证书，保留严格TLS/SNI校验、证书轮换、失败保旧与停止待应用边界。
- 统一证书读取和绑定错误中文提示；保留机器错误码、原账号、会话、节点、证书及配置数据。
- 本版处于发布准备；构建、四目标、真实安装和已公开0.4.14/0.4.15升级仅Actions，浏览器未验证。准确资格与公开状态见[本批记录](docs/TLS_CERTIFICATE_BINDING_FIX.md)。

## 0.4.15 — 统一界面与防火墙菜单

- 统一页面壳、导航、返回、弹窗和登录恢复；保留既有API、权限与敏感信息边界。
- 普通安装收敛防火墙提示；诊断与主动精准开端口放入独立终端菜单。
- 构建、四目标、真实安装与已发布0.4.14升级验收仅Actions；浏览器未验证。公开及短入口切换状态见[本批记录](docs/UI_REDESIGN_PROGRESS.md)。

## 0.4.14 — 启动等待与诊断

- 面板从启动请求起最多等待120秒，验证真实HTTPS/鉴权，不再按约10秒误判慢启动。
- 明确启动失败及时停止，回滚前采集有界脱敏状态与事件；原配置、账号、证书和数据保持。
- 构建与真实慢启动/失败恢复验收仅GitHub Actions，浏览器未验证；见[记录](docs/STARTUP_READINESS_0414.md)。

## 0.4.13 — 自动账号与安装检查

- 新安装缺省生成随机管理员名和强密码，安装成功后在终端显示；已有账号和数据保持。
- 去掉重复防火墙确认，自动只读检查并准确提示缺口；首次 CA 条款明确同意保留。
- 构建与真实安装验收只在 GitHub Actions，浏览器未验证；准确状态见[记录](docs/INSTALLER_AUTOMATION_0413.md)。

## 0.4.12 — 系统CA加载兼容修复

- 修复默认CA目录延迟加载导致空信任库；保留明确根来源隔离及严格证书验证。
- 区分CA仓库不可用、证书链拒绝和材料错误，保留配置数据和失败恢复。
- Actions增加真实安装portable默认系统CA与实际Certbot/Pebble默认根回归；浏览器未验证，准确状态见[记录](docs/CERTIFICATE_SYSTEM_CA_0412.md)。

## 0.4.11 — 已有安装配置交互

- 提前读取可信原配置，交互选择升级、未完成续装或修改，取消不更改安装。
- 修改前展示默认值和变更确认，保留管理员、密码、节点、会话及订阅；修复最早期无服务文件的续装。
- 升级前备份，增加可重入的配置/证书绑定恢复，TLS 或中断失败不通过删除数据库解决。
- 已公开发布，构建和真实安装由准确主线 Actions 验收，浏览器未验证。旧版资产保持；短入口按公开资产真实摘要切换。

## 0.4.10 — 安装交互修复

- 域名为空或格式无效时当场重输，保留 IDNA 与显式参数校验。
- 安装及防火墙用户提示中文化，确认支持 y/n/yes/no，默认否；非法回答重问，EOF/中断取消。
- 自定义防火墙不自动修改，端口/区域与 CA 条款仍须明确同意。
- 本次纯安装交互修复以 Actions 非浏览器构建与实际安装验收发布；旧 v0.4.9 不覆盖，短入口仅在正式公开后更新真实摘要。

## 2026-10-28 — 短入口域名交互修复

- 域名为空或格式无效时原地提示重输，合法后才继续其他配置；保留 IDNA 规范化和原有域名边界。
- 保留密码 stdin/控制终端分离、既有 sudo 及固定发行摘要；超长域名整行有界丢弃，EOF/Ctrl-C 取消。
- 修复仓库短入口，不覆盖已发布 v0.4.9 资产；构建与空行/非法域名后成功的真实安装验收在 Actions，不运行浏览器。

## 2026-10-28 — 仓库与安装入口维护

- 长期分支整理为 main/dev，旧未合并工作先归档；每版独立分支，保留历史及正式版本资产。
- 重写面向用户的 README，新增固定安装公开 v0.4.9 的短入口 `setup.sh`；保持交互配置、完整性校验和全局 `v-ui`。
- 构建与真实安装继续在 Actions；浏览器检查保留为显式 opt-in，发布器补充准确 attempt/jobs/steps 与必需步骤门禁。
- 应用 VERSION 不变；Go 迁移继续暂缓。准确候选与主线结果见[维护账本](docs/REPOSITORY_MAINTENANCE_20261028.md)承载 PR，未运行项不记为通过。

## 0.4.9 — 在线一键安装与全局终端菜单

- 新的一行安装入口自动下载并校验发行套件，在控制终端配置域名、邮箱、管理员、端口和密码。
- 显式受管安装衔接全局 `v-ui`：标准 PATH 入口、既有 sudo 认证、服务状态/启停及现有维护菜单。
- 预检命令占用和 OS 控制能力，拒绝受管 dry-run，后段失败返回非零并保留可信材料。
- 纳入此前主线双开关、每入口 TCP、工作区恢复及 YAML 只读预览；正式发布与公网验收按本批证据记录。


## 2026-10-22 — 订阅节点实例绑定（独立开发候选）

- 修复删除入站后整数 ID 被复用、旧专用订阅意外导出新节点凭据的授权缺陷；三格式读取与轮换绑定准确节点实例集合，普通编辑保留实例
- 有意失效所有未绑定实例的旧授权，必须重新选择节点、创建订阅并更新客户端 URL；管理 API/UI 明确区分旧授权、节点变化与改密，不自动补绑定
- 原子迁移、独立 schema 标记与临时 DB/并发/故障/恢复/UI 控制；全量恢复继续撤销旧访问，不修改代理策略恢复或 runtime source 身份
- 尚未迁移真实用户库、发布或部署；旧二进制不执行新绑定检查，不声称支持在线降级。详见[契约和验收边界](docs/SUBSCRIPTION_IDENTITY.md)，准确提交测试和独审另记

## 0.4.8 — UNRELEASED（安装器修复）

- 修复 shell 入口清理覆盖原退出状态的问题；成功保留 0，控制器失败保留原状态，清理失败不冒充安装成功或覆盖原失败
- 便携 Python 引导在父 shell 保留临时目录所有权；入口较早注册清理/信号处理，不以 `exec` 跳过所需清理
- 下载、固定摘要校验及解压分别显式拦截失败，不依赖在条件上下文中可能失效的 `set -e`；保留 HTTPS/TLS、固定来源、pin 和四目标范围
- 新增真实 Bash 进程与假工具的 shell 行为回归；不把这类测试当作真实 root/systemd 安装、生产部署或新四平台制品验收。准确测试、CI 和新提交结果记录在承载 PR
- `VERSION`/应用版本为 `0.4.8`；正式版用户使用已发布的 `v0.4.7` 及固定 tag 文档；当前分支的 0.4.8 安装示例仅供发布后使用，现在不要执行。未创建 0.4.8 tag/Draft Release/公开 Release，未替换旧发布资产，也未部署。见[修复契约](docs/INSTALLER_EXIT_STATUS_048.md)

## 2026-10-13 — 0.4.7 正式发布

[官方 v0.4.7 Release](https://github.com/ForceMind/V-UI/releases/tag/v0.4.7) 于 2026-10-13 01:26:40 UTC 公开；tag 指向 `c5d50ee14b08da57bdc13c150b4ed501e9484023`，发布元数据列有 19 项资产（2026-10-15 只读复核）。这项公开状态核对不代表重新下载验收全部资产或在用户主机部署。下方历史“未发布/候选”按其原始日期保留，不回写为当时已发布。

## 2026-10-12 — 0.4.7 视觉标识接入

- 将已确认的蓝青双带 V 标识路径化为本地 SVG，提供浅/深色字标与小尺寸图标；README、登录/账户、后台侧栏、导航和 favicon 使用同一形状
- 不新增字体、CDN 或运行依赖；只为相关 HTML 放行同源图片，其他 CSP 指令、协议、权限与第三方归属不变
- 补充 SVG 安全、资源路径、配色与实际浏览器/源码包/运行包保留验收；准确结果以对应 PR 为准，不继承旧头资产或预填正式发布成功

## 2026-10-12 — 0.4.7 用户文档与发行说明整理

- README改为产品入口：严格协议/平台矩阵、固定版本可信下载、首次登录、两类菜单、安全升级/备份恢复、资源与已知限制
- 同步安装/运维/发布说明，修正把完整shell引导称为零写入dry-run的歧义；无产品、版本、依赖pin或workflow变化
- [原README](docs/README_HISTORY_20261012.md)与[原发布说明](docs/RELEASE_PREPARATION_HISTORY_20261012.md)归档保留。下列“未发布/候选”属于对应历史时点；实际公开状态以[Releases](https://github.com/ForceMind/V-UI/releases)为准，不在提交前预填发布成功

## 2026-10-12 — 0.4.7 产品代码已正常进入主线（未发布）

- [PR #35](https://github.com/ForceMind/V-UI/pull/35) 正常合并的固定产品代码基线为 `02d8038d5c06301cd81fb5ee1c776ce53b8bd4b7`，tree `4f0d20027bdbda02c73f03c4d76d7425a7c650ea`；PR #28–34 的代码历史均已包含，不表示每个 stack PR 自身都显示 merged
- 网页后台、包内菜单、全局受管菜单及低资源软件工作已整合；VMess 新行拒绝原因与 HTTPUpgrade 有界重发/全部连接排空的质量修复保留严格证据门槛。主线八组/11 jobs/119 steps 全 attempt 1，四目标新包与19项资产技术组合已核，详见[主线收口](docs/MAINLINE_OPERATIONS_CLOSURE_20261012.md)
- 产品版本仍为 0.4.7；真实 root/systemd 资格仍只属于 f509 原 run，整机/24h、160/320 MiB 工程预算及后续六主题分别保留。未创建 tag/Release、晋升附件或操作用户主机
- 后续本轮仅文档收口的准确 CI/最终主线包，以承载 PR 账本为准，不在文档中循环追写自身 SHA

## 2026-10-12 — 合并前集成候选记录（历史，未发布）

以下保留当时的候选快照；其中“当前主线/未合并/待验”指记录时状态，不替代上方已验产品代码基线。

- 同一候选沿历史继承 PR #28–33 的低资源软件修复、后台安全中心修正、服务用户菜单和受管系统菜单；`VERSION` 仍为 `0.4.7`。这些 PR 仍未合并，主线保持 `a6aa84d`，完成范围见[集成矩阵](docs/INTEGRATED_OPERATIONS_CANDIDATE.md)
- 低资源部分保留流式完整读取、私有文件缓存生命周期、GNU allocator 和状态轮询优化及恢复保护；后台把不支持的主机安全控制明确为只读说明，保留键盘和重复导航回归。包内非 root 菜单提供状态、安装记录、显式完整校验及可信本地候选准备
- 全局 `sudo /usr/local/sbin/v-ui` 须由管理员从完整独立可信 kit 显式安装 root-owned 控制组件；默认 `install.sh` 不添加此入口。systemd 提供启停/重启、停服备份、恢复、候选激活/代码回退及中断恢复；OpenRC 仅查询与纯候选准备，拒绝启停及依赖停服的数据写动作。CURRENT 切换不更新 root-owned 系统组件，详见[受管控制契约](docs/MANAGED_OPERATIONS.md)
- [PR #33](https://github.com/ForceMind/V-UI/pull/33) 的文档基线 `09f2cf4ec39adfbb345d8aa40b94558c64c93936` 已完成普通八组、11 jobs、119 steps 全部 attempt 1 与 9 个原始 artifact 核验；真实 root/systemd 资格仍只属于 `f50942f` 的 [run 38203515936](https://github.com/ForceMind/V-UI/actions/runs/38203515936)，11 个必需阶段含 cleanup，且自有资源清理确认。没有 09f2 root 重验，也不把这些旧结果转移给本次新 head
- 本次测试修复将 VMess 两客户端 CA/SNI 的被动 2 秒轮询替换为既有有界拒绝证据收集器；保持同一新日志行上的真实 x509/指定原因、零应用送达、无 DIRECT、停进程后的送达检查及失败清理。本地合成 RED 证明旧调用方不满足该重试契约，不证明历史真实网络失败的唯一原因。本次新 head 的独立审查、普通八组与同提交原件仍待完成，不预填未来 SHA 或通过结论
- 历史 VMess 原因缺失、root harness 首次失败及 unchanged-code 重跑保持原判，见[受管候选收口](docs/MANAGED_OPERATIONS_CLOSURE_20261012.md)。[低资源收口](docs/LOW_RESOURCE_CLOSURE_20261011.md)的大数据用例达到 512 MiB、零余量；真实 1 vCPU/512 MiB 整机、24 小时完整负载、160/320 MiB 工程预算、其他平台真实 root/init、跨版本/schema 迁移与真实断电恢复仍未获资格
- 保持已验收协议边界、固定核心 pin 与四 Linux 目标；不扩展 UDP/DNS、SNI 能力或网络范围，XHTTP/HTTPUpgrade 公开导出仍阻断。当前发布聚合为 [19 项资产](docs/RELEASING.md#发布资产)；`publish=false` 仍会创建 Draft Release 并上传，不是 dry-run。本次未合并 master 或创建 tag/Release，未向 Release 上传或晋升资产，也未操作用户主机

以下历史条目保留当时的候选、待验收与失败状态，不覆盖上述集成候选进展。

## 2026-10-06 — 0.4.7 打包范围说明修正（发布准备）

- 修正打包 UI 的 Xray REALITY 警告：Xray 组合仍未验收、不能公开导出；sing-box REALITY/Vision 的既有有界验收按兼容矩阵说明，保留原条件与成功提示
- MANIFEST 的 `protocol_profile` 改为累计 sing-box 导出范围说明并指向 `docs/COMPATIBILITY.md`；新增真实 `prepare()`、合成构建产物 MANIFEST 与实际 deployment 包清单回归
- 旧 `a21e31e1df4fd36a6994da780c29d051374279a9` 的八组 CI 和 13 项资产/四目标 ZIP 字节核验保留；套件因展示范围说明过时而被后续修正候选取代，不是摘要或来源篡改。新候选/主线各八组及新最终套件核验仍须独立完成，详见[发布准备更正](docs/RELEASING.md#047-打包范围说明更正2026-10-06)
- VERSION/main.py 仍为 0.4.7；不改变协议、导出、编辑行为、核心 pin 或应用 UDP 范围，XHTTP/HTTPUpgrade 公开阻断保留；未执行发布、上传、tag、附件晋升或部署

## 2026-10-06 — XHTTP 刻画收口与 0.4.7 范围冻结

[PR #25 XHTTP 刻画](docs/XHTTP_CHARACTERIZATION_CLOSURE_048.md)已正常合并至签名 master `66dbe70cfa86fe140fa1b69d3896244ab17a0e3c`；最终候选 `f7996c579418d1ffe5df06fc12677cf22a42e034` 与主线 tree 均为 `80ad474cfdd159dcc603a14b4a1c9d24427494e7`，独立审查、候选/主线各八组、11 jobs、全部步骤 attempt 1 成功。仅测试/文档刻画，产品 `VERSION` 保持 `0.4.7`；sing-box 1.14.2 不支持 XHTTP，固定 Mihomo HTTPUpgrade URI 有传输缺口，公开 XHTTP/HTTPUpgrade 导出仍阻断。最终链路 101 项、独立 HY2 8/TUIC 8、真实核心与 Chromium 分别验收；首次 CI 和本地失败完整保留。

产品 0.4.7 范围已冻结，当前进入[发布准备](docs/RELEASING.md)。本次最终文档提交的准确 CI 与同提交四目标附件核验以对应 PR/发布准备证据为准，本文不预先声明通过。截至 2026-10-06 本次检查，未新建 tag/Draft Release/公开 Release、晋升附件或生产部署；先完成 0.4.7 交付决定，再进入独立 UDP/DNS 实现阶段。

以下旧条目保留当时的候选、待验收与失败状态；最终 PR #25 结论以上述收口记录为准。

## 2026-10-06 — REALITY v0.4.7 主线收口与 XHTTP 刻画启动

REALITY/Vision v0.4.7 已由 [PR #24](https://github.com/ForceMind/V-UI/pull/24) 正常合并至签名 master `6b049262457b259c602c5e74be296ef52780c462`，最终候选 `70cc2f4f7dc4349c7ecffbc33fc088f51b8651fa` 与主线 tree 均为 `316f0159e3ae3d7362022d9c9ac61bc0afa867c1`。独立审查完成，准确候选八组/11 jobs/全部步骤 attempt 1 成功；准确主线八组/11 个最新 jobs/全部步骤成功，其中链路首次继承 VMess/Mihomo CA 用例缺少必需 x509 日志，unchanged-code attempt 2 取得真实原因后通过，其余七组 attempt 1。该重跑不表示旧被动日志轮询不稳定性已永久修复。真实链路 89 项、独立 HY2 8/TUIC 8 和 Chromium 完整流程已分别验收，详见[收口记录](docs/REALITY_VISION_CLOSURE_047.md)。

当前获准推进 **v0.4.8 XHTTP 刻画前置**，产品 `VERSION` 仍为 `0.4.7`。范围仅固定 Xray 26.3.27 服务端 → Mihomo 1.19.32 原生 YAML/实际 URI provider，显式 `stream-one`/TLS/h2/Chrome、空 flow、单假 UUID、明确 SNI/Host/path、HTTP/TCP。sing-box 1.14.2 不支持 XHTTP；三格式/双客户端公共契约不存在，公开导出保持阻断。HTTPUpgrade 单独记录固定 Mihomo URI 导入缺口，不能替代 XHTTP；当前准确提交的真实 CI 验收仍待完成，见[刻画边界](docs/XHTTP_CHARACTERIZATION_048.md)。

以下 REALITY 候选条目保留当时状态，不覆盖上述收口。

## 0.4.7 — REALITY / Vision（集成候选）

- 独立 Draft PR #24；固定 sing-box 1.14.2 / Mihomo 1.19.32、VLESS/direct TCP/精确 Vision、单 UUID/short ID、显式 SNI、Chrome，公私钥配对验证与隐藏编辑
- 裸前置 a44b5ce 八组/11 jobs/全部步骤 attempt 1，通过 82 项真实链路与独立 HY2 8/TUIC 8；首次 6776950 强求伪装 HEADERS 的 9 个失败保留，见[阶段契约](docs/REALITY_VISION_047.md)
- 严格三格式、秘密安全编辑、REALITY 证书排除、公开链路与 Chromium/损坏恢复为本次最终门槛；独立审查、准确候选/主线八组仍待完成。无 tag/Release/部署/附件晋升

## 2026-10-06 — TUIC v0.4.6 主线收口

TUIC v0.4.6 已由 [PR #22](https://github.com/ForceMind/V-UI/pull/22) 正常合并至 `df8a980beb682a981d72e42760705f1831cacf9b`，候选/主线 tree `f68098e398cb7ac29e2e1e809b8f741bb3c30533` 相同。准确候选八组/11 jobs/全部步骤 attempt 1 成功；准确主线八组/11 jobs/全部步骤成功，其中 deployment 首次上游 403 后 unchanged-code attempt 2 通过，其余七组 attempt 1。真实链路 75 项、独立 HY2 8/TUIC 8 与 Chromium 完整流程分别通过，详见[收口记录](docs/TUIC_CLOSURE_046.md)。

以下 TUIC 候选条目保留当时状态，不覆盖上述收口。

## 0.4.6 — TUIC v5/TLS（候选，最终集成验收待完成）

- 独立 [Draft PR #22](https://github.com/ForceMind/V-UI/pull/22)，固定官方 sing-box 1.14.2 / Mihomo 1.19.32，单 UUID/密码对、明确验证 SNI、服务端 ALPN 恰为 h3、原生 QUIC/默认拥塞、零 RTT 关闭
- 三格式为固定客户端非官方 TUIC URI 约定、Mihomo YAML、sing-box JSON；不是官方通用 URI 标准，保留客户端凭据/验证语义，不导出服务端材料。仅 HTTP/TCP；sing-box `network: tcp`，Mihomo TUIC 硬编码 UDP 能力，省略无效 `udp: false`，应用 UDP 未验收
- UUID/密码分别空输入新建生成、编辑保留，普通响应继承 PR #23 allowlist，特权 `/editor` 仅保留手工证书路径字符串；高级导入草稿保留或拒绝，不静默降格后公开导出
- 裸前置 `21cb0bc721dd4f5e4d172d7602c8135f2f04db91` 八组/11 jobs/全部步骤 attempt 1 成功，[链路 69 项](https://github.com/ForceMind/V-UI/actions/runs/37356266391)含双客户端分别错误 UUID/密码/CA/SNI 的真实原因、零目标送达、无 DIRECT
- 正常 merge-forward `7c380d7c9d7948f4e1992cbb5404b805904a6b57` 继承安全 master `8e0d0746`；当前重建不复用工作区回退前丢失的本地证据，runtime/browser EPERM 不算通过
- 公开订阅、实际 URI provider 导入、托管证书完整生命周期、Chromium 创建/取消/编辑/刷新/再打开/导出/损坏后停机恢复为本次集成门槛。独立审查、八组 exact-head、授权正常 merge、八组 exact-master 仍待完成；无 tag/Release、附件晋升或部署，详见[TUIC 契约](docs/TUIC_046.md)

## 2026-10-06 — 普通节点响应安全修复主线收口

- [PR #23](https://github.com/ForceMind/V-UI/pull/23) 正常合并至签名 master `8e0d07463e59b52856f55fa33346a760a38b4705`，tree `fda9f9d8a26dd21bdf0e441ab5d9bbc7ec0dbdd8`，来源候选 `ae415ea5ce4879a2e8a9cf52e8a933136087e1cd`
- 独立源码审查、八组准确候选和八组准确主线成功；最终 11 jobs/全部步骤 attempt 1 成功。普通 discovery 371 项（含 80 项明确 skip）、激活真实链路 63 项、托管 HY2 8 项及 Chromium 响应/证书卡/编辑/导出/恢复分别验证，见[安全收口](docs/INBOUND_RESPONSE_CLOSURE_20261006.md)
- 普通响应不回传秘密/原始配置/服务端材料路径；特权编辑路径字符串、必要客户端导出凭据保留。只使用合成凭据，不宣称真实泄露事件；无生产轮换、发布或部署

## 2026-10-06 — v0.4.5 HY2 主线收口

- [PR #20/#21](docs/HYSTERIA2_CLOSURE_045.md) 正常合并最终 master `838c66d9974dd9f3a944641a2e9e03cc200e0bbe`，tree `e12287d8ebbea233142d58191ee5141a0a49a17a`；最终八组/11 jobs/全部步骤 attempt 1 成功，真实链路 63 项与托管 HY2 8 项分别通过
- PR #20 来源候选 `c9d45aac7b8e6951e231d3ca41a9eb8507638510` 已完成独立审查/候选验收；首次合并 `dbf1cfbe` 的继承 Trojan/gRPC TLS 原因日志失败保留。PR #21 来源 `5ee7e35` 仅修复有界真实原因收集，保持零目标请求、无 DIRECT 和 x509 断言
- 首次裸前置 `6daff89e` 日志不足、第二前置 `e1800367` 链路 58 项通过但 ACME DNS TCP/UDP 端口碰撞，以及 PR #21 portable 初次 API rate limit 失败/attempt 2 成功均保留，不改写为首次成功。无 tag/Release、附件晋升或部署

以下原安全候选及 HY2 候选条目完整保留当时状态；“待完成”不覆盖以上已完成收口，也不证明当前 TUIC 通过。


## 2026-10-06 — 普通节点响应凭据收敛（安全修复候选）

- 修复共用 serializer 在已鉴权普通列表/创建/更新时回传原始 settings/stream_settings 的问题，覆盖统一接口与 Xray/sing-box 旧别名；改为元数据、凭据存在状态和托管证书适用性允许列表
- 普通响应不返回 UUID、协议/obfs 密码、REALITY 私钥、导入未知配置或服务器证书/密钥路径；这是旧管理客户端响应契约的有意破坏性收窄，见[API](docs/API.md)
- 特权 `/editor` 原有手工证书路径字符串能力保留，秘密不返回；数据库、核心应用、明确授权导出与备份不改写
- 仅有临时 SQLite/合成凭据的复现与回归；不宣称真实泄露事件，没有生产轮换或部署。候选准确提交独立审查与八组 CI、正常合并后的八组主线 CI 分别验收

## 0.4.5 — Hysteria2/TLS（候选，最终验收待完成）

- 从已验收 v0.4.4 gRPC 主线开始独立 [Draft PR #20](https://github.com/ForceMind/V-UI/pull/20)，固定 sing-box 1.14.2 / Mihomo 1.19.32、四目标 Linux、40 项 ToClash 和发布边界不变。
- 仅单密码、明确验证 SNI、原生 QUIC 默认值；标准 `hysteria2://` 编码密码、`sni` / `insecure=0`，Mihomo YAML、sing-box JSON 无损映射。仅 HTTP/TCP 负载，Mihomo `udp: false`、sing-box `network: tcp`；QUIC UDP 不等于应用 UDP。
- 新增可选 Hysteria2 Password，空输入在创建时生成、编辑时保留；编辑响应不回传秘密，新 HY2 不默认写入带宽/Chrome。既有高级/obfs 草稿保留或在无法表达时拒绝，严格公开导出不放开 obfs、hopping、带宽、ALPN/uTLS 覆盖、TUIC 或未知字段。
- 共用托管证书、续期失败保留旧材料和停止核心 `CORE_STOPPED_PENDING_APPLY`；新增真实浏览器创建/取消/编辑/刷新/再打开/导出与故意损坏后的停机恢复门槛。
- 安装器新增可重复 `--node-udp-port`（1024–65535），与 TCP 独立；新安装双栈 bind 预检、升级人工核对所有权、精确端口/协议确认、不自动启用防火墙。声明不持久保存、不创建节点，后续运行须再次传入。
- 准确前置 `e18003670c6469489c7a63413be0a3f9bd77cf0b` 的[真实链路](https://github.com/ForceMind/V-UI/actions/runs/37293701022)通过 58 项测试，双客户端实际 HTTP 与错误密码/CA/SNI 有真实认证/x509、零目标送达和无 DIRECT。首次 `6daff89e` 缺日志失败保留；第二前置 ACME 因 DNS TCP/UDP 测试端口碰撞失败，夹具预留修复已通过 4 项本地回归，准确候选 ACME 重跑仍待完成，不能写成八组全绿。
- 当前独立审查、最终集成 exact-head 八组、授权正常 merge 与 exact-master 八组仍待完成；未创建 tag/Release、部署或晋升当前附件。完整证据见[HY2 契约](docs/HYSTERIA2_045.md)。

## 2026-10-05 — v0.4.4 gRPC 主线收口

- [PR #19](https://github.com/ForceMind/V-UI/pull/19) 正常合并至 `84729dfc53165003e7d459a5d56621ce89ba497c`；候选 `240edf23af8a12b2cbd71114fe65c693290e39f2` 与合并 tree 同为 `200f8b61ac6decc4fb11384c5d8d162f1f1bdcdc`，来源分支保留。
- 独立审查、八组 exact-candidate 与八组 exact-master 成功；最终主线 11 个 job、每一步成功。普通 discovery 298 项 OK（含 68 项明确环境 skip），激活真实链路 53 项通过，真实 Chromium、托管证书、安装/四目标门槛分别完成。skip 不作通过。
- gRPC Lite 限制不变，真实 x509 证据不等于及时向调用者返回 TLS 错误；第一次失败和前置通过保留。此阶段无 tag、Draft Release、公开 Release、部署或附件晋升。详见[gRPC 收口](docs/VLESS_GRPC_CLOSURE_044.md)。

以下 v0.4.4 候选条目保留编写当时的状态；“待完成”不覆盖以上已完成主线收口。

## 0.4.4 — VLESS/gRPC/TLS（候选，最终验收待完成）

- 从已验收的 v0.4.3 WS 主线开始独立 gRPC 版本；FastAPI/SQLite、40 项 ToClash、四目标 Linux、固定依赖/核心和发布边界不变。
- 固定官方 sing-box 1.14.2 未含 `with_grpc`，实际使用 gRPC Lite；Mihomo 1.19.32 不变。前置提交 `a0205fe545fabd958fe7aa80835a3ec6abeada92` 的真实链路通过 45 项测试，首次 `008608a` 两个 x509 文本断言失败仍保留在[阶段记录](docs/VLESS_GRPC_044.md)。
- 候选新增仅 sing-box/VLESS/gRPC/TLS 的严格 URI/Base64、Mihomo 和 sing-box 导出；单 UUID、空 flow、明确 SNI、正常证书校验，ALPN 省略或仅 h2，Chrome fingerprint 独立可选。
- service_name 使用 `[A-Za-z0-9._-]{1,128}` 字面字符串，保留大小写及 `.`/`..`；拒绝路径/query/百分号转义/空白/Unicode/类型强转和未知 transport/TLS/authority/header/timer/multi-mode 字段，不靠编辑静默清除导入选项。
- 前置双客户端真实 HTTP/h2、四种独立 Chrome/ALPN 组合、边界 service、错误 UUID/CA/SNI/service/case 均有证据；失败目标无请求、无 DIRECT。测试专用 HTTP/2 诊断证明 sing-box 真实 x509 拒绝，但 Lite 调用者可能超时，不承诺及时错误传播。
- 共用编译器/编辑器/托管证书，保留隐藏 UUID、受支持 ALPN、证书绑定和停止核心 `CORE_STOPPED_PENDING_APPLY`；集成门槛覆盖三格式、浏览器创建/取消/编辑/刷新/再打开/恢复和续期。
- 仅新增 HTTP/TCP：Mihomo `udp: false`、sing-box 出站 `network: tcp`。不新增 authority/Host 白名单、核心重编译、反代、Xray gRPC、HY2/TUIC 或依赖更新。
- 最终独立审查、准确候选八组 CI、授权正常合并及准确主线八组 CI 仍待完成；前置通过不能代替集成验收。本阶段未晋升当前附件、创建 tag/Release 或部署。

## 2026-10-05 — v0.4.3 WebSocket 主线收口

- [PR #18](https://github.com/ForceMind/V-UI/pull/18) 正常合并至 `master` `1b3ec40cd3bb640246d12afa104db0aec08ce336`；准确候选 `f9dfa611edcf5946bb4c8ae3cee59118d36930e9` 与合并 tree 均为 `7f7e2df30774f614ecfe6989f22fbf8447d842e5`，来源分支保留。
- 最终主线八组工作流、11 个 job 和每一步均成功，独立审查已完成；无 queued/running/skipped 计作成功。普通测试 263 项通过（50 项环境 skip 另计），真实 loopback 37 项、激活 Chromium 与证书/安装/四目标门槛独立通过。
- 已验收 sing-box VLESS/WS/TLS、单 UUID、空 flow、明确 SNI/验证证书、严格 path 和可选 DNS-style Host，三格式无损导出。Host 是客户端元数据，服务端不做 Host 白名单；不同合法 Host 接受与非法 Host 输入拒绝分别记录。
- ALPN 省略或仅 http/1.1、Chrome 独立可选，仅 HTTP/TCP；错误 UUID/CA/SNI/path 双客户端拒绝且无 DIRECT，保留真实 x509 证据；浏览器/证书/UUID/停机恢复完成。
- 本地 netlink/socket 环境阻断不写成运行通过，真实证据来自准确候选及最终 master CI。本阶段未创建 tag、Draft Release、公开 Release 或部署，也未晋升 WS 候选附件；历史 v0.4.2 套件未被替换。详见[WS 收口记录](docs/VLESS_WS_CLOSURE_043.md)。

## 2026-10-05 — v0.4.2 主线收口

- PR #1–#13、#15–#17 共 16 个 PR 正常合并至 `master` `0225ce4b1301e70068421e54c409b303d45cf812`，tree `1a642d38bbd55d8cd12ebfabdbd421624a7a08f3`；PR #14 排除。
- 最终主线八组最新工作流及 11 个 job 成功，四目标 Linux 附件摘要/清单/源码与版本核验完成。没有 Draft Release、新版本 tag、公开 Release 或部署。
- 这是候选阶段之后的状态更新；以下历史条目保留当时的候选描述与验收边界。来源见[主线收口记录](docs/MAINLINE_CLOSURE_20261005.md)。

## 0.4.2 — VMess/TCP/TLS（候选）

- 新增 sing-box VMess/TCP/TLS strict public export：Mihomo YAML、VMess URI/Base64、sing-box JSON。
- 仅接受单 UUID 用户、TCP、TLS、证书校验与明确 SNI；未知字段、非 TCP、关闭 TLS 明确拒绝。
- 新增真实 sing-box VMess 服务端 + Mihomo/sing-box 客户端 loopback，覆盖正确 UUID、错误 UUID、错误 CA/SNI 与 DIRECT 失败回退检查。
- 正常 merge-forward 继承 PR16/PR15/PR13/PR12 修复与三 cipher 双客户端 Shadowsocks TCP/UDP 验收。
- 修复入站编辑和证书卡片两处 VMess/TLS 托管证书选择器缺失，新增前端/API 正反回归和真实浏览器创建、取消、编辑、刷新、UUID 保留、三格式导出与停机恢复。
- 既有 VMess 负向用例补齐 sing-box 客户端的错误 UUID/CA/SNI；要求目标无请求、无 DIRECT 回退，两个客户端均保留真实 x509 CA/SNI 失败证据。
- 当前入口文档对齐 v0.4.2 候选，最终结果以 exact-head 全组 CI 为准，未公开发布。

## 0.4.1 — Shadowsocks AEAD 候选

- 正常 merge-forward 继承 PR15/PR13/PR12 已验收修复，当前文档和安装示例对齐候选版本。
- 保留三种 AEAD cipher 的 strict 导出和固定真实客户端配置检查，以及 method 编辑时的密码保护。
- 补齐三种既有 cipher 的双客户端真实 TCP/UDP 正向及错误密码/错误 method 拒绝用例，要求目标不收到失败请求且不 DIRECT 回退。

## 0.4.0 — Trojan/TCP/TLS 候选

- 补齐合入后的协议默认安全模式回归：Trojan 省略/空/null security 仍按 TLS 保护续期；只有替换两条手工材料路径才可解除绑定。VLESS none/REALITY 与空 profile 语义保留。
- 正常合入已验收的 PR #13 节点编辑与 PR #12 Linux 安装修复；当前安装、发布和文档索引示例统一跟随 VERSION，并增加防漂移回归。
- 新增 sing-box Trojan/TCP/TLS strict public export：Mihomo YAML、Trojan URI/Base64、sing-box JSON。
- 单密码用户、TLS/SNI/证书校验、可选 ALPN/Chrome fingerprint 经过固定客户端验证。
- 真实 sing-box 服务端 + Mihomo 客户端 loopback 验证正确密码连通、错误密码拒绝、错误 CA/SNI 拒绝且不回退 DIRECT。
- 托管证书、自动续期和证书页面绑定扩展到 Trojan/TLS 节点。
- 未验证的 Xray Trojan、WS/gRPC Trojan 等继续明确拒绝，不随本版本放开。

## 0.3.2 — 节点编辑修复候选

- 合入已验收的 PR #12 Linux 安装修复，保留依赖 PR 链与发布边界。
- 修复托管 TLS 节点切换 `none` / `REALITY` 后被隐藏证书选择改回 TLS，以及非 TLS 解绑错误要求证书路径的问题。
- 保留 TLS 手工解绑保护、秘密保留和核心/协议锁定；空 profile 不会意外解除续期。
- 增加实际 Vue/Chromium、固定核心与临时 CA 的创建、编辑、取消、刷新、再编辑、TLS 导出和停机恢复回归；该编辑测试不扩大协议支持范围。

## 0.3.1 — Linux 可移植安装与发布链

- Linux 安装回归修复：OpenRC HTTP-01 在 bind 前设置 IPv6-only；新安装双栈预检 HTTP-01/默认节点端口；firewalld 仅处理明确的活动接口 zone，歧义时保留现有规则并等待人工核对。

- 安装器从 Ubuntu 24.04/amd64 白名单改为检测发行版、CPU、libc、init、包管理器和防火墙能力。
- 支持 x86_64 / ARM64 与 glibc / musl 四种目标运行包，运行服务使用固定便携 CPython 3.12 和 hash-locked wheels。
- sing-box 按 glibc/musl 选择官方对应构建；Xray 按 CPU 架构选择固定官方构建。
- systemd 与 OpenRC 分别使用受管服务后端；主面板保持非 root。
- 安装前检查 TCP 80、面板端口和默认节点端口。UFW/firewalld 只有用户明确确认后才修改；自定义 nftables/iptables 和云安全组仅提示人工处理。
- 在线 `install.sh --version` 自动检测目标并下载对应 Release 包。
- 正式发布门槛增加 portable Linux matrix；四个目标包必须来自同一 exact-head 提交的已验收 artifact，发布阶段不重新编译。


## 0.3.0 — 正式发布准备

本条记录代码目标版本，公开发布日期由正式Release动作确定，不把候选CI完成时间写成已公开发布。

### 新增

- 单管理员认证、会话撤销、持久限流、默认管理鉴权与独立只读订阅。
- 双核心安全配置应用、候选校验、手动停启与恢复状态。
- ToClash固定参考集成，完整Mihomo配置、40项服务目录、自定义DNS/规则与持久分流工作区。
- Certbot HTTP-01图形化签发、测试/正式隔离、自动续期、到期与任务状态、面板热更新、TLS节点绑定。
- Ubuntu24.04 amd64一键受管安装，非root服务、systemd自启和HTTP-01 socket、首次证书和管理员引导。
- 固定依赖离线套件、完整清单/摘要、备份恢复、升级失败保护及人工受门槛约束的正式发布流程。
- 用户、证书、运维、API、兼容、安全、贡献与发布文档。

### 修复与收口

- 不再使用mock登录或公开管理/订阅凭据出口。
- 不再把无节点/未知组合静默导出成DIRECT，也不把生成器测试当成真实兼容性证明。
- 移除被隔离站点导入时写入安装目录的副作用；主机防火墙操作不再假报成功。
- 核心固定版本字段经实际二进制核验；旧笼统REALITY兼容声明不作为支持承诺。
- 证书签发与消费者应用状态分离，续期失败不覆盖旧材料，不自动启动手动停止的核心。

### 已知边界

公开导出与实际链路首轮仅覆盖sing-box/VLESS/TCP/TLS单用户、空flow、验证证书。其他协议、UDP、DNS-01/通配符、ACME泛化provider、Docker/ARM64和任意YAML导入不在本版本验收范围。

历史各阶段提交与CI见[迭代记录](docs/ITERATIONS.md)。
