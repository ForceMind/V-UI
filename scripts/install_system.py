#!/usr/bin/env python3
"""受保护的 Linux 安装器：修改主机前检测发行版、libc、服务管理器和防火墙。"""
from __future__ import annotations
import argparse
import base64
from contextlib import contextmanager
import fcntl
import hashlib
import http.client
import io
import ipaddress
import json
import os
from pathlib import Path
import platform
import pwd
import re
import secrets
import select
import shutil
import signal
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
import termios
import time
import zipfile
try:
    from . import platform_support, firewall_support, service_support
except ImportError:
    import platform_support, firewall_support, service_support

ROOT = Path('/var/lib/v-ui')
CONFIG_DIR = Path('/etc/v-ui')
CONFIG = CONFIG_DIR / 'service.json'
CONTROL = Path('/usr/local/lib/v-ui')
MARKER = '# Managed by V-UI guarded installer v1\n'
UNIT_DIR = Path('/etc/systemd/system')
UNITS = ('v-ui.service', 'v-ui-http01.service', 'v-ui-http01.socket')
MAX_ARCHIVE = 850_000_000
INSTALL_LOCK = Path('/run/lock/v-ui-install.lock')
TRANSACTION_NAME = '.install-transaction.json'
# Verified by the current controller before handing off the installer lock.
CORE_INSTALL_GUARD = 1
ROOT_APPLICATION_ORIGIN = 1
STREAM_CHUNK = 1024 * 1024
HTTPS_STARTUP_TIMEOUT = 120
# One bounded DNS recovery pass, issuance (900 s), worker recovery and cleanup
# can outlive the ordinary 360 s service command. Timeout retains all intents.
DNS_BOOTSTRAP_TIMEOUT = 1620
# Complete stdlib-only dependency closure of the offline backup/restore controller.
# Every member must come from the same checksum-verified bundle, never the
# mutable installed payload. Keep the public release-kit asset set unchanged.
CONTROLLER_MEMBERS = ('scripts/deploy.py', 'app/release_tools.py', 'app/data_owner.py',
                      'app/services/proxy_store.py', 'app/services/upstream_profile.py',
                      'app/services/mihomo_plan_record.py',
                      'app/services/inbound_policy.py', 'scripts/installer_certificate_state.py',
                      'app/certificates/errors.py', 'app/certificates/dns_store.py',
                      'app/certificates/cloudflare.py', 'app/certificates/dns_journal.py',
                      'app/certificates/dns_backup.py')
# Compatibility names for older tooling/tests; new installs select a backend dynamically.
MARKER=service_support.MARKER
UNIT_DIR=service_support.SYSTEMD_DIR
UNITS=('v-ui.service','v-ui-http01.service','v-ui-http01.socket')

def unit_files(config):
    cfg={**config,'service_manager':'systemd','bootstrap_python':config.get('bootstrap_python',str(Path(sys.executable).resolve()))}
    return {path.name:value for path,(value,mode) in service_support.service_files(cfg).items()}

def stop_existing_units(names):
    present=[name for name in names if (UNIT_DIR/name).is_file()]
    if present:command(['systemctl','stop',*present],stderr=subprocess.DEVNULL)


class InstallError(RuntimeError):
    pass


@contextmanager
def _installation_lock(path: Path, *, owner=0):
    """Share the fixed installer/controller lease without following links.

    ``owner`` is an internal fixture seam, never a command-line option. Production
    callers always use the root owner and the fixed INSTALL_LOCK. A root-owned
    sticky lock directory is allowed: it protects an existing root-owned leaf
    even on distributions whose /run/lock is mode 1777.
    """
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts:
        raise InstallError('安装锁路径无效')
    parent = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    lock = None
    try:
        parts = path.parent.parts[1:]
        for index in range(len(parts) + 1):
            info = os.fstat(parent)
            sticky_parent = index == len(parts) and bool(info.st_mode & stat.S_ISVTX)
            if info.st_uid not in (0, owner) or (info.st_mode & 0o022 and not sticky_parent):
                raise InstallError('安装锁目录不可信')
            if index < len(parts):
                child = os.open(parts[index], os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=parent)
                os.close(parent)
                parent = child
        lock = os.open(path.name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                       0o600, dir_fd=parent)
        info = os.fstat(lock)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != owner or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600):
            raise InstallError('安装锁必须是所属用户的私有普通文件')
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise InstallError('另一个安装器或托管操作正在运行') from None
        named = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        if (named.st_dev, named.st_ino) != (info.st_dev, info.st_ino):
            raise InstallError('安装锁文件已发生变化')
        yield
    finally:
        if lock is not None:
            os.close(lock)
        os.close(parent)


def command(args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, **kwargs)


def safe_path(name):
    return (isinstance(name, str) and 0 < len(name) < 512 and not name.startswith('/')
            and not any(ord(c) < 32 or ord(c) == 127 or c == '\\' for c in name)
            and all(part not in ('', '.', '..') for part in name.split('/')))


class _PrivateArchiveFile:
    """Bound cache for operation-owned immutable files, never live user data.

    Cache advice is optional. Writeback errors still fail the operation; an
    unsupported advisory syscall only loses the optimization. Keep this helper
    identical in the standalone installer and release controller.
    """
    def __init__(self, handle):
        self.handle = handle
        self.pending = 0
        self.read_pending = 0
        self.advice = getattr(os, 'posix_fadvise', None)
        self.dontneed = getattr(os, 'POSIX_FADV_DONTNEED', None)
        self.page_size = os.sysconf('SC_PAGESIZE')

    def __getattr__(self, name):
        return getattr(self.handle, name)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return self.handle.__exit__(*args)

    def _discard(self, offset, size):
        if self.advice is not None and self.dontneed is not None:
            try:
                self.advice(self.handle.fileno(), offset, size, self.dontneed)
            except OSError:
                # Some filesystems/kernels do not implement advisory eviction.
                pass

    def finish_writes(self):
        self.handle.flush()
        if self.pending and self.advice is not None and self.dontneed is not None:
            os.fsync(self.handle.fileno())  # Dirty pages cannot be discarded.
            self._discard(0, 0)
        self.pending = 0

    def write(self, data):
        count = self.handle.write(data)
        self.pending += count
        if self.pending >= 8 * 1024 * 1024:
            self.finish_writes()
        return count

    def read(self, size=-1):
        if size == 0:
            return self.handle.read(0)  # A zero-byte request is not EOF.
        offset = self.handle.tell()
        data = self.handle.read(size)
        # Revisit the consumed prefix in batches: a previous hint can race
        # kernel readahead/LRU insertion. Partial trailing pages are retained.
        self.read_pending += len(data)
        end = ((offset + len(data)) // self.page_size) * self.page_size
        if not data:
            self._discard(0, 0)
        elif self.read_pending >= 8 * 1024 * 1024 and end:
            self._discard(0, end)
            self.read_pending = 0
        return data


def verify_archive(path, sha, *, temp_dir=None):
    if not re.fullmatch(r'[a-f0-9]{64}', sha or ''):
        raise InstallError('需要可信的 64 位 SHA-256 校验值')
    # A private file-backed snapshot preserves digest-before-use even if the
    # caller replaces or modifies the original bundle while installation runs.
    # Select a disk-backed directory on low-memory hosts: /var/tmp can also
    # be tmpfs. The unlinked 0600 file lives until install/dry-run exits.
    snapshot = _PrivateArchiveFile(tempfile.TemporaryFile(prefix='vui-verified-', dir=temp_dir or '/var/tmp'))
    archive = None
    try:
        checksum = hashlib.sha256(); size = 0
        with Path(path).open('rb') as handle:
            while True:
                chunk = handle.read(min(STREAM_CHUNK, MAX_ARCHIVE + 1 - size))
                if not chunk: break
                size += len(chunk)
                if size > MAX_ARCHIVE:
                    raise InstallError('安装包校验值不匹配，未执行安装')
                checksum.update(chunk); snapshot.write(chunk)
        if checksum.hexdigest() != sha:
            raise InstallError('安装包校验值不匹配，未执行安装')
        snapshot.finish_writes()
        snapshot.seek(0)
        archive = zipfile.ZipFile(snapshot)
        entries = archive.infolist()
        names = [item.filename for item in entries]
        if (len(names) > 10000 or len(set(names)) != len(names) or not all(safe_path(n) for n in names)
                or sum(e.file_size for e in entries) > 1_100_000_000):
            raise InstallError('安装包路径或大小不安全')
        for entry in entries:
            if entry.is_dir() or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG) or entry.flag_bits & 1:
                raise InstallError('安装包包含链接、目录或加密条目')
        if 'MANIFEST.json' not in names or archive.getinfo('MANIFEST.json').file_size > 4_000_000:
            raise InstallError('安装包清单缺失或过大')
        meta = json.loads(archive.read('MANIFEST.json'))
        if (not isinstance(meta, dict) or meta.get('schema') != 1 or meta.get('kind') != 'release'
                or meta.get('platform') != 'linux-multi-cpython312'
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,100}', meta.get('release_id', ''))):
            raise InstallError('不是受支持的 V-UI 安装包')
        if not isinstance(meta.get('files'), dict) or set(names) != set(meta['files']) | {'MANIFEST.json'}:
            raise InstallError('安装包文件集合与清单不一致')
        for name, info in meta['files'].items():
            if (type(info['size']) is not int or info['size'] != archive.getinfo(name).file_size
                    or info['mode'] not in (0o600, 0o700)):
                raise InstallError('安装内容的大小或权限与清单不一致')
            checksum = hashlib.sha256(); size = 0
            with archive.open(name) as content:
                for chunk in iter(lambda: content.read(STREAM_CHUNK), b''):
                    size += len(chunk); checksum.update(chunk)
            if info['mode'] not in (0o600, 0o700) or size != info['size'] or checksum.hexdigest() != info['sha256']:
                raise InstallError('安装内容的校验值或权限与清单不一致')
        if platform_support.target_key() not in meta.get('targets', []):
            raise InstallError('安装包不包含当前 Linux 架构/libc 目标：'+platform_support.target_key())
        for name in (*CONTROLLER_MEMBERS, 'deploy/system_launcher.py'):
            if name not in meta['files']:
                raise InstallError('安装包过旧，不支持托管一键安装器')
        snapshot.seek(0)
        return snapshot, archive, meta
    except Exception:
        if archive is not None: archive.close()
        snapshot.close()
        raise


def extract_controller(archive, work, uid, gid):
    """Copy only the verified offline dependency closure, without executing it."""
    for name in CONTROLLER_MEMBERS:
        path = work / name
        parent = work
        for part in Path(name).parts[:-1]:
            parent = parent / part
            if not parent.exists():
                parent.mkdir(mode=0o700)
                os.chown(parent, uid, gid)
        with archive.open(name) as source, path.open('xb') as output:
            shutil.copyfileobj(source, output, STREAM_CHUNK)
        os.chmod(path, 0o600)
        os.chown(path, uid, gid)


