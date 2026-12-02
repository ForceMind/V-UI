#!/usr/bin/env bash
# All certificate and ACME operations below are isolated mocks.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
fixture=$(mktemp -d "$repo/.certificate-test.XXXXXXXX")
trap 'rm -rf -- "$fixture"' EXIT
export fixture HOME=$fixture/home
mkdir -p "$HOME/.acme.sh" "$fixture/cert/ip" "$fixture/cert/example.com" "$fixture/cert/other.example.com"
export xui_cert_root=$fixture/cert
printf original-cert > "$fixture/cert/ip/fullchain.pem"
printf original-key > "$fixture/cert/ip/privkey.pem"
source "$repo/scripts/zh-helpers.sh"
xui_migrated() { return 0; }
[[ $(xui_certificate_root) == /root/cert ]]
xui_migrated() { return 1; }
[[ $(xui_certificate_root) == /etc/x-ui-managed-certs ]]
sed -n '/^is_domain()/,/^}/p' "$repo/scripts/zh-ops.sh" > "$fixture/functions.sh"
sed -n '/^certificate_list_names()/,/^ssl_cert_issue_for_ip()/p' "$repo/scripts/zh-ops.sh" | sed '$d' >> "$fixture/functions.sh"
source "$fixture/functions.sh"
LOGI() { printf '信息：%s\n' "$*"; }
LOGE() { printf '错误：%s\n' "$*" >&2; }
show_menu() { return 0; }
restart() { printf 'restart\n' >>"$fixture/revoke-trace"; }
# Run the actual xui_cli confirmation using an isolated working directory and panel CLI.
cd() {
    if [[ $1 == /usr/local/x-ui ]]; then builtin cd "$fixture"; else builtin cd "$@"; fi
}
xui_service_exec() {
    case "$1 $2" in
        'setting -getCert')
            printf 'settings\n' >>"$fixture/revoke-trace"
            if (( $# > 2 )); then printf '警告：已忽略参数 true\n'; fi
            if [[ -f $fixture/fail-settings ]]; then
                printf '获取证书文件失败\n'
            fi
            if [[ -f $fixture/fail-readback && -f $fixture/reset-written ]]; then return 72; fi
            if [[ -f $fixture/fail-readback-output && -f $fixture/reset-written ]]; then
                printf '获取证书文件失败\ncert: \nkey: \n'
                return 0
            fi
            printf 'cert: %s\nkey: %s\n' "$(cat "$fixture/panel-cert")" "$(cat "$fixture/panel-key")"
            ;;
        'cert -reset')
            printf 'reset\n' >>"$fixture/revoke-trace"
            [[ ! -f $fixture/fail-reset ]] || return 71
            : >"$fixture/panel-cert"
            : >"$fixture/panel-key"
            touch "$fixture/reset-written"
            printf '面板证书设置成功\n面板证书私钥设置成功\n'
            ;;
        *) return 75 ;;
    esac
}
: >"$fixture/panel-cert"
: >"$fixture/panel-key"
green= plain= red= yellow=
if [[ -n ${XUI_TEST_PYTHON:-} ]]; then python3() { "$XUI_TEST_PYTHON" "$@"; }; fi
openssl() { printf 'X509v3 Subject Alternative Name:\n    IP Address:198.51.100.10, IP Address:2001:DB8::10\n'; }
cat > "$HOME/.acme.sh/acme.sh" <<'SH'
#!/usr/bin/env bash
printf '%s|' "$@" >> "$fixture/acme-calls"
printf '\n' >> "$fixture/acme-calls"
printf '%s\n' "${1#--}" >>"$fixture/revoke-trace"
case $1 in
    --list)
        printf 'Main_Domain KeyLength SAN\nexample.com ec-256 no\n198.51.100.10 ec-256 no\n203.0.113.77 ec-256 no\n'
        [[ ! -f $fixture/ambiguous ]] || printf '2001:db8::10 ec-256 no\n' ;;
    --renew) [[ ! -f $fixture/fail-renew ]] ;;
    --installcert) [[ ! -f $fixture/fail-register ]] ;;
    --revoke) [[ ! -f $fixture/fail-revoke ]] ;;
    --remove) [[ ! -f $fixture/fail-remove ]] ;;
    --set-default-ca) : ;;
    --register-account) [[ ! -f $fixture/fail-account ]] ;;
    *) exit 1 ;;
