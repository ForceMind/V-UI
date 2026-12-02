#!/usr/bin/env bash
set -euo pipefail
umask 077

die() { printf '在线安装错误：%s\n' "$*" >&2; exit 1; }

make_work_dir() {
    local required_kib=$1 base available
    for base in "${TMPDIR:-}" /tmp /var/tmp; do
        [[ -d $base && -w $base ]] || continue
        available=$(LC_ALL=C df -Pk -- "$base" 2>/dev/null | awk 'NR == 2 {print $4}') || continue
        [[ $available =~ ^[0-9]+$ ]] && (( available >= required_kib )) || continue
        mktemp -d -- "$base/x-ui-zh.XXXXXXXX" 2>/dev/null && return 0
    done
    return 1
}

channel=stable
mode=install
verify_only=0
app=/usr/local/x-ui
version_file=$app/.zh-lite-version
version_pattern='^v3\.11\.0-zh\.[1-9][0-9]{0,8}$'
if (( $# == 0 )); then
    if [[ -L $version_file || ( -e $version_file && ! -f $version_file ) ]]; then
        die '已有中文版版本标记类型异常。'
    fi
    if [[ -f $version_file ]]; then mode=update; fi
fi
case ${1:-} in
    --help|-h) printf '3X-UI 中文版\n无参数时自动识别新装、原版迁移和中文版更新。\n空白主机安装可指定 --port 端口、--postgres、--fail2ban、--ssl 域名或 IPv4。\n保留已有配置迁移：--migrate\n仅下载并校验：--verify-only\n'; exit 0 ;;
    --update) mode=update; shift ;;
    --migrate) mode=migrate; shift ;;
    --verify-only) verify_only=1; shift ;;
esac
if [[ $mode == update && ${1:-} == --dev ]]; then channel=dev; shift; fi
[[ $(uname -s) == Linux && $(uname -m) == x86_64 ]] || die '当前安装包适用于 Linux x86_64。'
for program in curl sha256sum tar df awk mktemp gzip wc; do
    command -v "$program" >/dev/null || die "系统缺少 $program。"
done

repo=https://raw.githubusercontent.com/ForceMind/V-UI
fetch=(curl --proto '=https' --proto-redir '=https' --fail --location --silent --show-error --retry 3 --connect-timeout 15)
release=$("${fetch[@]}" --max-time 45 --max-filesize 256 "$repo/3x-ui-zh-lite/packages/$channel.txt") \
    || die "暂时无法读取$([[ $channel == dev ]] && printf '开发版' || printf '稳定版')安装包清单。"
IFS=' ' read -r version digest revision extra <<< "$release" || die '安装包清单格式错误。'
[[ -z ${extra:-} && $version =~ $version_pattern && $digest =~ ^[0-9a-f]{64}$ && $revision =~ ^[0-9a-f]{40}$ ]] \
    || die '安装包清单中的版本、摘要或提交不合法。'

if [[ $mode == update && -f $version_file ]]; then
    if [[ -r $version_file ]]; then
        installed_version=$(<"$version_file")
    else
        installed_version=$(sudo cat -- "$version_file") || die '无法读取已有中文版版本。'
    fi
    [[ $installed_version =~ $version_pattern ]] || die '已有中文版版本标记无效。'
    if [[ $installed_version == "$version" ]]; then
        printf '已是当前渠道版本 %s。\n' "$version"
        exit 0
    fi
fi

max_archive_bytes=104857600
work=$(make_work_dir "$(( max_archive_bytes / 1024 ))") \
    || die '临时目录空间不足或不可写。请检查 /tmp、/var/tmp 及自定义 TMPDIR。'
unpack_dir=
trap 'rm -rf -- "$work"; if [[ -n $unpack_dir ]]; then rm -rf -- "$unpack_dir"; fi' EXIT
archive="$work/3x-ui-${version}-linux-amd64.tar.gz"
printf '正在下载 3X-UI 中文版 %s。\n' "$version"
"${fetch[@]}" --max-time 600 --max-filesize "$max_archive_bytes" --output "$archive" "$repo/$revision/packages/${archive##*/}" \
    || die '安装包下载失败。'
printf '%s  %s\n' "$digest" "$archive" | sha256sum --check --strict --quiet || die '安装包 SHA-256 校验失败。'
unpacked_bytes=$(gzip -dc -- "$archive" | wc -c) || die '无法读取安装包的解压大小。'
# Leave space for filesystem block rounding and directory metadata.
required_kib=$(( (unpacked_bytes + 1023) / 1024 + 8192 ))
unpack_dir=$(make_work_dir "$required_kib") \
    || die "没有可写的临时目录能解包。解包至少需要 $(( (required_kib + 1023) / 1024 )) MiB 可用空间。"
if [[ ${unpack_dir%/*} != "${work%/*}" ]]; then
    printf '下载目录剩余空间不足或不可写，改用 %s 解包。\n' "${unpack_dir%/*}"
fi
tar -xzf "$archive" -C "$unpack_dir" || die '解包失败。'
path="$unpack_dir/3x-ui-zh-lite/install.sh"
if (( verify_only )); then
    [[ -s $path ]] || die '安装脚本未打入安装包。'
    (cd "$unpack_dir/3x-ui-zh-lite"; sha256sum --check --strict --quiet SHA256SUMS) || die '解包后的文件校验失败。'
    printf '安装包 %s 下载及校验通过。\n' "$version"
    exit 0
fi
if [[ $mode == update && -f $app/.zh-lite-migration ]]; then mode=migrate; fi
case $mode in
    install) exec </dev/null ;;
    update) set -- --update "$@" ;;
    migrate) set -- --migrate "$@" ;;
esac
if (( EUID == 0 )); then bash "$path" "$@"; else sudo bash "$path" "$@"; fi