def fqdn(value):
    try:
        name = value.strip().rstrip('.').encode('idna').decode('ascii').lower()
    except (AttributeError, UnicodeError):
        raise InstallError('域名无效') from None
    if (len(name) > 253 or '.' not in name or name.split('.')[-1].isdigit()
            or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', p) for p in name.split('.'))):
        raise InstallError('请输入 DNS 域名，不要包含 URL、路径、端口、IP 或通配符')
    return name


def validate_options(args):
    args.domain = fqdn(args.domain)
    if not re.fullmatch(r'[A-Za-z0-9_.-]{3,64}', args.admin):
        raise InstallError('管理员用户名须为 3–64 位字母、数字或 _.-')
    if not re.fullmatch(r'[A-Za-z0-9._%+\-]+@[^@]+', args.email or '') or len(args.email) > 254:
        raise InstallError('联系邮箱无效')
    local, host = args.email.rsplit('@', 1)
    args.email = local + '@' + fqdn(host)
    if not 1024 <= args.port <= 65535:
        raise InstallError('HTTPS 端口须为 1024–65535 范围内的非特权端口')
    if not 1024 <= args.node_port <= 65535:
        raise InstallError('默认节点端口须为 1024–65535 范围内的非特权端口')
    # Older callers construct Namespace objects without this optional field.
    udp_ports = getattr(args, 'node_udp_port', [])
    if (not isinstance(udp_ports, list)
            or any(type(port) is not int or not 1024 <= port <= 65535 for port in udp_ports)):
        raise InstallError('请显式指定 1024–65535 范围内的节点 UDP 非特权端口')
    args.node_udp_port = sorted(set(udp_ports))
    ipaddress.ip_address(args.bind)
    if bool(args.cert) != bool(args.key):
        raise InstallError('请同时提供 --cert 和 --key；自动签发时两项均不提供')
    method = getattr(args, 'certificate_method', None) or ('provided' if args.cert else 'http-01')
    if method not in ('http-01', 'dns-01', 'provided') or (method == 'provided') != bool(args.cert):
        raise InstallError('证书方式与输入不一致；已有证书须同时提供 --cert 和 --key')
    args.certificate_method = method
    zone = getattr(args, 'dns_zone', None)
    if zone is not None:
        zone = fqdn(zone)
        if method != 'dns-01' or (args.domain != zone and not args.domain.endswith('.' + zone)):
            raise InstallError('DNS 区域必须覆盖面板域名，且只用于 DNS-01 首装')
        args.dns_zone = zone
    elif method == 'dns-01' and not hasattr(args, '_existing_config'):
        raise InstallError('DNS-01 首装需要 --dns-zone 或交互填写 Cloudflare 区域')
    if getattr(args, 'recover_dns', False):
        saved = getattr(args, '_existing_config', None)
        if (method != 'dns-01' or getattr(args, 'unattended_upgrade', False)
                or saved is not None and saved.get('ready') is not False):
            raise InstallError('本机 DNS 恢复仅用于未完成的 DNS 首装；已完成安装请使用认证后的证书管理')
    if not args.cert and not args.accept_terms:
        raise InstallError('请阅读 CA 条款并明确同意后，使用 --accept-terms 授权签发')


def check_platform():
    try: info=platform_support.distro()
    except RuntimeError as exc: raise InstallError('平台检测失败：'+str(exc)) from None
    if info['init'] not in ('systemd','openrc'):
        raise InstallError('检测到 '+info['name']+'，但未运行受支持的服务管理器（需要 systemd 或 OpenRC）')
    if info['init']=='openrc':
        daemon=shutil.which('supervise-daemon')
        if not daemon:
            raise InstallError('检测到 OpenRC，但缺少 supervise-daemon')
        help_text=subprocess.run([daemon,'--help'],capture_output=True,text=True)
        if '--capabilities' not in (help_text.stdout+help_text.stderr):
            raise InstallError('OpenRC 版本过旧或不支持 Linux capabilities')
    return info


def own_file(path):
    return path.is_file() and not path.is_symlink() and path.stat().st_uid == 0 and not path.stat().st_mode & 0o022


def no_symlink_ancestors(path):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise InstallError('拒绝使用符号链接路径：' + str(path))


def check_reserved(existing, manager='systemd'):
    for path in (ROOT, CONFIG_DIR, CONTROL):
        no_symlink_ancestors(path)
    if not existing:
        if any(path.exists() for path in (ROOT, CONFIG_DIR, CONTROL)):
            raise InstallError('安装专用路径已存在，但没有本安装器标记，拒绝覆盖')
        try: pwd.getpwnam('v-ui')
        except KeyError: pass
        else: raise InstallError('v-ui 账户已存在，且不属于本安装器')
    else:
        if not own_file(CONFIG) or json.loads(CONFIG.read_text()).get('installer') != 1:
            raise InstallError('现有安装元数据不受 root 安全控制')
        account=pwd.getpwnam('v-ui')
        if ROOT.stat().st_uid != account.pw_uid or ROOT.stat().st_mode & 0o077:
            raise InstallError('托管数据根目录的所有者或权限不符合要求')
    for name,path in service_support.service_paths(manager).items():
        if path.exists() or path.is_symlink():
            if not existing or not own_file(path) or not path.read_text().startswith(service_support.MARKER):
                raise InstallError('已有无关系统服务使用名称：'+name)


def check_port(port, bind='0.0.0.0', protocol='tcp'):
    if protocol not in ('tcp', 'udp'):
        raise InstallError('端口协议必须为 tcp 或 udp')
    family = socket.AF_INET6 if ':' in bind else socket.AF_INET
    kind = socket.SOCK_DGRAM if protocol == 'udp' else socket.SOCK_STREAM
    with socket.socket(family, kind) as sock:
        if family == socket.AF_INET6:
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        try:
            sock.bind((bind, port))
        except OSError:
            raise InstallError(f'端口 {port}/{protocol} 已被占用；未停止任何现有服务') from None


def probe_ipv6():
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            sock.bind(('::', 0))
        return True
    except OSError:
        return False


def write_root_file(path, raw, mode=0o644):
    no_symlink_ancestors(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    # The installer umask is 077. Only these public, root-controlled parents
    # must be traversable by the service account; private data stays 0700.
    if path.parent in (CONFIG_DIR, CONTROL):
        path.parent.chmod(0o755)
    fd, name = tempfile.mkstemp(prefix='.vui-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as handle:
            if hasattr(raw, 'read'):
                shutil.copyfileobj(raw, handle, STREAM_CHUNK)
            else:
                handle.write(raw)
            handle.flush(); os.fsync(handle.fileno())
        os.chmod(name, mode); os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(directory)
        finally: os.close(directory)
    finally:
        if os.path.exists(name): os.unlink(name)


def as_service(args, *, capture=False, tty=None, cwd=ROOT, input_text=None, timeout=360):
    account=pwd.getpwnam('v-ui')
    env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','HOME':str(ROOT),
         'PYTHONDONTWRITEBYTECODE':'1','VUI_DATA_DIR':str(ROOT/'data')}
    def demote():
        os.setgroups([])
        os.setgid(account.pw_gid);os.setuid(account.pw_uid);os.umask(0o077)
    options = {'input': input_text} if input_text is not None else {'stdin': tty}
    if input_text is not None and (not capture or tty is not None):
        raise InstallError('私有账户请求必须使用捕获管道')
    return command(args,cwd=cwd,env=env,capture_output=capture,text=capture,
                   timeout=timeout,preexec_fn=demote,**options)


def installer_account(python, payload, action, **values):
    try:
        result = as_service([str(python), '-B', '-m', 'app.admin', action], capture=True,
                            cwd=payload, input_text=json.dumps({'version': 1, **values}))
        response = json.loads(result.stdout)
        expected = {'version', 'has_account'} if action == 'installer-status' else {'version', 'created'}
        field = 'has_account' if action == 'installer-status' else 'created'
        if (type(response) is not dict or set(response) != expected
                or type(response['version']) is not int or response['version'] != 1
                or type(response[field]) is not bool or (field == 'created' and not response[field])):
            raise ValueError()
        return response[field]
    except (subprocess.SubprocessError, OSError, ValueError, TypeError):
        # CalledProcessError/TimeoutExpired can retain captured private output.
        # Do not propagate these objects or interpolate their input/output.
        raise InstallError('管理员初始化未完成；已有账户未被覆盖，请保留终端中预交付的凭据后重试。') from None


@contextmanager
def provision_initial_account(python, payload, config, *, require_existing=False):
    if installer_account(python, payload, 'installer-status'):
        yield
        return
    if require_existing:
        raise InstallError('无人值守升级要求已有管理员；不会创建账户或请求终端凭据')
    password = secrets.token_urlsafe(32)
    # Pre-delivery closes the commit -> lost-password crash window without a
    # plaintext credential journal. A failed/partial TTY write never creates a user.
    terminal_scope = controlling_terminal()
    terminal = terminal_scope.__enter__()
    try:
        credentials = ('面板地址：'+config['origin']+'/login\n初始用户名：'+config['admin']+
                       '\n初始密码：'+password+'\n')
        pending = '即将创建初始管理员，请保存以下凭据；账户尚未创建，以最终安装成功为准。\n'+credentials
        try:
            if terminal.write(pending) != len(pending):
                raise OSError()
            terminal.flush()
        except (OSError, UnicodeError):
            raise InstallError('私有终端凭据交付未完成，尚未创建管理员') from None
        installer_account(python, payload, 'installer-create', username=config['admin'], password=password)
        yield  # Final root configuration/journal writes must also succeed.
    except BaseException:
        # A close error must not replace a meaningful precommit failure.
        try:
            terminal_scope.__exit__(*sys.exc_info())
        except (OSError, UnicodeError):
            pass
        raise
    else:
        # Root ready:true and journal finalization have committed. Further TTY
        # write/flush/close failures cannot re-enter installation rollback.
        summary_lost = False
        try:
            summary = '安装完成。请保存初始凭据，登录后可修改用户名和密码。\n'+credentials
            summary_lost = terminal.write(summary) != len(summary)
            terminal.flush()
        except (OSError, UnicodeError, KeyboardInterrupt, InstallError):
            summary_lost = True
        try:
            terminal_scope.__exit__(None, None, None)
        except (OSError, UnicodeError, KeyboardInterrupt, InstallError):
            summary_lost = True
        if summary_lost:
            try:
                print('安装已完成；终端汇总未送达，请使用创建前已交付的凭据。', file=sys.stderr)
            except (OSError, InstallError, KeyboardInterrupt):
                pass


def saved_configuration():
    """Adopt only the installer's root-controlled metadata, never shell input."""
    if not os.path.lexists(CONFIG):
        return None
    no_symlink_ancestors(CONFIG)
    if not own_file(CONFIG) or CONFIG.stat().st_size > 32_768:
        raise InstallError('现有安装配置不是受 root 保护的普通文件，拒绝读取')
    try:
        saved = json.loads(CONFIG.read_text())
        if (type(saved) is not dict or saved.get('installer') != 1
                or type(saved.get('ready')) is not bool
                or any(type(saved.get(key)) is not str for key in ('domain', 'email', 'admin', 'bind'))
                or type(saved.get('port')) is not int
                or type(saved.get('node_port', 10443)) is not int
                or saved.get('certificate_mode') not in ('managed', 'provided')):
            raise ValueError('shape')
        if ('http01_enabled' in saved and type(saved['http01_enabled']) is not bool
                or 'certificate_method' in saved and saved['certificate_method'] not in ('http-01', 'dns-01', 'provided')):
            raise ValueError('certificate shape')
        sample = argparse.Namespace(domain=saved['domain'], email=saved['email'], admin=saved['admin'],
            port=saved['port'], bind=saved['bind'], node_port=saved.get('node_port', 10443),
            cert='saved' if saved['certificate_mode'] == 'provided' else None,
            key='saved' if saved['certificate_mode'] == 'provided' else None, accept_terms=True)
        sample.certificate_method = saved.get('certificate_method')
        sample.dns_zone = saved.get('dns_zone')
        sample._existing_config = saved
        validate_options(sample)
        if sample.domain != saved['domain'] or sample.email != saved['email']:
            raise ValueError('canonical')
        ca_authorizations(saved)
    except (ValueError, TypeError, KeyError, InstallError):
        raise InstallError('现有安装配置不完整或无效；已保留原文件，请先修复配置') from None
    return saved


def ca_authorizations(saved):
    records = saved.get('ca_authorizations', [])
    if (type(records) is not list or len(records) > 64 or any(
            type(row) is not dict or set(row) != {'domain', 'environment'}
            or row['environment'] != 'production' or type(row['domain']) is not str
            or fqdn(row['domain']) != row['domain'] for row in records)):
        raise InstallError('现有 CA 授权记录无效，已保留原配置')
    return records


def has_ca_authorization(saved, domain):
    return {'domain': domain, 'environment': 'production'} in ca_authorizations(saved)


def bootstrap_managed_certificate(python, payload, args):
    method = getattr(args, 'certificate_method', 'http-01')
    if method == 'dns-01':
        return bootstrap_dns_certificate(python, payload, args)
    try:
        as_service([str(python),'-B','-m','app.certificates.cli','bootstrap','--root',str(ROOT),
                    '--domain',args.domain,'--email',args.email,'--accept-terms'], cwd=payload)
    except subprocess.CalledProcessError as exc:
        raise InstallError('托管证书签发未完成（退出码 '+str(exc.returncode)+'，原始错误码见上方输出）。'
            '若为 HTTP-01 验证失败，请检查域名 DNS 是否指向本机、公网 TCP 80 是否可达，'
            '以及本机防火墙、云安全组和上游入站规则。此提示不代表已确定根因。') from None


def bootstrap_dns_certificate(python, payload, args):
    base = [str(python), '-B', '-m', 'app.certificates.cli']
    options = ['--root', str(ROOT), '--domain', args.domain, '--email', args.email, '--accept-terms']
    request = {'version': 1}
    try:
        if getattr(args, 'recover_dns', False):
            recover_dns_first_install(base, options, payload)
        result = as_service([*base, 'dns-bootstrap-status', *options], cwd=payload, capture=True)
        state = json.loads(result.stdout)
        if (type(state) is not dict or set(state) != {'version', 'needs_token'}
                or type(state['version']) is not int or state['version'] != 1
                or type(state['needs_token']) is not bool):
            raise ValueError()
        if state['needs_token']:
            if getattr(args, 'unattended_upgrade', False):
                raise InstallError('无人值守升级不能创建 DNS 凭据；请在本机终端恢复原证书任务')
            with controlling_terminal() as terminal:
                zone = getattr(args, 'dns_zone', None)
                if not zone:
                    zone = fqdn(read_terminal_line(terminal, 'Cloudflare DNS 区域（例如 example.com）: '))
                if args.domain != zone and not args.domain.endswith('.' + zone):
                    raise InstallError('DNS 区域未覆盖面板域名')
                token = read_terminal_secret(terminal, 'Cloudflare API Token（隐藏输入）: ')
                request.update(zone_name=zone, api_token=token)
        # Only this captured stdin pipe carries the secret; no argv/env/path.
        as_service([*base, 'bootstrap', *options, '--method', 'dns-01', '--private-dns-stdin'],
                   cwd=payload, capture=True, input_text=json.dumps(request), timeout=DNS_BOOTSTRAP_TIMEOUT)
    except (subprocess.SubprocessError, OSError, UnicodeError, ValueError) as exc:
        codes = ('DNS_PROVIDER_FORBIDDEN', 'DNS_ZONE_NOT_FOUND', 'DNS_ZONE_NOT_UNIQUE',
                 'DNS_CREDENTIAL_DISABLED', 'DNS_CREDENTIAL_RESTORE_PENDING', 'DNS_CLEANUP_PENDING',
                 'DNS_CHALLENGE_OWNER_BUSY', 'DNS_PROVIDER_WRITE_UNKNOWN', 'DNS_PROVIDER_TIMEOUT',
                 'RETRY_COOLDOWN', 'WORKER_INTERRUPTED', 'ACME_VALIDATION_FAILED',
                 'PANEL_CERTIFICATE_BINDING_CONFLICT', 'PANEL_DOMAIN_MISMATCH')
        captured = getattr(exc, 'stderr', '')
        code = next((value for value in codes if type(captured) is str and value in captured), None)
        label = '（'+code+'）' if code else ''
        if isinstance(exc, subprocess.TimeoutExpired):
            label = '（DNS 引导超时，结果待核对）'
        # Exceptions may retain request/output. Never propagate or echo them.
        raise InstallError('DNS 证书引导未完成'+label+'；原凭据、证书任务和 TXT 清理记录已保留。'
                           '请恢复原任务后重试；本地安装回退不代表远端 TXT 已清理。') from None
    finally:
        request.clear()


def recover_dns_first_install(base, options, payload):
    """One explicit local action; the service CLI rechecks every CAS identity."""
    result = as_service([*base, 'dns-bootstrap-recovery-status', *options], cwd=payload, capture=True)
    state = json.loads(result.stdout)
    if type(state) is not dict or set(state) != {'version', 'credential', 'pending'} or type(state['version']) is not int or state['version'] != 1:
        raise ValueError()
    profile, pending = state['credential'], state['pending']
    valid_id = lambda value: type(value) is str and re.fullmatch('[a-f0-9]{32}', value)
    if (type(profile) is not dict or set(profile) != {'id', 'revision', 'zone_name', 'status'}
            or not valid_id(profile['id']) or not valid_id(profile['revision'])
            or profile['status'] not in ('configured', 'disabled', 'restore_pending')
            or fqdn(profile['zone_name']) != profile['zone_name']
            or type(pending) is not list or len(pending) > 256):
        raise ValueError()
    for item in pending:
        if (type(item) is not dict or set(item) != {'job_id', 'revision', 'phase', 'error'}
                or not valid_id(item['job_id']) or not valid_id(item['revision'])
                or item['phase'] not in ('active', 'cleanup_pending')
                or item['error'] is not None and (type(item['error']) is not str or not re.fullmatch('[A-Z][A-Z0-9_]{0,63}', item['error']))):
            raise ValueError()
    request = {'version': 1, 'credential_id': profile['id'], 'expected_profile_revision': profile['revision']}
    try:
        with controlling_terminal() as terminal:
            terminal.write('未完成首装的 DNS 区域：'+profile['zone_name']+'；凭据状态：'+profile['status']+'\n'
                '1 替换 Token（保留旧版本和所有清理记录）\n'
                '2 明确重新授权启用当前凭据（含备份恢复后冻结的凭据）\n'
                '3 明确授权当前凭据，重试原 TXT 清理\n'
                '4 已人工核对 TXT 不存在，使用当前凭据再次查验并记录人工确认\n')
            for item in pending:
                terminal.write('待处理任务：'+item['job_id']+'；'+item['phase']+'；'+(item['error'] or '无错误码')+'\n')
            choice = read_terminal_line(terminal, '请选择本次恢复动作 [1-4，其他输入取消]: ')
            actions = {'1': 'replace-token', '2': 'enable', '3': 'cleanup', '4': 'confirm-absent'}
            if choice not in actions:
                raise InstallError('DNS 恢复已取消；原状态保留')
            request['action'] = actions[choice]
            if choice == '1':
                request['api_token'] = read_terminal_secret(terminal, '新的 Cloudflare API Token（隐藏输入）: ')
            elif choice in ('3', '4'):
                selected = read_terminal_line(terminal, '输入本次处理的完整任务 ID: ')
                job = next((item for item in pending if item['job_id'] == selected), None)
                if job is None:
                    raise InstallError('任务不在本次首装恢复列表中；未执行 DNS 恢复')
                request.update(job_id=job['job_id'], expected_revision=job['revision'])
            if read_terminal_line(terminal, '确认执行上述恢复动作并继续原安装（仍遵守冷却）？输入 yes: ') != 'yes':
                raise InstallError('DNS 恢复未获确认；原状态保留')
        result = as_service([*base, 'dns-bootstrap-recover', *options, '--private-dns-stdin'],
                            cwd=payload, capture=True, input_text=json.dumps(request), timeout=360)
        value = json.loads(result.stdout)
        if (type(value) is not dict or set(value) != {'version', 'action', 'phase'}
                or type(value['version']) is not int or value['version'] != 1 or value['action'] != request['action']
                or value['phase'] not in ('credential-replaced', 'credential-enabled', 'cleaned', 'cleanup_pending', 'manual_confirmed')):
            raise ValueError()
        if value['phase'] == 'manual_confirmed':
            print('已记录人工核对 TXT 不存在；此状态为 manual_confirmed，保留原记录，不等同自动清理成功。')
        elif value['phase'] == 'cleanup_pending':
            raise InstallError('TXT 清理仍未完成；原任务和授权记录保留，请核对后再次恢复')
        else:
            print('本机 DNS 恢复动作已完成；继续原安装，仍遵守原签发冷却时间。')
    finally:
        request.clear()


def certificate_state(work, action, *values):
    # Source and its complete stdlib closure came from this verified archive.
    # Run it only after dropping root, never import service-writable code as root.
    code = 'import sys; sys.path.insert(0, ' + repr(str(work)) + ')\n'
    code += (work/'scripts/installer_certificate_state.py').read_text()
    try:
        result = as_service([sys.executable, '-B', '-I', '-S', '-c', code, action, str(ROOT), *values], capture=True)
    except (subprocess.SubprocessError, UnicodeError):
        raise InstallError('证书配置状态操作失败（'+action+'）；原恢复记录已保留，请勿删除') from None
    if len(result.stdout) > 65_536:
        raise InstallError('证书配置快照超出大小限制')
    return result.stdout.strip()


def transaction_paths(manager):
    return (CONFIG, CONTROL/'launcher.py', *service_support.service_paths(manager).values(),
            ROOT/'data/certs/provided-fullchain.pem', ROOT/'data/certs/provided-privkey.pem')


def begin_transaction(work, manager, was_running, *, stopped=False):
    files = []
    for path in transaction_paths(manager):
        no_symlink_ancestors(path)
        if not path.exists():
            files.append(None)
            continue
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > 2_000_000:
            raise InstallError('配置事务遇到无效文件，未修改原配置')
        files.append([base64.b64encode(path.read_bytes()).decode('ascii'),
                      stat.S_IMODE(info.st_mode), info.st_uid, info.st_gid])
    state = certificate_state(work, 'snapshot') if stopped else None
    journal = {'schema': 1, 'manager': manager, 'was_running': was_running,
               'files': files, 'certificate_state': state}
    write_root_file(CONFIG_DIR/TRANSACTION_NAME, json.dumps(journal).encode(), 0o600)


def finish_transaction():
    path = CONFIG_DIR/TRANSACTION_NAME
    if path.exists():
        path.unlink()
        descriptor = os.open(CONFIG_DIR, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(descriptor)
        finally: os.close(descriptor)


@contextmanager
def installation_signals(*, recovering=False):
    previous = {}
    def interrupted(number, frame):
        raise InstallError('安装收到中止信号；正在恢复原配置')
    try:
        for number in (signal.SIGINT, signal.SIGTERM):
            previous[number] = signal.signal(number, signal.SIG_IGN if recovering else interrupted)
        yield
    finally:
        for number, handler in previous.items(): signal.signal(number, handler)


def recover_transaction(work):
    with installation_signals(recovering=True):
        _recover_transaction(work)


class UpgradeRolledBack(InstallError):
    """The requested upgrade failed, but the original installation was verified."""


class UpgradeNeedsRecovery(InstallError):
    """No positive proof of either a committed upgrade or a verified rollback."""


def supervise_upgrade(work, saved, manager, was_running, apply):
    """One private installer process, under the original install lock.

    The maintenance service starts us in a dedicated session. Keep the worker
    and its helpers in that group so the existing deadline can stop them all.
    Linux reparents orphaned helpers here, including a service-user activation
    still writing CURRENT after the worker itself has been killed.
    """
    import ctypes
    if (manager != 'systemd' or os.getsid(0) != os.getpid() or os.path.lexists(CONFIG_DIR / TRANSACTION_NAME)
            or saved_configuration() != saved or saved.get('ready') is not True):
        raise InstallError('升级前状态发生变化，未切换版本')
    # PR_SET_CHILD_SUBREAPER. No other tasks run in this private installer.
    if ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) != 0:
        raise InstallError('无法监护升级进程，未切换版本')
    begin_transaction(work, manager, was_running)
    # Block cancellation across fork. The worker inherits the normal install
    # handlers; only the supervising process defers group termination.
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT, signal.SIGTERM})
    try:
        pid = os.fork()
    except OSError:
        try:
            finish_transaction()  # No worker exists and no service was touched.
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        raise
    if pid == 0:
        try:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
            apply()
        except BaseException:
            os._exit(1)
        os._exit(0)

    with installation_signals(recovering=True):
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        try:
            _, status = os.waitpid(pid, 0)
            # Do not race an orphan with the recovery writer. The remote
            # operation deadline still applies to this entire process group.
            while True:
                try:
                    os.waitpid(-1, 0)
                except ChildProcessError:
                    break
            if not os.path.lexists(CONFIG_DIR / TRANSACTION_NAME):
                if os.waitstatus_to_exitcode(status) == 0:
                    return
                # The worker may have died after commit. Never replay a backup.
                raise UpgradeNeedsRecovery('升级提交状态未确认，请通过终端核对')
            _recover_transaction(work, expected=saved)
        except BaseException as error:
            raise UpgradeNeedsRecovery('升级恢复未确认，请保留备份并通过终端核对') from error
    raise UpgradeRolledBack('升级未完成，已核对原配置及服务状态')