esac
SH
chmod +x "$HOME/.acme.sh/acme.sh"
names=$(certificate_list_names)
certificate_selection_valid example.com "$names"
certificate_selection_valid ip "$names"
for invalid in com '../example.com' 'example.com/..' '--help' 'example.com'$'\n''other.example.com'; do
    if certificate_selection_valid "$invalid" "$names"; then printf 'unsafe selection accepted\n' >&2; exit 1; fi
done
if certificate_selection_valid example.com exampleXcom; then exit 1; fi
printf 'PASS original/new certificate roots and literal safe selection\n'

[[ $(certificate_acme_id ip) == 198.51.100.10 ]]
certificate_renew ip > "$fixture/output"
grep -Fxq -- '--renew|-d|198.51.100.10|--force|' "$fixture/acme-calls"
! grep -Fxq -- '--renew|-d|ip|--force|' "$fixture/acme-calls"
touch "$fixture/ambiguous"
if certificate_acme_id ip > "$fixture/output" 2>&1; then exit 1; fi
rm "$fixture/ambiguous"
printf 'PASS IP renewal selects actual certificate SAN tracking ID\n'

touch "$fixture/fail-renew" "$fixture/fail-register" "$fixture/fail-revoke"
if certificate_renew example.com > "$fixture/output" 2>&1; then exit 1; fi
! grep -Fq '已强制续期' "$fixture/output"
if certificate_register_hook example.com "$fixture/cert/example.com/fullchain.pem" "$fixture/cert/example.com/privkey.pem" > "$fixture/output" 2>&1; then exit 1; fi
! grep -Fq '已为' "$fixture/output"
if certificate_revoke ip > "$fixture/output" 2>&1; then exit 1; fi
[[ $(<"$fixture/cert/ip/privkey.pem") == original-key ]]
[[ -d $fixture/cert/other.example.com ]]
! grep -Fq -- '--remove|' "$fixture/acme-calls"
printf 'PASS failed renewal/registration/revocation never report success or delete originals\n'

rm "$fixture/fail-renew" "$fixture/fail-register" "$fixture/fail-revoke"
certificate_register_hook example.com "$fixture/cert/example.com/fullchain.pem" "$fixture/cert/example.com/privkey.pem" > "$fixture/output"
grep -Fq '已为 example.com 注册' "$fixture/output"
certificate_revoke example.com > "$fixture/output"
[[ ! -e $fixture/cert/example.com && -d $fixture/cert/ip && -d $fixture/cert/other.example.com ]]
printf 'PASS successful registration and scoped revocation\n'

prepare_revocation() {
    mkdir -p "$fixture/cert/example.com" "$HOME/.acme.sh/example.com"
    printf original-cert >"$fixture/cert/example.com/fullchain.pem"
    printf original-key >"$fixture/cert/example.com/privkey.pem"
    printf renewal-record >"$HOME/.acme.sh/example.com/example.com.conf"
    printf '%s' "$1" >"$fixture/panel-cert"
    printf '%s' "$2" >"$fixture/panel-key"
    rm -f "$fixture/reset-written"
    : >"$fixture/revoke-trace"
}
revoke_menu() { ssl_cert_issue_main <<< $'2\nexample.com\n0'; }
assert_preserved() {
    [[ $(<"$fixture/cert/example.com/fullchain.pem") == original-cert ]]
    [[ $(<"$fixture/cert/example.com/privkey.pem") == original-key ]]
    [[ $(<"$HOME/.acme.sh/example.com/example.com.conf") == renewal-record ]]
    ! grep -Eq '^信息：已(吊销|清除)|设置成功' "$fixture/output"
}
cert_path="$fixture/cert/example.com/fullchain.pem"
key_path="$fixture/cert/example.com/privkey.pem"

