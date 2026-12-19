#!/bin/sh
set -eu
umask 077
case "$(uname -m)" in
  aarch64|arm64) ;;
  *) echo '需要 ARM64 Linux 内核。' >&2; exit 1 ;;
esac
dest=/root/v-in
if [ -e "$dest" ]; then
  if [ -f "$dest/start.sh" ] && [ -f "$dest/xray" ] && [ -f "$dest/inbound.sh" ]; then
    echo '检测到已有安装，跳过下载。'
    exec sh "$dest/start.sh"
  fi
  echo "$dest 已存在，未覆盖。请检查目录。" >&2
  exit 1
fi
pkg=$(mktemp /tmp/v-in.XXXXXX)
trap 'rm -f "$pkg"' EXIT
trap 'exit 1' HUP INT TERM
wget -O "$pkg" https://raw.githubusercontent.com/ForceMind/V-UI/router-cli-lite/router-cli/v-in-arm64.tar.gz
echo "4e38fd635f274cfaa8ac2961f19791da396a39fa447215bad522b8ebc552eec5  $pkg" | sha256sum -c -
mkdir "$dest"
tar -xzf "$pkg" -C "$dest"
rm -f "$pkg"
trap - EXIT HUP INT TERM
exec sh "$dest/start.sh"