def _recover_transaction(work, *, expected=None):
    path = CONFIG_DIR/TRANSACTION_NAME
    if not os.path.lexists(path):
        return
    require_legacy_core_installation()
    no_symlink_ancestors(path)
    if (not own_file(path) or stat.S_IMODE(path.stat().st_mode) != 0o600
            or path.stat().st_size > 12_000_000):
        raise InstallError('安装恢复记录不可信；已保留现场，拒绝启动服务')
    try:
        journal = json.loads(path.read_text())
        manager = journal['manager']
        if (journal['schema'] != 1 or manager not in ('systemd', 'openrc')
                or type(journal['was_running']) is not bool
                or len(journal['files']) != len(transaction_paths(manager))
                or journal['certificate_state'] is not None and type(journal['certificate_state']) is not str):
            raise ValueError('shape')
        files = []
        for entry in journal['files']:
            if entry is None:
                files.append(None)
            elif (type(entry) is list and len(entry) == 4 and type(entry[0]) is str
                    and all(type(value) is int and value >= 0 for value in entry[1:])
                    and entry[1] <= 0o777):
                files.append((base64.b64decode(entry[0], validate=True), *entry[1:]))
            else:
                raise ValueError('entry')
    except (ValueError, TypeError, KeyError):
        raise InstallError('安装恢复记录无效；已保留现场') from None
    panel = 'v-ui.service' if manager == 'systemd' else 'v-ui'
    names = [name for name, target in service_support.service_paths(manager).items() if target.exists()]
    service_support.stop(manager, [name for name in names if name == panel])
    service_support.stop(manager, [name for name in names if name != panel])
    if journal['certificate_state'] is not None:
        certificate_state(work, 'restore', journal['certificate_state'])
    for target, entry in zip(transaction_paths(manager), files):
        if entry is not None:
            content, mode, uid, gid = entry
            write_root_file(target, content, mode)
            os.chown(target, uid, gid)
        elif os.path.lexists(target):
            no_symlink_ancestors(target)
            target.unlink()
    service_support.reload(manager)
    http = 'v-ui-http01.socket' if manager == 'systemd' else 'v-ui-http01'
    restored = saved_configuration()
    if expected is not None:
        if restored != expected:
            raise InstallError('回退配置不匹配，已保留恢复记录')
        if journal['certificate_state'] is not None:
            before = json.loads(journal['certificate_state'])
            after = json.loads(certificate_state(work, 'snapshot'))
            pointer = before.get('current_pointer')
            if (not isinstance(pointer, dict) or pointer.get('release_id') != expected.get('release_id')
                    or after.get('current_pointer') != pointer
                    or after.get('db_exists') != before.get('db_exists')
                    or after.get('panel_binding') != before.get('panel_binding')):
                raise InstallError('原版本或证书绑定未恢复，已保留恢复记录')
    # Enabling HTTP-01 changes boot state even when the old panel was stopped.
    # Restore that opt-out before deciding whether to restart the old panel.
    if restored is not None and not restored.get('http01_enabled', True):
        service_support.disable(manager, [http])
    if journal['was_running']:
        # A provided chain can be private/self-signed. Add the exact saved
        # chain to default trust for this recovery check; retain hostname checks.
        ca = str(ROOT/'data/certs/provided-fullchain.pem') if restored['certificate_mode'] == 'provided' else None
        deadline = time.monotonic() + HTTPS_STARTUP_TIMEOUT
        started_at = time.time()
        try:
            if restored.get('http01_enabled', True):
                service_support.start(manager, [http], timeout=_startup_remaining(deadline))
            service_support.start(manager, [panel], no_wait=True, timeout=_startup_remaining(deadline))
            https_health(restored, ca, trust_saved_chain=ca is not None, deadline=deadline)
        except BaseException:
            startup_diagnostics(manager, panel, started_at)
            service_support.stop(manager, [http, panel])
            raise
    finish_transaction()
    print('已恢复上次操作前的安装配置、证书绑定和运行版本；用户、节点及订阅数据保持。')