prepare_revocation "$cert_path" "$key_path"
touch "$fixture/fail-reset"
if revoke_menu >"$fixture/output" 2>&1; then exit 1; fi
[[ $(<"$fixture/revoke-trace") == $'list\nsettings\nreset' ]]
assert_preserved
[[ $(<"$fixture/panel-cert") == "$cert_path" && $(<"$fixture/panel-key") == "$key_path" ]]
grep -Fq '无法确认面板证书配置已清空，已停止吊销' "$fixture/output"
rm "$fixture/fail-reset"
printf 'PASS failed panel reset stops before ACME mutation, deletion or restart\n'

prepare_revocation "$cert_path" "$key_path"
touch "$fixture/fail-readback"
if revoke_menu >"$fixture/output" 2>&1; then exit 1; fi
[[ $(<"$fixture/revoke-trace") == $'list\nsettings\nreset\nsettings' ]]
assert_preserved
[[ -f $fixture/reset-written ]]
grep -Fq '无法确认面板证书配置已清空，已停止吊销' "$fixture/output"
rm "$fixture/fail-readback"
printf 'PASS reset readback failure also stops before ACME mutation, deletion or restart\n'

prepare_revocation "$cert_path" "$key_path"
touch "$fixture/fail-readback-output"
if revoke_menu >"$fixture/output" 2>&1; then exit 1; fi
[[ $(<"$fixture/revoke-trace") == $'list\nsettings\nreset\nsettings' ]]
assert_preserved
rm "$fixture/fail-readback-output"
printf 'PASS an error printed alongside empty paths is not accepted as reset success\n'

prepare_revocation "$cert_path" "$key_path"
touch "$fixture/fail-settings"
if revoke_menu >"$fixture/output" 2>&1; then exit 1; fi
[[ $(<"$fixture/revoke-trace") == $'list\nsettings' ]]
assert_preserved
rm "$fixture/fail-settings"
printf 'PASS malformed settings stop before clearing or revoking\n'

prepare_revocation "$fixture/cert/outside.pem" "$key_path"
revoke_menu >"$fixture/output" 2>&1
[[ $(<"$fixture/revoke-trace") == $'list\nsettings\nreset\nsettings\nrevoke\nremove\nrestart' ]]
[[ -f $fixture/reset-written && ! -s $fixture/panel-cert && ! -s $fixture/panel-key ]]
[[ ! -e $fixture/cert/example.com && ! -e $HOME/.acme.sh/example.com && -d $fixture/cert/other.example.com ]]
grep -Fq '已吊销并删除证书' "$fixture/output"
printf 'PASS even a bound key alone is reset and verified before deleting, then restarts once\n'

prepare_revocation "$fixture/cert/example.com-old/fullchain.pem" "$fixture/cert/example.com-old/privkey.pem"
revoke_menu >"$fixture/output" 2>&1
[[ $(<"$fixture/revoke-trace") == $'list\nsettings\nrevoke\nremove' ]]
[[ ! -e $fixture/cert/example.com && -s $fixture/panel-cert && -s $fixture/panel-key ]]
printf 'PASS revoking an unused certificate leaves the similarly named panel binding running\n'

if [[ $(uname -s) == Linux ]]; then
    prepare_revocation "$fixture/cert-link.pem" "$fixture/cert/outside-key.pem"
    ln -s "$cert_path" "$fixture/cert-link.pem"
    revoke_menu >"$fixture/output" 2>&1
    [[ $(<"$fixture/revoke-trace") == $'list\nsettings\nreset\nsettings\nrevoke\nremove\nrestart' ]]
    printf 'PASS an aliased bound certificate is also cleared before deletion\n'
fi

prepare_revocation "$cert_path" "$key_path"
touch "$fixture/fail-revoke"
if revoke_menu >"$fixture/output" 2>&1; then exit 1; fi
[[ $(<"$fixture/revoke-trace") == $'list\nsettings\nreset\nsettings\nrevoke' ]]
assert_preserved
grep -Fq '服务尚未重启' "$fixture/output"
rm "$fixture/fail-revoke"
printf 'PASS CA revocation error preserves records and files, without restarting\n'

