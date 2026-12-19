#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
die() { echo "$*" >&2; exit 1; }
case ${1-} in
  run) exec ./xray run -c config.json ;;
  raw|xhttp) mode=$1 ;;
  *) die "用法: sh inbound.sh raw|xhttp 端口 REALITY目标域名 客户端连接地址，或 sh inbound.sh run" ;;
esac
[ "$#" = 4 ] || die "缺少端口、目标域名或连接地址"
port=$2 sni=$3 host=$4
case $port in ''|0*|*[!0-9]*|??????*) die "端口无效";; esac
[ "$port" -le 65535 ] || die "端口超出范围"
for name in "$sni" "$host"; do
  case $name in ''|*[!a-zA-Z0-9.-]*|[.-]*|*..*|*[-.]) die "请使用 ASCII 域名或 IPv4 地址";; esac
done
[ ! -e config.json ] || die "已有 config.json，拒绝覆盖"
mkdir .creating || die "创建中或存在残留目录 .creating"
trap 'rm -f .creating/config.json; rmdir .creating' EXIT
trap 'exit 1' INT TERM HUP
[ ! -e config.json ] || die "已有配置"
id=$(./xray uuid | tr -d '\r')
keys=$(./xray x25519 | tr -d '\r')
private=$(echo "$keys" | sed -n 's/^PrivateKey: *//p')
public=$(echo "$keys" | sed -n 's/^Password[^:]*: *//p')
[ "${#id}" = 36 ] && [ "${#private}" = 43 ] && [ "${#public}" = 43 ] || die "请检查 Xray 版本"
sid=$(./xray uuid | tr -d '-' | cut -c1-16)
[ "${#sid}" = 16 ] || die "无法生成 shortId"
if [ "$mode" = raw ]; then
  flow=',"flow":"xtls-rprx-vision"'
  extra=''
  query='type=tcp&flow=xtls-rprx-vision'
else
  flow=''
  extra=',"xhttpSettings":{"path":"/'$sid'","mode":"auto"}'
  query="type=xhttp&path=%2F$sid&mode=auto"
fi
cat >.creating/config.json <<EOF
{
 "inbounds":[{"listen":"0.0.0.0","port":$port,"protocol":"vless",
  "settings":{"clients":[{"id":"$id"$flow}],"decryption":"none"},
  "streamSettings":{"network":"$mode","security":"reality",
   "realitySettings":{"target":"$sni:443","serverNames":["$sni"],"privateKey":"$private","shortIds":["$sid"]}$extra}}],
 "outbounds":[{"protocol":"freedom"}]
}
EOF
./xray run -test -c .creating/config.json
mv .creating/config.json config.json
echo "请私密保存客户端链接："
echo "vless://$id@$host:$port?encryption=none&security=reality&sni=$sni&fp=chrome&pbk=$public&sid=$sid&$query"