def create_service_user():
    try:return pwd.getpwnam('v-ui')
    except KeyError:pass
    if shutil.which('useradd'):
        command(['useradd','--system','--user-group','--home-dir',str(ROOT),'--shell',
                 '/usr/sbin/nologin' if Path('/usr/sbin/nologin').exists() else '/sbin/nologin','v-ui'])
    elif shutil.which('adduser') and shutil.which('addgroup'):
        command(['addgroup','-S','v-ui'])
        command(['adduser','-S','-D','-H','-h',str(ROOT),'-s','/sbin/nologin','-G','v-ui','v-ui'])
    else:
        raise InstallError('未找到受支持的本机用户管理命令（useradd/adduser）')
    return pwd.getpwnam('v-ui')


@contextmanager
def controlling_terminal():
    # BufferedRandom (open with text r+) requires a seekable stream. A terminal
    # is not seekable; wrap unbuffered FileIO as getpass does instead.
    with open('/dev/tty', 'rb+', buffering=0) as raw:
        with io.TextIOWrapper(raw, encoding='utf-8', write_through=True) as terminal:
            yield terminal


MAX_TERMINAL_INPUT = 1024


def read_terminal_secret(terminal, prompt):
    """Read from the controlling TTY with echo disabled; never fall back."""
    try:
        descriptor = terminal.fileno()
        if not os.isatty(descriptor):
            raise OSError()
        saved = termios.tcgetattr(descriptor)
        hidden = list(saved)
        hidden[3] &= ~(termios.ECHO | termios.ECHONL)
        termios.tcsetattr(descriptor, termios.TCSAFLUSH, hidden)
        try:
            value = read_terminal_line(terminal, prompt)
        finally:
            previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT, signal.SIGTERM})
            try:
                # An overlong/aborted line must not leave a secret suffix for
                # the next shell read after echo is restored.
                termios.tcflush(descriptor, termios.TCIFLUSH)
                termios.tcsetattr(descriptor, termios.TCSADRAIN, saved)
                terminal.write('\n'); terminal.flush()
            finally:
                signal.pthread_sigmask(signal.SIG_SETMASK, previous)
        if not value or len(value) > 512:
            raise InstallError('DNS Token 输入无效')
        return value
    except (OSError, ValueError, termios.error):
        raise InstallError('无法建立隐藏输入的可信终端，未读取 DNS Token') from None


def read_terminal_line(terminal, prompt, *, retry_overlong=False):
    """Bound each read; only domain entry may discard a long line and retry."""
    def read_chunk():
        try:
            value = terminal.readline(MAX_TERMINAL_INPUT + 2)
        except (EOFError, KeyboardInterrupt):
            raise InstallError('安装已取消，尚未完成确认。') from None
        if not value:
            raise InstallError('安装已取消，终端输入已结束。')
        return value

    while True:
        terminal.write(prompt)
        terminal.flush()
        value = read_chunk()
        content = value[:-2] if value.endswith('\r\n') else value.removesuffix('\n')
        if len(content) <= MAX_TERMINAL_INPUT:
            return value.strip()
        if not retry_overlong:
            # Permission prompts never accept a truncated prefix or reuse its tail.
            raise InstallError('输入过长，安装已取消；每行最多 1024 个字符。')
        # Discard the entire physical domain line in bounded chunks. A valid-
        # looking suffix cannot become a new domain or answer another prompt.
        while not value.endswith('\n'):
            value = read_chunk()
        terminal.write('输入过长，每行最多 1024 个字符，请重新输入。\n')
        terminal.flush()


