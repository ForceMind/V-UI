# OpenWrt 单入站

## ARM64 在线试用

在 OpenWrt 的 root 终端执行，需能访问 GitHub Raw。首次安装会校验下载包，在 /root/v-in 创建配置并前台运行。再次执行复用已有安装。终端未提供 SSH 连接信息时，手动填写路由器局域网 IPv4。脚本不修改防火墙或自启设置。

```sh
( f=$(mktemp) && trap 'rm -f "$f"' EXIT && wget -O "$f" https://raw.githubusercontent.com/ForceMind/V-UI/router-cli-lite/router-cli/install.sh && sh "$f" )
```

离线重启用 `sh /root/v-in/start.sh`。压缩核心 4,185,364 字节，未在 ARM64 路由器上运行验证。仅支持本目录脚本生成的配置。

核心源自 [Xray-core v26.11.9](https://github.com/XTLS/Xray-core/tree/v26.11.9)，按 [MPL-2.0](https://github.com/XTLS/Xray-core/blob/v26.11.9/LICENSE) 提供。将同目录 lite.go.txt 作为 lite.go 放到该版本源码根目录，使用 Go 1.27.5 和 UPX 5.3.1 构建。仅 Windows 回环测试有专用测试端口规则。

```sh
CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go build -trimpath -ldflags '-s -w -buildid=' -o lite-arm64 lite.go
upx --best --lzma -o xray lite-arm64
```

## 官方未裁剪核心手动安装
仅传 xray 和 inbound.sh。仓库其他文件、面板、数据库、geo 数据和 ZIP 都不用传。每个目录保存一个配置，启动时只运行一个 Xray 前台进程。

## 离线准备

在路由器执行 `uname -m` 和 `df -k /root`。aarch64 小端内核使用 [Xray v26.11.9 ARM64](https://github.com/XTLS/Xray-core/releases/download/v26.11.9/Xray-linux-arm64-v8a.zip)，在电脑解压。ZIP 的 SHA256 为 `64ed6858982a7f5eb85d88b811089063bd4f17561f4c8f44e0f1dc8e6f6430be`。该核心静态链接，不需要另装 libc。若为 armv7l，改用同版本 linux-arm32-v7a。其他架构先核实。

在电脑上将脚本和解压出的 xray 放在同一目录。替换路由器地址，首次安装到新目录，避免覆盖已有文件。

```sh
ssh root@192.168.1.1 'mkdir -m 700 /root/v-in'
scp -O xray inbound.sh root@192.168.1.1:/root/v-in/
```

## 路由器终端

```sh
cd /root/v-in
chmod 700 xray
./xray version
sh inbound.sh xhttp 8443 www.example.com 192.168.1.1
sh inbound.sh run
```

创建命令的最后两项分别换成路由器可以直连的 TLS 1.3、HTTP/2 目标域名和客户端可达的路由器 IPv4 或域名。目标端口固定 443，避免指回本入站。使用空闲 TCP 端口，监听所有 IPv4 接口。脚本不改防火墙。联网、DNS、时间和端口可达性需要自行满足。

如选 RAW + Vision，将创建命令换成 `sh inbound.sh raw 8443 www.example.com 192.168.1.1`。XHTTP 使用 auto，不带 Vision。创建后立即私密保存 vless 链接，导入支持对应传输和 REALITY 的客户端。脚本拒绝覆盖 config.json。Ctrl+C 停止，再执行 run 可复用配置。退出 SSH 可能停止服务。

## 容量与验证记录

ARM64 裸核心 32,964,732 字节，脚本 2,115 字节，测试配置 457 或 492 字节。使用固件自带 BusyBox sh、sed、tr、cut、dirname 和常规文件命令。按首次直传、同文件系统重命名估算，文件峰值约 31.44 MiB，另留文件系统和闪存回收空间。ARMv7 裸核心 34,537,596 字节。10 MB 无法容纳上述核心。避免同时保存压缩包和解压文件。

两种模式均通过 Git Bash 创建、Xray 配置检查、非法端口和重复创建拒绝测试。Windows 同版核心按链接参数建立客户端，测试副本将监听和 TLS 目标限定本机，并仅为本地 HTTP 测试端口添加回环放行规则，两种模式均收到预期响应。交付配置使用默认出站规则。未在实机运行，实际 RAM、闪存占用和公网连通性待实机验证。