prepare_revocation "$cert_path" "$key_path"
touch "$fixture/fail-remove"
if revoke_menu >"$fixture/output" 2>&1; then exit 1; fi
[[ $(<"$fixture/revoke-trace") == $'list\nsettings\nreset\nsettings\nrevoke\nremove' ]]
assert_preserved
grep -Fq '证书已吊销，但移除续期记录失败' "$fixture/output"
rm "$fixture/fail-remove"
printf 'PASS renewal-removal failure preserves files and accurately reports partial success\n'

# Execute the actual provisioning guard as a function; failed account registration
# must return before any issuance and must not claim issuance success.
{
    printf 'registration_before_issue() {\n'
    sed -n '/^    # Issue certificate with shortlived profile/,/^    ~\/.acme.sh\/acme.sh --issue/p' "$repo/scripts/zh-provision.sh" | sed '$d'
    printf 'printf issue-would-run >> "$fixture/issuance"\n}\n'
} > "$fixture/registration.sh"
source "$fixture/registration.sh"
XUI_ACME_EMAIL=admin@example.com
ipv4=198.51.100.10
green= plain=
touch "$fixture/fail-account"
if registration_before_issue > "$fixture/output" 2>&1; then exit 1; fi
[[ ! -e $fixture/issuance ]]
grep -Fq 'ACME 账号注册失败' "$fixture/output"
printf 'PASS failed ACME account registration stops before issuance\n'

# Exercise the menu's dependency path up to domain input or IP certificate setup.
(
    {
        sed -n '/^ssl_cert_issue()/,/^    # get the domain here/p' "$repo/scripts/zh-ops.sh" | sed '$d'
        printf '    printf "domain\\n" >> "$fixture/cert-ready"\n}\n'
        sed -n '/^ssl_cert_issue_for_ip()/,/^    # Create certificate directory/p' "$repo/scripts/zh-ops.sh" | sed '$d'
        printf '    printf "ip\\n" >> "$fixture/cert-ready"\n}\n'
    } > "$fixture/dependencies.sh"
    source "$fixture/dependencies.sh"

    release=ubuntu
    command() {
        case "$*" in
            '-v socat'|'-v crontab') [[ -f $fixture/deps-present ]] ;;
            '-v apt-get') return 0 ;;
            *) builtin command "$@" ;;
        esac
    }
    apt-get() {
        printf '%s\n' "$*" >> "$fixture/apt-calls"
        case "$*" in
            update) return "${REFRESH_STATUS:-0}" ;;
            'install -y socat cron') touch "$fixture/deps-present" ;;
            *) return 91 ;;
        esac
    }
    xui_cli() { printf 'webBasePath: /test/\nport: 2053\n'; }
    curl() { printf '198.51.100.10\n200\n'; }
    confirm() { return 0; }

    touch "$fixture/deps-present"
    ssl_cert_issue > "$fixture/output"
    ssl_cert_issue_for_ip <<< '' >> "$fixture/output"
    [[ ! -e $fixture/apt-calls && $(<"$fixture/cert-ready") == $'domain\nip' ]]

    rm "$fixture/deps-present"
    ssl_cert_issue > "$fixture/output"
    ssl_cert_issue_for_ip <<< '' >> "$fixture/output"
    [[ $(<"$fixture/apt-calls") == $'update\ninstall -y socat cron' ]]
    [[ $(<"$fixture/cert-ready") == $'domain\nip\ndomain\nip' ]]

    rm "$fixture/deps-present" "$fixture/cert-ready"
    : > "$fixture/apt-calls"
    if REFRESH_STATUS=42 ssl_cert_issue > "$fixture/output"; then exit 1; fi
    [[ $(<"$fixture/apt-calls") == update && ! -e $fixture/cert-ready ]]
)
printf 'PASS certificate dependencies are reused and Apt runs only when needed\n'
