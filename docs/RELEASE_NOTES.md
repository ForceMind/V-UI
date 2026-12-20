# V-UI 0.4.32

**v0.4.32 正式发布**

## 订阅与节点

- 订阅页收到其他标签页的退出通知后立即清除已显示的地址。重新聚焦时复核登录状态，迟到的签发响应不能重新显示已清除的地址。
- 创建或更换地址时若断网、超时或响应不完整，请先核对订阅记录。更换可能已经生效，旧地址可能失效。列表无法找回新地址，确认后才能再次签发。
- 已拿到地址但列表刷新失败时，仍可复制或隐藏地址。请求超过 15 秒会提示超时。
- 从节点进入订阅后可直接返回原节点和筛选。节点已变更时不会按旧记录选中。

## 远程维护

面板与终端优先列出未撤销且未到期的授权，分别显示链接和会话状态。180 天日常维护链接可在原有效期内复用，核心维护链接仍为一次性。管理员撤销后，链接和已有会话一并失效。

## 验收范围

产品代码冻结于 [c84bf1f](https://github.com/ForceMind/V-UI/commit/c84bf1f74021e87fb8a93c9d5544e49d95faac94)。本版采用非浏览器验收，**浏览器未验证**。退出时清除订阅地址、换址响应丢失、列表超时和节点返回均使用合成 DOM 验证。

隔离验收覆盖新装、17 个公开旧版升级和四个 Linux 目标。从 [v0.4.31](https://github.com/ForceMind/V-UI/releases/tag/v0.4.31) 升级后核对账号、节点、原订阅内容、证书、DNS、YAML 和上游。另验证 200 条较新的撤销记录不会遮住仍有效的 180 天授权，原链接可再次使用，撤销后新旧会话均失效。

## 0.4.31 历史说明

**v0.4.31 正式发布**

## 系统 Python 更新后恢复维护

如果终端菜单无法查询状态或创建授权，请由管理员运行 `v-ui doctor`。命令会核对安装记录和受管文件，并检查远程维护接口。修复不请求重启面板或代理核心。

当系统 Python 的路径未变、只有解释器摘要改变时，命令通过本机 APT 索引核对已安装版本、架构、软件包摘要和包内解释器字节。通过后先保存仅 root 可读的旧记录，再原子更新解释器摘要并尝试启动维护服务。该记录不能用于还原业务数据。

自动修复限受支持的 Debian/Ubuntu 软件包布局及受管 systemd 安装。精确版本无法取得、出现其他文件变化或安装锁冲突时会停止。请按[维护说明](https://github.com/ForceMind/V-UI/blob/v0.4.31/docs/MANAGED_OPERATIONS.md#开发版维护自检)核查，不要删除安装记录。旧版本尚无此命令。

## 验收范围

产品代码冻结于 [5802afd](https://github.com/ForceMind/V-UI/commit/5802afd7d1460af3fcb075da666b86416f78380e)。本版采用非浏览器验收，**浏览器未验证**。

隔离验收覆盖新装、从 16 个公开旧版升级和四个 Linux 目标。从 [v0.4.30](https://github.com/ForceMind/V-UI/releases/tag/v0.4.30) 升级时核对账号、节点、订阅、证书、DNS、YAML、上游及维护授权。新装和升级后均检查修复期间的 HTTPS 转发、两个核心的进程身份、维护会话恢复，以及安装锁冲突和未知文件变更时拒绝修复。

## 0.4.30 历史说明

**v0.4.30 正式发布**

新增服务器一键诊断。受管 systemd 升级在提交前中断时，可自动回退到原版本。

## 一键诊断

管理员和持有诊断权限的维护会话可查看服务、核心身份、域名解析、监听、防火墙、TLS 和登录页响应。面板无法打开时，使用终端菜单 **10**。本机探测无法证明公网可达。 [诊断说明](https://github.com/ForceMind/V-UI/blob/v0.4.30/docs/OPERATIONS.md#开发版一键诊断)

## 升级中断恢复

受管 systemd 升级在停服后备份。若工作进程在提交前中断，监护进程会等待遗留进程退出，再按事务恢复原版本、配置和证书绑定，核对原服务的 HTTPS。不会自动用备份覆盖整个业务数据库。

从 v0.4.29 升级时，旧维护服务只记录通用失败。先核对原任务、当前版本和服务，再决定是否重试。整机断电、监护进程同时终止或恢复未确认时，保留备份和事务记录，通过终端检查。 [恢复说明](https://github.com/ForceMind/V-UI/blob/v0.4.30/docs/OPERATIONS.md#开发版远程升级失联恢复)

## 验收范围

本版冻结于 [289aff2](https://github.com/ForceMind/V-UI/commit/289aff2b6efd02eccce627b395e19e2cd2c72f53)。隔离验收覆盖新装和 15 个公开旧版的保数据升级。[v0.4.29 升级中断测试](https://github.com/ForceMind/V-UI/actions/runs/50220087360/job/154886213222) 在新版本激活后中断升级，确认原服务自动恢复，核对账户、节点、订阅、证书、DNS 材料、YAML 和上游，再重试升级。浏览器未验证。

## 0.4.29 历史说明

## 180 天维护链接可跨会话使用

180 天普通维护链接可在新会话中重复使用。已签发、已兑换且仍有效的链接也适用，重新连接沿用原截止时间和权限。管理员撤销后，原链接和所有相关会话会立即拒绝后续请求。短期链接及含代理核心权限的链接仍只能兑换一次。 [维护说明](OPERATIONS.md#远程维护)

**升级说明**

正常升级保留账户、节点、有效订阅、证书、DNS 私有材料和 YAML 草稿。已兑换的有效普通 180 天维护链接无需重新签发。请妥善保管原链接，如有泄露请立即撤销。恢复备份仍会撤销维护授权。

**验收范围**

产品冻结于 [451c641](https://github.com/ForceMind/V-UI/commit/451c641af32620d470cd9c3d0b02c197d6f91a3c)。安装矩阵覆盖隔离新装和 14 个公开旧版升级。v0.4.28 升级场景核对业务数据、新旧 Root 来源、维护链接复用和撤销后两个会话均失效。四目标应用包的准确来源以本版标签和 RELEASE.json 为准。

本版采用并行非浏览器验收。浏览器未验证。

## 0.4.28 历史说明

本版更新面板与终端维护流程，加入 Cloudflare DNS-01 首装选项及限定范围的 HTTPUpgrade 分享。

- 管理员可从总览和节点管理进入创建、分享与订阅流程。分享向导支持复制和下载，订阅仍按授权和客户端格式提供。
- YAML 草稿提供检查、应用、回退状态和原操作重试。证书按使用位置显示签发、绑定和实际生效状态。部分失败保留旧材料及原位置重试。维护断线后按原任务编号查回结果。
- 终端维护菜单缩短常用路径并显示恢复入口。首次安装加入 Cloudflare DNS-01 选项。真实 Cloudflare 整机签发仍待验收。
- HTTPUpgrade 仅支持已验收条件下的 Mihomo YAML 分享。D2 UDP 双跳仍为受阻实验，产品 UDP 中转保持关闭。 [HTTPUpgrade 范围](HTTPUPGRADE_MIHOMO_PROFILE.md) · [D2 草稿](https://github.com/ForceMind/V-UI/pull/167)

本版产品冻结于 [c06351c](https://github.com/ForceMind/V-UI/commit/c06351c681a3f38014abc3170e72af6d56fc11b3)。安装矩阵覆盖隔离新装、从公开 v0.4.27 升级及其他 12 个公开旧版升级。v0.4.27 升级复核账户、节点、有效订阅、旧证书绑定记录及材料、DNS 私有材料、YAML 草稿及来源、已导入上游和新旧 Root 来源。正式应用来源以此 Release 的标签及 RELEASE.json 为准。

本版采用并行非浏览器验收。浏览器未验证。真实 Cloudflare 整机签发待验。

## 0.4.27 历史说明

管理员可在上游节点面板预览 3x-ui 与 x-ui 的分享链接，再显式导入受支持的节点。预览逐项说明不支持的格式或参数。上游仍须通过既有协议与路由验证，UDP 中转保持关闭。 [主线集成与验收](https://github.com/ForceMind/V-UI/pull/185) · [上游配置](CONFIGURATION.md)

一键安装 CI 使用只读令牌查询固定核心及旧版发布元数据。公开安装脚本和附件仍通过匿名 HTTPS 下载并校验摘要。

从公开 v0.4.26 保数据升级到 v0.4.27 已通过。验收对照账户、节点、实际订阅、证书绑定、DNS 私有材料、保存的 YAML 计划和原始输入，并核对新旧 Root 来源。主线九组 Actions 通过，一键安装在同一轮通过全部 14 项，四个 Linux 目标均来自同一发布提交。浏览器未验证。 [正式发布](https://github.com/ForceMind/V-UI/releases/tag/v0.4.27) · [一键安装验收](https://github.com/ForceMind/V-UI/actions/runs/45371977272/attempts/3)

## 0.4.26 历史说明

v0.4.26 将 P5 已验收的 XHTTP 分享纳入正式发行。管理员可为 Xray VLESS 入站选择验证 TLS、Stream One 并显式启用 h2，再通过单节点分享或授权订阅交付 Mihomo YAML 和 VLESS URI。使用单 UUID、空 flow、Chrome 及明确的 SNI、Host 和规范 Path。 [主线验收](https://github.com/ForceMind/V-UI/pull/169) · [XHTTP 使用范围](XHTTP_PUBLIC_PROFILE.md)

- 固定官方 Xray 26.3.27 与 Mihomo 1.19.32 验证 HTTP/TCP。两种实际导出均验证了真实转发，以及错误 UUID、CA、SNI、Path、Host、mode 的拒绝和零应用送达。
- 含 XHTTP 节点的 sing-box JSON 导出会明确拒绝。编辑器无法保真的旧高级配置保留原值并拒绝本次编辑。HTTPUpgrade 保留刻画，D2 UDP 双跳保留受阻草稿，产品 UDP 中转保持关闭。 [D2 草稿](https://github.com/ForceMind/V-UI/pull/167)
- 公开 v0.4.25 的保数据升级已通过。临时 systemd 验收核对账户、节点、订阅、证书、DNS 私有材料、保存的 YAML 计划及原始输入，并回读新旧 Root 来源记录。通过结果和四目标同源证据见 [主线验收](https://github.com/ForceMind/V-UI/pull/171)。浏览器未验证。

应用 v0.4.26 已公开。本版发布后，短入口曾固定其安装器和整份校验清单。 [正式发布](https://github.com/ForceMind/V-UI/releases/tag/v0.4.26) · [发布记录](RELEASING.md#当前稳定版)

## 0.4.25 历史说明

本版将已集成的 P4 YAML 应用流程纳入发行。管理员可私有合并两份 YAML，在解决冲突、保存并检查草稿后，显式应用到正在运行的受管 sing-box。应用后回读实际运行修订。启动失败或协调进程中断时，按持久事务恢复原配置、启停意图和流量。 [P4 主线验收](https://github.com/ForceMind/V-UI/pull/162) · [YAML 应用契约](YAML_APPLICATION_CONTRACT.md)

- 本轮支持静态节点和分组、已有可表达的规则及严格出口约束。受保护流量仍按计划拒绝未获授权的目标，应用失败会保留原流量路径。
- 检查记录绑定已保存修订、节点来源、地址及运行身份。记录过期或来源变化后需要重新检查，应用结果未知时沿用原幂等标识回读。
- 新增 YAML 运行上下文的私有备份与读取门槛。保存第三版状态后，缺少对应读取能力的旧版本会拒绝该数据。数据库已写入新节点或证书且与旧配置不一致时，专用离线恢复会拒绝该组合。

升级验收固定公开 v0.4.24 的应用源 `8b8d7cf82e55609a205455b351f659eb9de91974`，在临时 systemd 环境核对配置、账户、节点、订阅、代理草稿、证书与 DNS 私有材料。旧版和候选的 Root 来源记录分别回读。准确候选的四目标制品、新装及旧版升级证据见路线图。浏览器未验证。 [路线图](https://github.com/ForceMind/V-UI/blob/main/ROADMAP.md) · [公开 v0.4.24](https://github.com/ForceMind/V-UI/releases/tag/v0.4.24)

## 0.4.24 历史说明

[v0.4.24](https://github.com/ForceMind/V-UI/releases/tag/v0.4.24) 已正式发布。应用、独立组件和短入口的来源分别记录。[发布规范](RELEASING.md#当前稳定版)

- 新增 systemd 受管的独立核心选择、更新与回退，保留原配置、节点、证书和运行/停止意图。更新只接受与实际应用来源、目标及兼容合同相符的官方组件，先校验、备份，再切换和验证。
- Xray 26.10.21 的默认策略会拒绝通过节点访问部分私网及保留地址，包括服务器回环地址。升级确认会提示这一差异；如果业务依赖这些目标，请保留当前 Xray。组件保留这项上游限制，原内置版本不自动更换。
- 新增终端独立核心维护授权和维护页面的持久任务。Root 最后校权；提交结果未知时只查询同一个请求；旧普通授权不自动取得核心写权限。
- 严格导出和本机连接凭据继续核对已应用配置与原授权。使用独立核心时，还会核对实际运行的制品是否与受管选择一致；无法核验时拒绝交付。
- 远程双域备份停服前保存恢复上下文。中断后不会重做备份，面板停服时由 Root 菜单18恢复原服务状态；数据恢复撤销旧会话，完成后需重新登录和授权。
- 升级矩阵覆盖公开 v0.4.23，验证既有 DNS 数据和原配置保留。独立核心组件通过单独的协议资格和发布门禁。浏览器未验证。

真实验收、兼容范围和历史失败见[路线图](https://github.com/ForceMind/V-UI/blob/main/ROADMAP.md)及[核心契约](https://github.com/ForceMind/V-UI/blob/main/docs/CORE_UPGRADE_CONTRACT.md)。

准确应用源 `8b8d7cf82e55609a205455b351f659eb9de91974` 通过十组 Actions、32 个 job、四目标、新装和九个旧版升级。新组件的 x86_64 GNU 协议验收覆盖 27 套件、165 个方法。[集成验收](https://github.com/ForceMind/V-UI/pull/158)

## 0.4.23 历史说明

本版新增 Cloudflare DNS-01 与通配符证书管理，保留原配置、账户、节点、订阅与证书。版本公开状态、下载及准确来源以[官方 Release](https://github.com/ForceMind/V-UI/releases/tag/v0.4.23)为准；本说明描述功能和验收边界，不代替公开发行记录。

## 用户改变

- 证书页新增管理员Cloudflare DNS-01凭据、单域名或根域+一级通配符申请、续期与具体连接域名绑定。Token只写不显示，保存只核对Zone，不证明写权限。
- 旧HTTP、DNS单域和DNS通配符可同根共存；证书身份/profile关联不可静默改变，续期保留具体SNI，换证书保留原协议、UUID、传输及未知字段，停止核心不自动启动。
- 遗留验证记录可仅清理own TXT；未知写入不靠一次空查询假判成功，显式无残留核对记录为人工确认，不重签。
- DNS私有备份含凭据、历史修订和journal，使用新kind`backup-dns01-v1`；0600 ZIP没有加密。恢复后profile禁用待验证，auto_renew偏好保持，旧会话/订阅/维护授权撤销规则保持。

## 安装、升级和回退

DNS配置从已经安装、可管理员登录的面板开始。初装仍默认HTTP-01，需要80端口条件；本版不提供绕过首次安装的新入口。通俗步骤见[DNS-01指南](https://github.com/ForceMind/V-UI/blob/main/docs/DNS01_CLOUDFLARE.md)。

受支持升级会复用有效DNS面板绑定的已应用旧revision，不重签或改联系人；同ID待应用状态保留期望值和错误，不晋升为已应用。期望/已应用ID冲突或材料损坏时拒绝混用。旧用户、节点、订阅、证书和代理设置保护继续保留。

含DNS数据不能使用旧运行时回退，真实旧22 reader会拒绝DNS新备份kind；受支持activate/restore/在线维护在切换前核对读取能力。不要改kind、删除数据库或移除材料来绕过。原维护授权可使用既有材料，未扩大为DNS凭据、签发/续期设置或清理权限。

## 验收与限制

源码实现、三块应用及安装控制兼容独审已收口。早期单元/夹具错误和固定Pebble DNS传输假设失败均保留，工具下载HTTP504的两次运行未进入测试，不能补记通过。局部真实CA成功、失败流和旧reader拒绝也不能代替新版本准确全量资格。来源与运行链接集中在[契约记录](https://github.com/ForceMind/V-UI/blob/main/docs/DNS01_CLOUDFLARE_CONTRACT.md#候选与验收状态)和[路线图](https://github.com/ForceMind/V-UI/blob/main/ROADMAP.md)。

正式发布只晋升准确main已通过九组Actions/21个job、四目标构建、新装与八旧版升级的同源材料，并核对每workflow最新run/attempt、每个必要step和10角色收据。发行记录列出准确来源和运行链接；旧失败不能改判，旧提交的成功不能补齐新来源。官方短入口在新版公开并独立验证后切换，生产升级由管理员另行发起。

浏览器、真实Cloudflare账号、手机、物理512MiB整机与24小时稳定性未验证。有效中转UDP、XHTTP/HTTPUpgrade公开导出、固定核心和单上游边界不扩大，Go迁移继续暂缓。

## v0.4.22历史全文

上一版完整说明保留在[已收口文档提交59fc1cc](https://github.com/ForceMind/V-UI/blob/59fc1cce15df8da850dd0a13d58b4efe6879a6be/docs/RELEASE_NOTES.md)，原发布源说明见[固定应用提交558687a](https://github.com/ForceMind/V-UI/blob/558687a76cd29f4e4735284926eb05bf6664472e/docs/RELEASE_NOTES.md)。[维护分享发布记录](https://github.com/ForceMind/V-UI/blob/main/docs/MAINTENANCE_SHARE_0422.md)保留其独立发布、入口与升级证据，旧资产不覆盖。
