#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
case "$(uname -m)" in
  aarch64|arm64) ;;
  *) echo "仅支持 Linux ARM64，请检查 uname -m。" >&2; exit 1 ;;
esac
chmod 700 . ./xray
./xray version || { echo "压缩核心无法运行，请保留错误信息。" >&2; exit 1; }
if [ ! -f config.json ]; then
  printf '传输方式 [1 XHTTP / 2 RAW+Vision，默认 1] '
  read -r choice
  case "$choice" in 1|''|xhttp) mode=xhttp;; 2|raw) mode=raw;; *) echo "选择无效"; exit 1;; esac
  printf '监听 TCP 端口 [8443] '
  read -r port
  printf 'REALITY 目标域名 [www.microsoft.com] '
  read -r sni
  addr=$(echo "${SSH_CONNECTION:-}" | cut -d ' ' -f 3)
  case "$addr" in *:*) addr='';; esac
  printf '客户端连接的路由器 IPv4 或域名 [%s] ' "$addr"
  read -r host
  sh inbound.sh "$mode" "${port:-8443}" "${sni:-www.microsoft.com}" "${host:-$addr}"
else
  echo '使用已有 config.json。'
fi
echo '即将前台运行，按 Ctrl+C 停止。'
exec sh inbound.sh run
