#!/usr/bin/env bash
# Verify the installer dispatch with isolated paths and no host service operations.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
host_os=$(uname -s)
fixture=$(mktemp -d "$repo/.install-mode-test.XXXXXXXX")
trap 'rm -rf -- "$fixture"' EXIT
mkdir -p "$fixture"/{bin,systemd,scripts,x-ui/bin}
printf 'v3.11.0-zh.7\n' >"$fixture/VERSION"
printf 'panel\n' >"$fixture/x-ui/x-ui"
printf 'core\n' >"$fixture/x-ui/bin/xray-linux-amd64"
(cd "$fixture"; sha256sum x-ui/x-ui x-ui/bin/xray-linux-amd64 >SHA256SUMS)
touch "$fixture/scripts/zh-helpers.sh" "$fixture/scripts/zh-provision.sh"
cat >"$fixture/scripts/zh-migrate.sh" <<'SH'
migrate_existing() {
    printf '迁移入口\n'
    return "${MIGRATION_STATUS:-0}"
}
SH
cat >"$fixture/bin/systemctl" <<'SH'
#!/usr/bin/env bash
case "$*" in
    'show x-ui.service --property=LoadState --value')
        printf '%s\n' "${LOAD_STATE:-}"
        exit "${SHOW_STATUS:-0}" ;;
    'cat x-ui.service') exit "${CAT_STATUS:-1}" ;;
    *) printf '意外的 systemctl 调用：%s\n' "$*" >&2; exit 91 ;;
esac
SH
printf '#!/usr/bin/env bash\ncase $1 in -s) echo Linux;; -m) echo x86_64;; esac\n' >"$fixture/bin/uname"
for tool in flock runuser; do printf '#!/usr/bin/env bash\nexit 0\n' >"$fixture/bin/$tool"; done
chmod +x "$fixture/bin/"*

# Exercise the packaged dispatch and fresh-install guards up to the first action.
awk '/^    if ! command -v openssl / {exit} {print}' "$repo/install.sh" |
    sed -e '/^(( EUID == 0 ))/d' -e "s|/usr/local/x-ui|$fixture/old-app|g" \
        -e "s|/usr/local/bin/x-ui|$fixture/local-cli|g" -e "s|/usr/bin/x-ui|$fixture/upstream-cli|g" \
        -e "s|/etc/x-ui|$fixture/old-db|g" -e "s|/etc/default/x-ui|$fixture/env|g" \
        -e "s|/etc/systemd/system|$fixture/systemd|g" -e "s|/run/systemd/system|$fixture/systemd|g" \
        -e "s|/run/x-ui-zh-lite.lock|$fixture/lock|g" >"$fixture/install.sh"
cat >>"$fixture/install.sh" <<'SH'
    printf '新装入口\n'
else
    printf '更新入口\n'
fi
SH
export PATH="$fixture/bin:$PATH"

check() {
    local expected="$1" text="$2" output status=0
    shift 2
    output=$("$@" 2>&1) || status=$?
    if [[ $status != "$expected" || $output != *"$text"* ]]; then
        printf '安装分流验证失败：%s（退出 %s）\n%s\n' "$text" "$status" "$output" >&2
        return 1
    fi
    [[ $status == 0 || $output != *'新装入口'* ]]
}

check 0 新装入口 env LOAD_STATE=not-found SHOW_STATUS=1 bash "$fixture/install.sh"
check 0 新装入口 env LOAD_STATE=not-found bash "$fixture/install.sh" --port 4567
check 0 迁移入口 env LOAD_STATE=loaded bash "$fixture/install.sh"
check 1 '不能同时指定' env LOAD_STATE=loaded bash "$fixture/install.sh" --postgres
check 17 迁移入口 env LOAD_STATE=loaded MIGRATION_STATUS=17 bash "$fixture/install.sh"
check 1 '服务状态无法安全处理' env LOAD_STATE=masked bash "$fixture/install.sh"
check 1 '无法确认现有 x-ui 服务状态' env SHOW_STATUS=1 bash "$fixture/install.sh"
check 1 '发现已有 x-ui 服务' env LOAD_STATE=not-found CAT_STATUS=0 bash "$fixture/install.sh"
mkdir "$fixture/old-db" "$fixture/old-app"
check 1 '发现已有面板或保留的数据' env LOAD_STATE=not-found bash "$fixture/install.sh"
touch "$fixture/old-app/.zh-lite-version"
check 1 '发现已有中文版' env LOAD_STATE=loaded bash "$fixture/install.sh"
mv "$fixture/old-app/.zh-lite-version" "$fixture/old-app/.zh-lite-migration"
check 1 '发现已有中文版' env LOAD_STATE=loaded bash "$fixture/install.sh"
check 0 迁移入口 env SHOW_STATUS=1 bash "$fixture/install.sh" --migrate
check 0 迁移入口 env SHOW_STATUS=1 bash "$fixture/install.sh" --update
mv "$fixture/old-app/.zh-lite-migration" "$fixture/old-app/.zh-lite-version"
check 0 更新入口 env SHOW_STATUS=1 bash "$fixture/install.sh" --update
if ln -s "$fixture/missing" "$fixture/old-app/.zh-lite-migration" 2>/dev/null &&
   [[ -L $fixture/old-app/.zh-lite-migration ]]; then
    mv "$fixture/old-app/.zh-lite-version" "$fixture/previous-version"
    check 1 '发现已有中文版' env LOAD_STATE=loaded bash "$fixture/install.sh"