def terminal_confirm(terminal, message):
    while True:
        answer = read_terminal_line(terminal, message + ' [y/N，回车默认否]: ').lower()
        if answer in ('y', 'yes'):
            return True
        if answer in ('', 'n', 'no'):
            return False
        terminal.write('请输入 y/yes 或 n/no；回车默认否。\n')
        terminal.flush()


def tty_confirm(message):
    try:
        with controlling_terminal() as terminal:
            return terminal_confirm(terminal, message)
    except OSError:
        raise InstallError('需要交互确认；请在终端重新运行，或使用明确的非交互参数。') from None


def firewall_description(info):
    """Translate presentation only; backend IDs and detection detail stay intact."""
    detail = info['detail']
    messages = {
        'UFW active': 'UFW 已启用',
        'firewalld ingress zone is ambiguous or unavailable; manual configuration required':
            '无法唯一确定 firewalld 入站区域，需要手动配置',
        'custom nftables rules detected': '检测到自定义 nftables 规则',
        'custom iptables rules detected': '检测到自定义 iptables 规则',
        'nftables rules unavailable': '无法读取 nftables 规则，端口状态未知',
        'iptables rules unavailable': '无法读取 iptables 规则，端口状态未知',
        'no active supported local firewall detected': '未检测到已启用且受支持的本机防火墙',
    }
    prefix = 'firewalld active interface zone: '
    if detail.startswith(prefix):
        return 'firewalld 当前接口区域：' + detail[len(prefix):]
    return messages.get(detail, detail)


def firewall_preflight(args, ports, udp_ports=None):
    """Optional local-rule inspection; ordinary installs rely on real readiness.

    Declared node ports are planning inputs, not evidence of existing listeners.
    Only --open-firewall yes authorizes changes; dry-run is always read-only.
    """
    ports = sorted(set(ports))
    udp_ports = sorted(set(udp_ports or []))
    if not args.dry_run and args.open_firewall != 'yes':
        if udp_ports:
            print('节点 UDP 预检声明：' + ', '.join(str(port) + '/udp' for port in udp_ports) +
                  '；不会创建节点，也不会启用应用 UDP 转发。')
        return {'checked': False, 'tcp_ports': ports, 'udp_ports': udp_ports}
    info = firewall_support.detect()
    statuses = {port: firewall_support.port_open(info, port) for port in ports}
    udp_statuses = {port: firewall_support.port_open(info, port, protocol='udp') for port in udp_ports}
    missing = [port for port, value in statuses.items() if value is False]
    unknown = [port for port, value in statuses.items() if value is None]
    missing_udp = [port for port, value in udp_statuses.items() if value is False]
    unknown_udp = [port for port, value in udp_statuses.items() if value is None]
    def labels(tcp, udp):
        return ', '.join([str(port)+'/tcp' for port in tcp] + [str(port)+'/udp' for port in udp])
    result = {'checked': True, 'backend': info['backend'], 'missing': missing, 'unknown': unknown,
              'tcp_ports': ports, 'udp_ports': udp_ports, 'missing_udp': missing_udp, 'unknown_udp': unknown_udp,
              'allowed': [port for port, value in statuses.items() if value is True],
              'allowed_udp': [port for port, value in udp_statuses.items() if value is True]}
    print('本机防火墙：', firewall_description(info))
    print('声明的入站端口（不代表已创建节点）：', labels(ports, udp_ports))
    if udp_ports:
        print('显式节点 UDP 端口用于 QUIC 传输；此操作不会创建节点，也不会启用应用 UDP 转发。')
    for label, tcp, udp in (('allowed', result['allowed'], result['allowed_udp']),
                            ('blocked', missing, missing_udp), ('unknown', unknown, unknown_udp)):
        if tcp or udp:
            print('本机规则 ' + label + '：', labels(tcp, udp))
    if args.dry_run:
        print('外部可达性与云规则：unknown；本次只读检查不验证公网入站。')
        return result
    if missing or missing_udp:
        if info['backend'] not in ('ufw', 'firewalld') or not info.get('managed'):
            raise InstallError('当前防火墙规则不支持安全自动修改；未修改端口：' + labels(missing, missing_udp))
        try:
            if missing:
                firewall_support.open_ports(info, missing)
            if missing_udp:
                firewall_support.open_ports(info, missing_udp, protocol='udp')
        except RuntimeError:
            raise InstallError('防火墙修改未完成；请使用网络/防火墙诊断核对所选端口。') from None
        if (any(firewall_support.port_open(info, port) is not True for port in missing)
                or any(firewall_support.port_open(info, port, protocol='udp') is not True for port in missing_udp)):
            raise InstallError('无法验证防火墙修改结果')
        print('已核验所选端口的本机规则。')
    return result


def copy_private(source, target, uid, gid):
    no_symlink_ancestors(target)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chown(target.parent, uid, gid)
    fd, name = tempfile.mkstemp(prefix='.copy-', dir=target.parent)
    try:
        with os.fdopen(fd, 'wb') as out, Path(source).open('rb') as inp:
            shutil.copyfileobj(inp, out); out.flush(); os.fsync(out.fileno())
        os.chown(name, uid, gid); os.chmod(name, 0o600); os.replace(name, target)
    finally:
        if os.path.exists(name): os.unlink(name)


def _startup_remaining(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError('HTTPS startup deadline exhausted')
    return remaining


def _startup_budget(deadline):
    return min(2, _startup_remaining(deadline))


class _DeadlineReader(io.RawIOBase):
    """Bound every HTTP header read, including a peer that dribbles bytes."""
    def __init__(self, tls, deadline):
        self.tls, self.deadline = tls, deadline

    def readable(self):
        return True

    def readinto(self, buffer):
        self.tls.settimeout(_startup_budget(self.deadline))
        return self.tls.recv_into(buffer)


class _DeadlineHTTPTransport:
    def __init__(self, tls, deadline):
        self.tls, self.deadline = tls, deadline

    def makefile(self, mode):
        return io.BufferedReader(_DeadlineReader(self.tls, self.deadline))


def _startup_state(manager, name, deadline):
    try:
        return service_support.startup_state(manager, name, timeout=_startup_budget(deadline))
    except (OSError, subprocess.SubprocessError):
        return {}


def _startup_journal(name, started_at):
    """Read at most 64 KiB and spend at most three seconds on journalctl."""
    process = subprocess.Popen(['journalctl', '--unit='+name, '--since=@'+format(started_at,'.6f'),
                                '--lines=40', '--no-pager', '--output=json',
                                '--output-fields=MESSAGE'], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    deadline = time.monotonic() + 3
    chunks = []; size = 0
    try:
        while True:
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                raise TimeoutError('Startup journal collection deadline exhausted')
            ready, _, _ = select.select([process.stdout], [], [], remaining)
            if not ready:
                raise TimeoutError('Startup journal collection deadline exhausted')
            chunk = os.read(process.stdout.fileno(), min(8192, 65537-size))
            if not chunk:
                process.wait(timeout=max(.001, deadline-time.monotonic()))
                if process.returncode:
                    raise OSError('Startup journal unavailable')
                return b''.join(chunks).decode('utf-8', errors='replace')
            size += len(chunk)
            if size > 65536:
                raise OSError('Startup journal byte limit exceeded')
            chunks.append(chunk)
    finally:
        if process.poll() is None:
            process.kill()
        try:
            process.wait(timeout=1)
        finally:
            process.stdout.close()


def startup_diagnostics(manager, name, started_at):
    """Best effort, before rollback: no arbitrary service log text is disclosed."""
    try:
        print('启动失败诊断（本次启动，恢复前）：', manager, name)
        state = service_support.startup_state(manager, name, timeout=2)
        print('服务状态：', json.dumps(state, ensure_ascii=True, sort_keys=True))
        if manager != 'systemd':
            return
        raw = _startup_journal(name, started_at)
        summaries = []
        known = ('Launch code failed integrity check', 'Prepared manifest changed',
                 'Portable runtime is missing', 'Service configuration is not root-controlled',
                 'Symbolic release paths are not permitted', 'Invalid current version')
        errors = ('ModuleNotFoundError','ImportError','PermissionError','FileNotFoundError',
                  'RuntimeError','ValueError','OSError','SSLError','IntegrityError','MemoryError')
        for line in raw.splitlines():
            try:
                message = json.loads(line).get('MESSAGE', '')
            except (ValueError, AttributeError):
                continue
            if not isinstance(message, str):
                continue
            # Only fixed literals survive. Unknown passwords, URLs, tokens,
            # exception values and even partial/truncated secrets are discarded.
            safe = next((value for value in known if value in message), None)
            if safe is None:
                safe = next((value for value in errors if re.search(r'\b'+value+r'\b', message)), None)
            if safe is None:
                safe = next((value for value in ('Main process exited','Control process exited',
                    'Failed with result','Scheduled restart job','Started V-UI','Starting V-UI') if value in message),
                    '[日志正文已隐藏]')
                if safe in ('Main process exited','Control process exited'):
                    status = re.search(r'\bcode=(exited|killed|dumped), status=(\d+)\b', message)
                    if status:
                        safe += ' code='+status.group(1)+' status='+status.group(2)
            summaries.append(safe)
        # Sanitize all records before applying the terminal output limit.
        print('本次启动日志摘要：\n' + '\n'.join(summaries)[-4096:])
    except BaseException:
        # Even interruption/output failure in diagnostics cannot replace the
        # original installation exception or prevent transaction restoration.
        try:
            print('本次启动诊断不可用；继续恢复。')
        except BaseException:
            pass


def https_health(config, cafile=None, *, trust_saved_chain=False, deadline=None):
    started = time.monotonic()
    if deadline is None:
        deadline = started + HTTPS_STARTUP_TIMEOUT
    # Connect locally, verify the real hostname and chain; never use -k.
    context = ssl.create_default_context()
    if cafile:
        context.load_verify_locations(cafile=cafile)
    if trust_saved_chain:
        # Root-controlled journal restores the exact previously used chain.
        # OpenSSL may anchor that saved chain without requiring a bundled root;
        # normal hostname, signature and validity checks remain enabled.
        flag = getattr(ssl, 'VERIFY_X509_PARTIAL_CHAIN', None)
        if flag is None:
            # Python 3.9 does not expose this enum; OpenSSL 1.0.2+ defines the
            # same stable X509_V_FLAG_PARTIAL_CHAIN bit in x509_vfy.h.
            if not (ssl.OPENSSL_VERSION.startswith('OpenSSL ') and ssl.OPENSSL_VERSION_INFO >= (1,0,2)):
                raise InstallError('当前 TLS 库不支持验证原证书链；恢复记录已保留，请使用受支持的系统 Python/OpenSSL 重试')
            flag = 0x80000
        context.verify_flags |= flag
    address = {'0.0.0.0': '127.0.0.1', '::': '::1'}.get(config['bind'], config['bind'])
    manager = config.get('service_manager')
    name = 'v-ui.service' if manager == 'systemd' else 'v-ui'
    last = '尚未收到 HTTPS 响应'
    while time.monotonic() < deadline:
        try:
            if manager in ('systemd', 'openrc'):
                state = _startup_state(manager, name, deadline)
                if (state.get('ActiveState') in ('failed','inactive')
                        and state.get('SubState') != 'auto-restart' and state.get('Job') == 'none'):
                    raise InstallError('HTTPS 健康验证失败：面板服务已终止（'+json.dumps(state,sort_keys=True)+'）')
            with socket.create_connection((address, config['port']), timeout=_startup_budget(deadline)) as sock:
                sock.settimeout(_startup_budget(deadline))
                with context.wrap_socket(sock, server_hostname=config['domain']) as tls:
                    tls.settimeout(_startup_budget(deadline))
                    tls.sendall(('GET /api/auth/me HTTP/1.0\r\nHost: '+config['domain']+':'+str(config['port'])+'\r\n\r\n').encode())
                    response = http.client.HTTPResponse(_DeadlineHTTPTransport(tls, deadline))
                    try:
                        response.begin()
                        _startup_budget(deadline)
                        if response.status != 401:
                            raise InstallError('HTTPS 健康验证失败：管理员认证未被强制执行（必须为 HTTP 401）')
                    finally:
                        response.close()
                    print('HTTPS 就绪验证通过：TLS 主机名和证书链已验证，HTTP 401；用时 '+format(time.monotonic()-started,'.3f')+' 秒')
                    return
        except ssl.SSLError:
            raise InstallError('HTTPS 健康验证失败：TLS 证书、主机名或握手验证失败') from None
        except (OSError, http.client.HTTPException) as exc:
            last = type(exc).__name__
            pause = min(.25, max(0, deadline-time.monotonic()))
            if pause:
                time.sleep(pause)
    raise InstallError('HTTPS 健康验证失败：120 秒启动预算已耗尽；最后结果 '+last) from None


def require_legacy_core_installation():
    names = ('CORE_UPDATE_PENDING.json', 'core-selection.json', 'core-selection.fence.json',
             'core-selection.lock', '.core-update-active', '.core-update-history')
    try:
        fd = os.open(CONFIG_DIR, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return
    except OSError:
        raise InstallError('核心维护状态不可读取，已停止安装') from None
    try:
        for name in names:
            try:
                os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            except OSError:
                raise InstallError('核心维护状态不可读取，已停止安装') from None
            raise InstallError('检测到独立核心选择或未完成事务，已停止普通应用安装或升级')
    finally:
        os.close(fd)


def check_legacy_core_data(work):
    # The controller has already been verified against the selected kit. The
    # non-root child reads only bounded runtime-state files and changes no data.
    code = ('import sys; from pathlib import Path; '
            'sys.path.insert(0,sys.argv[1]); '
            'from app.release_tools import _require_legacy_runtime_states; '
            '_require_legacy_runtime_states(Path(sys.argv[2]))')
    try:
        as_service([sys.executable, '-B', '-I', '-S', '-c', code, str(work), str(ROOT / 'data')],
                   capture=True, cwd=ROOT)
    except subprocess.CalledProcessError:
        raise InstallError('无法确认原核心运行状态，已停止应用升级或恢复') from None


def _origin_sdk_bytes(path, limit):
    """Read a bounded regular no-follow SDK inode; trust comes from the
    independently supplied whole-table digest, not pathname ownership.
    """
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        before=os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or not 0<before.st_size<=limit:
            raise InstallError('来源校验 SDK 文件类型或大小无效')
        raw=bytearray()
        while len(raw)<=limit:
            chunk=os.read(fd,min(65536,limit+1-len(raw)))
            if not chunk:break
            raw.extend(chunk)
        def identity(info):
            return (info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,
                    info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns)
        if (identity(os.fstat(fd))!=identity(before) or identity(Path(path).lstat())!=identity(before)
                or len(raw)!=before.st_size):
            raise InstallError('来源校验 SDK 文件在读取时发生变化')
        return bytes(raw)
    finally:os.close(fd)


def record_application_origin(args, snapshot):
    kit=getattr(args,'control_kit',None);pin=getattr(args,'control_kit_sha',None)
    if kit is None and pin is None:
        if getattr(args,'control_kit_local_target_only',False):
            raise InstallError('来源校验目标选项必须与 SDK 及摘要一起提供')
        # Standalone legacy installation remains supported. Its metadata alone
        # cannot acquire the new independent core compatibility qualification.
        return False
    if os.geteuid()!=0 or getattr(args,'dry_run',False):
        raise InstallError('来源记录仅用于锁内 Root 正常安装')
    if kit is None or not re.fullmatch(r'[a-f0-9]{64}',pin or ''):
        raise InstallError('来源校验 SDK 目录与独立摘要必须一起提供')
    kit=Path(kit).absolute()
    table=_origin_sdk_bytes(kit/'SHA256SUMS',64000)
    if hashlib.sha256(table).hexdigest()!=pin:
        raise InstallError('来源校验 SDK 摘要不匹配，尚未准备候选')
    entries={}
    try:lines=table.decode('ascii').splitlines()
    except UnicodeError:
        raise InstallError('来源校验 SDK 清单编码无效') from None
    for line in lines:
        match=re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9._-]+)',line)
        if not match or match[2] in entries:
            raise InstallError('来源校验 SDK 清单格式无效')
        entries[match[2]]=match[1]
    code=_origin_sdk_bytes(kit/'install_ops_control.py',4_000_000)
    if hashlib.sha256(code).hexdigest()!=entries.get('install_ops_control.py'):
        raise InstallError('来源校验器字节不匹配，尚未准备候选')
    # Execute authenticated code from a held anonymous FD. Even a caller-owned
    # archive-temp parent cannot replace an executable pathname between checks
    # and exec. The fixed bootstrap rechecks descriptor bytes before compiling.
    bootstrap = """import hashlib,os,stat,sys
fd=int(sys.argv[1]);expected=sys.argv[2]
info=os.fstat(fd)
assert stat.S_ISREG(info.st_mode) and info.st_uid==0 and stat.S_IMODE(info.st_mode)==0o600 and info.st_nlink in (0,1)
assert 0<info.st_size<=4000000
raw=os.pread(fd,info.st_size+1,0)
after=os.fstat(fd)
keys=('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
assert len(raw)==info.st_size and all(getattr(info,k)==getattr(after,k) for k in keys)
assert hashlib.sha256(raw).hexdigest()==expected
sys.argv=['<verified-sdk-origin>']+sys.argv[3:]
exec(compile(raw,'<verified-sdk-origin>','exec'),{'__name__':'__main__','__file__':'<verified-sdk-origin>'})
"""
    directory=getattr(args,'archive_temp_dir',None) or '/var/tmp'
    with tempfile.TemporaryFile(prefix='vui-origin-sdk-',dir=directory) as verifier:
        verifier.write(code);verifier.flush();os.fsync(verifier.fileno());os.fchmod(verifier.fileno(),0o600)
        command_line=['/usr/bin/python3','-B','-I','-S','-c',bootstrap,str(verifier.fileno()),
                      entries['install_ops_control.py'],'--kit',str(kit),'--sha256',pin,
                      '--record-origin-fd',str(snapshot.fileno())]
        if getattr(args,'control_kit_local_target_only',False):command_line.append('--local-target-only')
        try:
            subprocess.run(command_line,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,pass_fds=(snapshot.fileno(),verifier.fileno()),cwd='/',
                env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LANG':'C.UTF-8','HOME':'/'},timeout=300)
        except (OSError,subprocess.SubprocessError):
            raise InstallError('应用原包来源未完成持久记录；尚未执行候选准备') from None
    return True


def install(args):
    validate_options(args)
    snapshot, archive, meta = verify_archive(args.bundle, args.sha256, temp_dir=getattr(args, 'archive_temp_dir', None))
    with snapshot, archive:
        return install_verified(args, snapshot, archive, meta)


def install_verified(args, snapshot, archive, meta):
    require_legacy_core_installation()
    existing=CONFIG.exists()
    info=check_platform()
    manager=info['init']
    check_reserved(existing,manager)
    ipv6=probe_ipv6()
    config = {'installer': 1, 'domain': args.domain, 'email': args.email, 'admin': args.admin,
              'port': args.port, 'bind': args.bind, 'origin': f'https://{args.domain}:{args.port}',
              'certificate_mode':'provided' if args.cert else 'managed','ipv6':ipv6,
              'service_manager':manager,'distro':info['name'],'target':info['target'],
              'bootstrap_python':str(Path(sys.executable).resolve()),'node_port':args.node_port}
    method = getattr(args, 'certificate_method', None) or ('provided' if args.cert else 'http-01')
    config['certificate_method'] = method
    config['http01_enabled'] = method == 'http-01' or bool(getattr(args, 'enable_http01', False))
    if method == 'dns-01' and getattr(args, 'dns_zone', None):
        config['dns_zone'] = args.dns_zone
    if existing:
        saved = json.loads(CONFIG.read_text())
        config['http01_enabled'] = saved.get('http01_enabled', True) or bool(getattr(args, 'enable_http01', False))
        config['ca_authorizations'] = list(ca_authorizations(saved))
        if hasattr(args, '_existing_config') and saved != args._existing_config:
            raise InstallError('安装配置在确认后发生变化，请重新运行；未覆盖其他修改')
        if saved.get('service_manager','systemd') != manager:
            raise InstallError('升级时不支持自动更换服务管理器')
        fields = ('admin', 'certificate_mode') if getattr(args, '_reconfigure', False) else (
            'domain','email','admin','port','bind','certificate_mode')
        if any(saved.get(k) != config[k] for k in fields):
            raise InstallError('现有实例配置与参数不一致，拒绝静默修改')
        config['ipv6']=saved.get('ipv6',ipv6)
        if not args.upgrade and saved.get('ready'):
            raise InstallError('安装已存在，请使用校验通过的安装包和 --upgrade 升级')
        if saved['port'] != args.port:
            check_port(args.port, args.bind)
        if config['http01_enabled'] and not saved.get('http01_enabled', True):
            check_port(80)
            if config['ipv6']: check_port(80, '::')
        if args.node_udp_port:
            print('现有安装：已跳过节点 UDP 绑定探测，避免与运行中节点冲突；请手动核对节点端口归属。')
    else:
        if config['http01_enabled']:
            check_port(80)
            if ipv6: check_port(80,'::')
        check_port(args.port,args.bind)
        # This is a reference declaration: installation creates no TCP node.
        # Only an explicitly requested dry-run probes it, without reserving it
        # or making a node conflict a panel-install failure.
        if args.dry_run and args.node_port not in (80, args.port):
            for bind in ('0.0.0.0', '::') if ipv6 else ('0.0.0.0',):
                try:
                    check_port(args.node_port, bind)
                except InstallError:
                    print('声明节点 TCP 端口 ' + str(args.node_port) + '/tcp（' + bind +
                          '）当前不可绑定；仅供参考，不创建或预留节点端口。')
        # UDP and TCP can share a number, but each needs its own bind probe.
        # Do not infer QUIC ports from the default TCP node port.
        for port in args.node_udp_port:
            check_port(port,'0.0.0.0',protocol='udp')
            if ipv6:check_port(port,'::',protocol='udp')
    if args.cert:
        if Path(args.cert).is_symlink() or Path(args.key).is_symlink():
            raise InstallError('证书输入必须为普通文件')
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(args.cert, args.key)
    firewall_ports = [args.port, args.node_port] + ([80] if config['http01_enabled'] else [])
    firewall=firewall_preflight(args,sorted(set(firewall_ports)),args.node_udp_port)
    if not args.cert and args.accept_terms:
        record = {'domain': args.domain, 'environment': 'production'}
        records = config.setdefault('ca_authorizations', [])
        if record not in records:
            if len(records) >= 64:
                raise InstallError('CA 授权记录达到上限，未修改配置')
            records.append(record)
    if args.dry_run:
        print(json.dumps({'checks':'passed','no_changes':True,'domain':args.domain,
              'release_id':meta['release_id'],'distro':info,'service_manager':manager,
              'services':list(service_support.service_paths(manager)),'firewall':firewall,
              'certificate_mode':config['certificate_mode'], 'certificate_method': method,
              'http01_enabled': config['http01_enabled']},indent=2))
        return
    if os.geteuid() != 0:
        raise InstallError('请使用 sudo 运行安装器；安装后的应用不会以 root 运行')
    record_application_origin(args,snapshot)
    if not existing:
        account=create_service_user();ROOT.mkdir(mode=0o700);os.chown(ROOT,account.pw_uid,account.pw_gid)
        config['ready'] = False
        write_root_file(CONFIG, json.dumps(config, indent=2).encode())
    account=pwd.getpwnam('v-ui')
    uid, gid = account.pw_uid, account.pw_gid
    previous = json.loads((ROOT/'CURRENT.json').read_text())['release_id'] if (ROOT/'CURRENT.json').exists() else None
    managed_paths=list(service_support.service_paths(manager).values())
    panel_name='v-ui.service' if manager=='systemd' else 'v-ui'
    http_name='v-ui-http01.socket' if manager=='systemd' else 'v-ui-http01'
    was_running=service_support.is_active(manager,panel_name)
    # A tiny verified controller is extracted as data; it is never executed as root.
    # Its complete stdlib closure runs with isolated/no-site Python, so cwd,
    # PYTHONPATH and service-user site hooks cannot supply its dependencies.
    with tempfile.TemporaryDirectory(prefix='.installer-', dir=ROOT) as directory:
        work = Path(directory); os.chown(work, uid, gid)
        bundle = work / 'bundle.zip'
        snapshot.seek(0)
        with _PrivateArchiveFile(bundle.open('xb')) as output:
            shutil.copyfileobj(snapshot, output, STREAM_CHUNK)
            output.finish_writes()
        os.chmod(bundle, 0o600); os.chown(bundle, uid, gid)
        extract_controller(archive, work, uid, gid)
        controller = work/'scripts/deploy.py'
        if existing:
            check_legacy_core_data(work)
        prepared = ROOT/'releases'/meta['release_id']/'READY.json'
        if not prepared.exists():
            as_service([sys.executable,'-B','-I','-S',str(controller),'--root',str(ROOT),'stage',str(bundle),'--sha256',args.sha256])
        elif json.loads(prepared.read_text()).get('archive_sha256') != args.sha256:
            raise InstallError('已准备的版本对应另一安装包校验值，拒绝覆盖')
        supervised = bool(existing and getattr(args, 'unattended_upgrade', False))

        if supervised and (previous != saved.get('release_id') or not (ROOT/'data/v-ui.db').is_file()):
            raise InstallError('原运行版本或数据库未确认，未停止服务')

        def apply_changes():
            stopped = False
            committed = False
            startup_started_at = None
            try:
                if existing:
                    if not supervised:
                        begin_transaction(work, manager, was_running)
                    stopped = True
                    present = [name for name, path in service_support.service_paths(manager).items() if path.exists()]
                    if panel_name in present: service_support.stop(manager,[panel_name])
                    others = [name for name in present if name != panel_name]
                    if others: service_support.stop(manager, others)
                stopped = True
                if supervised and not (ROOT/'data/v-ui.db').is_file():
                    raise InstallError('无法确认停服后的数据库，未切换版本')
                if existing and (ROOT/'data/v-ui.db').exists():
                    target = ROOT/('before-upgrade-'+str(time.time_ns())+'.zip')
                    as_service([sys.executable,'-B','-I','-S',str(controller),'--root',str(ROOT),'backup',str(target)])
                    print('升级前私有备份：', target)
                if existing:
                    begin_transaction(work, manager, was_running, stopped=True)
                    if saved['bind'] != args.bind and saved['port'] == args.port:
                        check_port(args.port, args.bind)
                as_service([sys.executable,'-B','-I','-S',str(controller),'--root',str(ROOT),'activate',meta['release_id']])
                release=ROOT/'releases'/meta['release_id']
                runtime_python=release/'runtime/python/bin/python3'
                config['bootstrap_python']=str(runtime_python)
                with archive.open('deploy/system_launcher.py') as source:
                    write_root_file(CONTROL/'launcher.py', source)
                for path,(value,mode) in service_support.service_files(config).items():
                    write_root_file(path,value.encode(),mode)
                write_root_file(CONFIG, json.dumps({**config, 'ready': False}, indent=2).encode())
                service_support.reload(manager)
                if config['http01_enabled']:
                    service_support.enable_start(manager,[http_name])
                release=ROOT/'releases'/meta['release_id'];python=runtime_python;payload=release/'payload'
                if args.cert:
                    copy_private(args.cert, ROOT/'data/certs/provided-fullchain.pem', uid, gid)
                    copy_private(args.key, ROOT/'data/certs/provided-privkey.pem', uid, gid)
                else:
                    if existing:
                        certificate_state(work, 'contact', args.domain, args.email)
                    bootstrap_managed_certificate(python, payload, args)
                    if existing:
                        certificate_state(work, 'contact', args.domain, args.email)
                startup_started_at = time.time()
                deadline = time.monotonic() + HTTPS_STARTUP_TIMEOUT
                service_support.enable_start(manager,[panel_name], no_wait=True, timeout=_startup_remaining(deadline))
                https_health(config, args.health_ca, trust_saved_chain=getattr(args, 'unattended_upgrade', False) and config['certificate_mode'] == 'provided', deadline=deadline)
                with provision_initial_account(python, payload, config, require_existing=getattr(args, 'unattended_upgrade', False)):
                    write_root_file(CONFIG, json.dumps({**config, 'ready': True, 'release_id': meta['release_id']}, indent=2).encode())
                    if existing: finish_transaction()
                    committed = True
            except BaseException:
                if startup_started_at is not None and not committed:
                    startup_diagnostics(manager, panel_name, startup_started_at)
                if stopped and not committed and not supervised:
                    if existing and os.path.lexists(CONFIG_DIR/TRANSACTION_NAME):
                        # Keep the durable journal if any recovery step fails. A
                        # later run recovers it before showing configuration choices.
                        recover_transaction(work)
                    else:
                        present = service_support.service_paths(manager)
                        service_support.stop(manager, [name for name, path in present.items() if path.exists()])
                        if was_running:
                            service_support.start(manager,([http_name] if config['http01_enabled'] else [])+[panel_name])
                raise

        if supervised:
            supervise_upgrade(work, saved, manager, was_running, apply_changes)
        else:
            apply_changes()
    print('检测到 Linux：',info['name'],'|',info['arch'],info['libc'],'|',manager)
    print('安装完成，面板登录及证书管理地址如下：')
    print('已安装版本：',meta['release_id'])
    print('面板地址及首次凭据已通过私有终端交付；已有账户保持不变。')
    print('SSH 和无关网站服务未被修改。防火墙仅在明确确认后修改。')


def read_configuration(args):
    """Read missing first-install choices from the controlling terminal only."""
    interactive = getattr(args, 'interactive', False)
    saved = saved_configuration()
    if saved is not None:
        read_existing_configuration(args, saved)
        return
    if args.bind is None:
        args.bind = '0.0.0.0'
    # Explicit values are authoritative and still fail strictly. Validate before
    # asking for an email or CA consent, including in an interactive invocation.
    if args.domain:
        args.domain = fqdn(args.domain)
    if interactive or not args.domain or not args.email:
        with controlling_terminal() as terminal:
            def ask(prompt, default=None, *, retry_overlong=False):
                value = read_terminal_line(terminal, prompt, retry_overlong=retry_overlong)
                return value if value else default

            if not args.domain:
                while True:
                    value = ask('面板域名（例如 panel.example.com）: ', retry_overlong=True)
                    try:
                        args.domain = fqdn(value)
                    except InstallError as exc:
                        terminal.write(str(exc) + '，请重新输入。\n')
                        terminal.flush()
                    else:
                        break
            if not args.email:
                args.email = ask('联系邮箱: ')
            if interactive:
                for attr, prompt, default in (
                        ('port', '面板 HTTPS 端口 [8443]: ', 8443),
                        ('node_port', '默认节点 TCP 端口 [10443]: ', 10443)):
                    if getattr(args, attr) is None:
                        value = ask(prompt, str(default))
                        if not value.isascii() or not value.isdecimal() or not 1024 <= int(value) <= 65535:
                            raise InstallError('请使用 1024–65535 范围内的非特权端口')
                        setattr(args, attr, int(value))
            if (interactive and hasattr(args, 'certificate_method')
                    and args.certificate_method is None and not args.cert):
                while True:
                    choice = ask('证书方式：1) HTTP-01  2) Cloudflare DNS-01  3) 已有证书 [1]: ', '1')
                    if choice in ('1', '2', '3'):
                        args.certificate_method = {'1': 'http-01', '2': 'dns-01', '3': 'provided'}[choice]
                        break
                    terminal.write('请输入 1、2 或 3。\n'); terminal.flush()
            if getattr(args, 'certificate_method', None) == 'provided' and not args.cert:
                args.cert = ask('证书链文件路径: ')
                args.key = ask('私钥文件路径: ')
            if getattr(args, 'certificate_method', None) == 'dns-01' and not getattr(args, 'dns_zone', None):
                args.dns_zone = fqdn(ask('Cloudflare DNS 区域（例如 example.com）: '))
            if not args.cert and not args.accept_terms:
                args.accept_terms = terminal_confirm(terminal,
                    '我控制该域名，并同意 https://letsencrypt.org/repository/ 的 CA 条款及公开证书记录')
    for attr, default in (('admin', 'vui_'+secrets.token_hex(6)), ('port', 8443), ('node_port', 10443)):
        if getattr(args, attr) is None:
            setattr(args, attr, default)


def read_existing_configuration(args, saved):
    """Choose intent before collecting values; an upgrade never reinitializes data."""
    args._existing_config = saved
    if args.admin is not None and args.admin != saved['admin']:
        raise InstallError('已有管理员账户会保留；账户改名请在面板中操作，不通过安装器改写')
    mode = saved['certificate_mode']
    method = saved.get('certificate_method', 'provided' if mode == 'provided' else 'http-01')
    if getattr(args, 'certificate_method', None) not in (None, method):
        raise InstallError('已有安装保留原证书方式；请在面板管理绑定，不通过升级切换验证方式')
    if getattr(args, 'dns_zone', None) not in (None, saved.get('dns_zone')):
        raise InstallError('已有 DNS 区域保持不变；凭据调整请在面板处理')
    args.certificate_method = method
    args.dns_zone = saved.get('dns_zone')
    if bool(args.cert) != bool(args.key):
        raise InstallError('请同时提供 --cert 和 --key；原证书和配置未更改')
    if mode == 'managed' and (args.cert or args.key):
        raise InstallError('本次操作保留原证书模式，不支持从托管证书切换到自带证书')
    if mode == 'provided':
        args.cert = args.cert or str(ROOT/'data/certs/provided-fullchain.pem')
        args.key = args.key or str(ROOT/'data/certs/provided-privkey.pem')
    fields = ('domain', 'email', 'port', 'bind', 'node_port')
    original = {key: saved.get(key, 10443) for key in fields}
    supplied = {key: getattr(args, key) for key in fields if getattr(args, key) is not None
                and getattr(args, key) != ''}
    if 'domain' in supplied:
        supplied['domain'] = fqdn(supplied['domain'])
    requested = {key: value for key, value in supplied.items() if value != original[key]}
    if not getattr(args, 'interactive', False):
        if requested:
            raise InstallError('参数与已有配置不一致：'+', '.join(requested)+'；请使用短命令交互选择“修改配置”')
        for key, value in original.items(): setattr(args, key, value)
        args.admin = saved['admin']
        if not args.cert and has_ca_authorization(saved, args.domain):
            args.accept_terms = True
        return
    # --upgrade is already an explicit choice, but cannot silently change values.
    edit = False
    with controlling_terminal() as terminal:
        terminal.write('检测到已有安装（'+('已完成' if saved['ready'] else '尚未完成，可继续安装')+'）。\n')
        terminal.write(f"原面板：https://{saved['domain']}:{saved['port']}\n"
                       f"原联系邮箱：{saved['email']}\n初始管理员记录：{saved['admin']}（已有账户保留，以面板实际为准）\n"
                       f"监听地址：{saved['bind']}；节点 TCP 预检端口：{original['node_port']}\n")
        terminal.flush()
        if not args.upgrade or requested:
            while True:
                answer = read_terminal_line(terminal,
                    '1) 沿用原配置'+('升级' if saved['ready'] else '继续安装')+
                    '  2) 修改配置后继续  0) 取消\n请选择 [1/2/0，回车取消]: ')
                if answer in ('', '0'):
                    raise InstallError('已取消，原配置和数据未更改')
                if answer == '1' and requested:
                    terminal.write('命令参数与原配置不一致：'+', '.join(requested)+'；请选择 2 修改，或取消后不带这些参数重试。\n')
                    terminal.flush()
                elif answer in ('1', '2'):
                    edit = answer == '2'
                    break
                else:
                    terminal.write('请输入 1、2 或 0。\n'); terminal.flush()
        for key, value in original.items(): setattr(args, key, value)
        args.admin = saved['admin']
        if mode == 'provided' and not all(Path(value).is_file() for value in (args.cert, args.key)):
            terminal.write('上次自带证书尚未保存完成，请提供原证书及私钥文件路径；不会改为自动签发。\n')
            for key, label in (('cert', '证书链文件路径'), ('key', '私钥文件路径')):
                while True:
                    value = read_terminal_line(terminal, label+': ')
                    if value and Path(value).is_file() and not Path(value).is_symlink():
                        setattr(args, key, value)
                        break
                    terminal.write('请输入现有普通文件的路径，请重新输入。\n'); terminal.flush()
        if edit:
            terminal.write('回车保留显示值。管理员账户、证书模式和已有节点均保留；节点端口只用于预检和防火墙提示，不改写已有节点。\n')
            for key, label in (('domain', '面板域名'), ('email', '联系邮箱'), ('port', '面板 HTTPS 端口'),
                               ('bind', '监听 IP'), ('node_port', '节点 TCP 预检端口')):
                default = supplied.get(key, original[key])
                while True:
                    value = read_terminal_line(terminal, f'{label} [{default}]: ', retry_overlong=key == 'domain')
                    value = value or str(default)
                    try:
                        if key == 'domain': value = fqdn(value)
                        elif key == 'email':
                            if not re.fullmatch(r'[A-Za-z0-9._%+\-]+@[^@]+', value) or len(value) > 254:
                                raise InstallError('联系邮箱无效')
                            local, host = value.rsplit('@', 1)
                            value = local+'@'+fqdn(host)
                        elif key in ('port', 'node_port'):
                            if not value.isascii() or not value.isdecimal() or not 1024 <= int(value) <= 65535:
                                raise InstallError('请使用 1024–65535 范围内的非特权端口')
                            value = int(value)
                        else: value = str(ipaddress.ip_address(value))
                    except (InstallError, ValueError) as exc:
                        terminal.write(str(exc)+'，请重新输入。\n'); terminal.flush()
                    else:
                        setattr(args, key, value)
                        break
            changes = [f'{key}: {original[key]} → {getattr(args, key)}' for key in fields
                       if getattr(args, key) != original[key]]
            terminal.write('变更内容：\n'+('\n'.join(changes) if changes else '无配置变化')+'\n')
            terminal.flush()
            if not terminal_confirm(terminal, '确认保留数据，按上述配置继续安装'):
                raise InstallError('已取消，原配置和数据未更改')
        if not args.cert and has_ca_authorization(saved, args.domain):
            args.accept_terms = True
        if not args.cert and not args.accept_terms:
            args.accept_terms = terminal_confirm(terminal,
                '我控制该域名，并同意 https://letsencrypt.org/repository/ 的 CA 条款及公开证书记录')
    args.upgrade = True
    args._reconfigure = edit


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bundle', required=True, type=Path); p.add_argument('--sha256', required=True)
    p.add_argument('--control-kit',type=Path,help=argparse.SUPPRESS)
    p.add_argument('--control-kit-sha',help=argparse.SUPPRESS)
    p.add_argument('--control-kit-local-target-only',action='store_true',help=argparse.SUPPRESS)
    p.add_argument('--archive-temp-dir', type=Path, help='私有校验快照使用的现有磁盘目录（默认 /var/tmp；低内存主机请避免 tmpfs）')
    p.add_argument('--domain'); p.add_argument('--email'); p.add_argument('--admin')
    p.add_argument('--port',type=int);p.add_argument('--bind')
    p.add_argument('--node-port',type=int,help='需要预检或放行的默认节点 TCP 端口')
    p.add_argument('--interactive',action='store_true',help='交互填写域名、邮箱和端口；首次管理员自动生成')
    p.add_argument('--node-udp-port',type=int,action='append',default=[],metavar='PORT',
                   help='显式预检或放行的节点 UDP/QUIC 端口，可重复指定；不会创建节点')
    p.add_argument('--open-firewall',choices=['ask','yes','no'],default='ask')
    p.add_argument('--assume-external-ports-open',action='store_true',help='兼容旧调用；本机检测不能证明云安全组或公网已放行')
    p.add_argument('--accept-terms', action='store_true'); p.add_argument('--upgrade', action='store_true')
    p.add_argument('--unattended-upgrade', action='store_true',
                   help='仅沿用完整已有安装升级；拒绝新账户、新 CA 授权及未完成事务')
    p.add_argument('--cert'); p.add_argument('--key')
    p.add_argument('--certificate-method', choices=['http-01', 'dns-01', 'provided'],
                   help='首次安装证书方式；默认 HTTP-01，已有证书可由 --cert/--key 指定')
    p.add_argument('--dns-zone', help='Cloudflare DNS 区域；Token 仅通过隐藏终端输入')
    p.add_argument('--enable-http01', action='store_true',
                   help='显式启用自有 HTTP-01 服务和 80 端口检查，供后续 HTTP 证书使用')
    p.add_argument('--recover-dns', action='store_true',
                   help='在可信本机终端明确修复未完成 DNS 首装的凭据或 TXT 清理；不绕过冷却和恢复授权')
    p.add_argument('--health-ca', help='可选的私有 CA 信任文件，仅用于自带证书的 HTTPS 健康验证')
    p.add_argument('--dry-run',action='store_true')
    args = p.parse_args()
    if os.geteuid() != 0 and not args.dry_run:
        raise InstallError('请使用 sudo 运行此受保护安装器')
    os.umask(0o077)
    if args.unattended_upgrade:
        if not args.upgrade or args.interactive or args.dry_run or args.accept_terms:
            raise InstallError('无人值守仅适用于明确升级，不接受新 CA 条款')
        saved = saved_configuration()
        if saved is None or saved.get('ready') is not True or os.path.lexists(CONFIG_DIR/TRANSACTION_NAME):
            raise InstallError('无人值守升级要求完整已有安装，不能自动恢复未完成事务')
        if saved['certificate_mode'] == 'managed' and not has_ca_authorization(saved, saved['domain']):
            raise InstallError('缺少原 CA 授权，必须由本机管理员确认')
        if saved['certificate_mode'] == 'provided':
            args.health_ca = str(ROOT/'data/certs/provided-fullchain.pem')
    if args.dry_run:
        if os.path.lexists(CONFIG_DIR/TRANSACTION_NAME):
            raise InstallError('检测到未完成的配置事务；只读预检不会恢复或修改安装，请正常运行安装器恢复')
        read_configuration(args)
        if args.health_ca and not args.cert:
            raise InstallError('--health-ca 仅用于显式提供的证书，不用于 ACME 验证')
        install(args)
        return
    # Config selection and application share the same lease. Never accept a
    # stale menu choice from another concurrent installer.
    with installation_signals(), _installation_lock(INSTALL_LOCK):
        require_legacy_core_installation()
        if args.unattended_upgrade:
            current = saved_configuration()
            if current != saved or os.path.lexists(CONFIG_DIR/TRANSACTION_NAME):
                raise InstallError('安装状态已变化，无人值守升级已停止')
        snapshot, archive, meta = verify_archive(args.bundle, args.sha256,
            temp_dir=getattr(args, 'archive_temp_dir', None))
        with snapshot, archive:
            if os.path.lexists(CONFIG_DIR/TRANSACTION_NAME):
                info = check_platform()
                check_reserved(True, info['init'])
                account = pwd.getpwnam('v-ui')
                with tempfile.TemporaryDirectory(prefix='.recovery-', dir=ROOT) as temporary:
                    work = Path(temporary); os.chown(work, account.pw_uid, account.pw_gid)
                    extract_controller(archive, work, account.pw_uid, account.pw_gid)
                    check_legacy_core_data(work)
                    recover_transaction(work)
            read_configuration(args)
            if args.health_ca and not args.cert:
                raise InstallError('--health-ca 仅用于显式提供的证书，不用于 ACME 验证')
            validate_options(args)
            install_verified(args, snapshot, archive, meta)


if __name__ == '__main__':
    try:
        main()
    except UpgradeRolledBack:
        raise SystemExit(76)
    except UpgradeNeedsRecovery:
        raise SystemExit(77)
    except (InstallError, OSError, ValueError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        print('安装已停止：' + str(exc), file=sys.stderr)
        raise SystemExit(1)