fi
printf '通过安装自动分流、恰当拒绝与显式更新入口验证。\n'

online="$fixture/online"
mkdir -p "$online/app" "$online/bundle/3x-ui-zh-lite" "$online/"{primary,fallback,custom}
# Replace the marker directory and allow the unreadable-file fixture to force the sudo read.
sed -e "s|/usr/local/x-ui|$online/app|g" \
    -e "s| /tmp /var/tmp;| \"$online/primary\" \"$online/fallback\";|" \
    -e 's/\[\[ -r \$version_file \]\]/[[ -r $version_file \&\& ${TEST_VERSION_READABLE:-yes} == yes ]]/' \
    "$repo/install-online.sh" >"$online/installer.sh"
cat >"$online/bundle/3x-ui-zh-lite/install.sh" <<'SH'
#!/usr/bin/env bash
printf 'package %s\n' "$*" >>"$ONLINE_FIXTURE/trace"
location=${BASH_SOURCE[0]%/*}
location=${location%/*}
printf '%s\n' "${location%/*}" >"$ONLINE_FIXTURE/unpack-base"
printf '已进入安装包。\n'
SH
(cd "$online/bundle/3x-ui-zh-lite"; sha256sum install.sh >SHA256SUMS)
tar -czf "$online/package.tar.gz" -C "$online/bundle" 3x-ui-zh-lite
read -r digest _ < <(sha256sum "$online/package.tar.gz")
revision=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
printf 'v3.11.0-zh.10 %s %s\n' "$digest" "$revision" >"$online/manifest"
export ONLINE_FIXTURE="$online"
cat >"$fixture/bin/curl" <<'SH'
#!/usr/bin/env bash
set -eu
while (( $# > 1 )); do
    if [[ $1 == --output ]]; then output=$2; shift 2; else shift; fi
done
case $1 in
    https://raw.githubusercontent.com/ForceMind/V-UI/3x-ui-zh-lite/packages/stable.txt)
        printf 'manifest\n' >>"$ONLINE_FIXTURE/trace"
        cat "$ONLINE_FIXTURE/manifest" ;;
    https://raw.githubusercontent.com/ForceMind/V-UI/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/packages/3x-ui-v3.11.0-zh.10-linux-amd64.tar.gz)
        printf 'archive\n' >>"$ONLINE_FIXTURE/trace"
        cp "$ONLINE_FIXTURE/package.tar.gz" "$output"
        location=${output%/*}
        printf '%s\n' "${location%/*}" >"$ONLINE_FIXTURE/download-base" ;;
    *) exit 92 ;;
esac
SH
cat >"$fixture/bin/sudo" <<'SH'
#!/usr/bin/env bash
if [[ $1 == cat && $2 == -- && $3 == "$ONLINE_FIXTURE/app/.zh-lite-version" ]]; then
    printf 'sudo-version\n' >>"$ONLINE_FIXTURE/trace"
    exec "$@"
fi
[[ $1 == bash ]] || exit 93
exec "$@"
SH
cat >"$fixture/bin/df" <<'SH'
#!/usr/bin/env bash
set -eu
[[ $1 == -Pk && $2 == -- ]] || exit 94
case $3 in
    "$ONLINE_FIXTURE/primary")
        free=${PRIMARY_KIB:-1048576}
        if [[ -f $ONLINE_FIXTURE/download-base && $(<"$ONLINE_FIXTURE/download-base") == "$3" ]]; then
            free=${PRIMARY_AFTER_DOWNLOAD_KIB:-$free}
        fi ;;
    "$ONLINE_FIXTURE/fallback") free=${FALLBACK_KIB:-1048576} ;;
    "$ONLINE_FIXTURE/custom") free=${CUSTOM_KIB:-1048576} ;;
    *) exit 95 ;;
esac
printf 'Filesystem 1024-blocks Used Available Capacity Mounted on\n'
printf 'test 5000000 0 %s 0%% %s\n' "$free" "$3"
SH
chmod +x "$fixture/bin/"{curl,sudo,df}
unset TMPDIR

: >"$online/trace"
check 0 '已进入安装包' bash "$online/installer.sh"
[[ $(<"$online/trace") == $'manifest\narchive\npackage ' ]]
[[ $(<"$online/download-base") == "$online/primary" && $(<"$online/unpack-base") == "$online/primary" ]]

printf 'v3.11.0-zh.10\n' >"$online/app/.zh-lite-version"
for layout in native migrated; do
    if [[ $layout == migrated ]]; then touch "$online/app/.zh-lite-migration"; fi
    : >"$online/trace"
    check 0 '已是当前渠道版本 v3.11.0-zh.10' env PRIMARY_KIB=0 FALLBACK_KIB=0 bash "$online/installer.sh"
    [[ $(<"$online/trace") == manifest ]]
done

: >"$online/trace"
check 0 '已是当前渠道版本 v3.11.0-zh.10' env TEST_VERSION_READABLE=no bash "$online/installer.sh"
[[ $(<"$online/trace") == $'manifest\nsudo-version' ]]

printf 'v3.11.0-zh.9\n' >"$online/app/.zh-lite-version"
: >"$online/trace"
check 0 '已进入安装包' bash "$online/installer.sh"
[[ $(<"$online/trace") == $'manifest\narchive\npackage --migrate' ]]
rm "$online/app/.zh-lite-migration"
: >"$online/trace"
check 0 '已进入安装包' bash "$online/installer.sh"
[[ $(<"$online/trace") == $'manifest\narchive\npackage --update' ]]

: >"$online/trace"
check 0 '已进入安装包' bash "$online/installer.sh" --port 4567
[[ $(<"$online/trace") == $'manifest\narchive\npackage --port 4567' ]]
: >"$online/trace"
check 0 '下载及校验通过' bash "$online/installer.sh" --verify-only
[[ $(<"$online/trace") == $'manifest\narchive' ]]

printf 'invalid\n' >"$online/app/.zh-lite-version"
: >"$online/trace"
check 1 '已有中文版版本标记无效' bash "$online/installer.sh"
[[ $(<"$online/trace") == manifest ]]
if [[ $host_os == Linux ]]; then
    mv "$online/app/.zh-lite-version" "$online/app/invalid"
    ln -s "$online/app/invalid" "$online/app/.zh-lite-version"
    : >"$online/trace"
    check 1 '已有中文版版本标记类型异常' bash "$online/installer.sh"
    [[ ! -s $online/trace ]]
fi
printf '通过公开入口自动更新、同版跳过下载与显式参数验证。\n'

rm "$online/app/.zh-lite-version" "$online/download-base" "$online/unpack-base"
: >"$online/trace"
# The mocked 207 MiB /tmp can store the download, but its remaining space is too small for extraction.
check 0 "改用 $online/fallback 解包" env PRIMARY_KIB=$((207 * 1024)) PRIMARY_AFTER_DOWNLOAD_KIB=7000 bash "$online/installer.sh"
[[ $(<"$online/download-base") == "$online/primary" && $(<"$online/unpack-base") == "$online/fallback" ]]
[[ $(<"$online/trace") == $'manifest\narchive\npackage ' ]]
[[ -z $(find "$online/primary" "$online/fallback" -mindepth 1 -print -quit) ]]

check 0 '已进入安装包' env TMPDIR="$online/custom" PRIMARY_KIB=0 FALLBACK_KIB=0 bash "$online/installer.sh"
[[ $(<"$online/download-base") == "$online/custom" && $(<"$online/unpack-base") == "$online/custom" ]]

check 0 '已进入安装包' env TMPDIR="$online/custom" CUSTOM_KIB=0 PRIMARY_KIB=0 bash "$online/installer.sh"
[[ $(<"$online/download-base") == "$online/fallback" && $(<"$online/unpack-base") == "$online/fallback" ]]

: >"$online/trace"
check 1 '临时目录空间不足或不可写' env PRIMARY_KIB=0 FALLBACK_KIB=0 bash "$online/installer.sh"
[[ $(<"$online/trace") == manifest ]]

: >"$online/trace"
check 1 '没有可写的临时目录能解包' env PRIMARY_AFTER_DOWNLOAD_KIB=0 FALLBACK_KIB=0 bash "$online/installer.sh"
[[ $(<"$online/trace") == $'manifest\narchive' ]]
[[ -z $(find "$online/primary" "$online/fallback" "$online/custom" -mindepth 1 -print -quit) ]]
printf '通过临时目录回退、空间不足时退出及清理验证。\n'
