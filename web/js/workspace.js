'use strict';
(() => {
    const $ = id => document.getElementById(id);
    let savedRevision = '', savedForm = '', editNumber = 0, catalog = null, issued = null, issuedNumber = 0, busy = false;
    let nodeRevision = '', nodeReadNumber = 0;
    let formatEligibility = new Map(), nodeLabels = new Map(), handoff = null, uncertain = '', rotationId = null;
    let writing = false, downloading = false;
    const formatLabels = {'mihomo.yaml':'Mihomo YAML', raw:'Base64', 'sing-box.json':'sing-box JSON'};
    let initialized = false, initialAuthExpired = false;
    let workspaceSection = globalThis.VUI_NAV?.route().id === 'subscriptions' ? 'subscriptions' : 'routing';
    const sectionScroll = new Map();
    function selectSection() {
        const next = globalThis.VUI_NAV?.route().id === 'subscriptions' ? 'subscriptions' : 'routing';
        if (next !== workspaceSection) {
            sectionScroll.set(workspaceSection, globalThis.scrollY || 0);
            handoff = null;
            hideIssued(); // Never revive an issued token when returning to a section.
            workspaceSection = next;
            globalThis.scrollTo?.(0, sectionScroll.get(next) || 0);
        }
        document.querySelectorAll('[data-workspace-section]').forEach(section => {
            section.hidden = section.dataset.workspaceSection !== workspaceSection;
        });
    }
    globalThis.VUI_NAV?.subscribe(selectSection);
    selectSection();
    if (workspaceSection === 'subscriptions') handoff = globalThis.VUI_NAV?.consumeSubscriptionNode?.() || null;
    if (handoff && globalThis.VUI_NAV?.nodeReturnURL) $('return-nodes').href = VUI_NAV.nodeReturnURL(handoff);
    $('return-nodes').addEventListener('click', event => {
        if (writing && event.button === 0 && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) event.preventDefault();
    });
    const validNodeRevision = value => typeof value === 'string' && value.length === 64 && /^[0-9a-f]{64}$/.test(value);
    const sameSavedRevision = (revision, plan) => typeof revision === 'string' && revision.length === 64 && /^[0-9a-f]{64}$/.test(revision) && plan?.revision === revision;
    const nodeRefreshGuidance = '请点击“刷新节点和订阅”，重新选择节点后创建订阅。';
    const nodeSelectionConflict = 'Subscription node selection changed; refresh nodes and select them again';
    const notice = (text, error = false) => { $('notice').textContent = text; $('notice').className = error ? 'error' : ''; };
    // Safe defaults are suggestions only; existing saved routing remains authoritative.
    if(!$('label').value)$('label').value='我的节点';
    if(!$('server').value)$('server').value=location.hostname;
    const element = (tag, text, attrs = {}) => {
        const node = document.createElement(tag);
        if (text !== null) node.textContent = text;
        Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
        return node;
    };
    let sessionCheck = 0;
    const expireSession = () => {
        if (initialAuthExpired) return;
        initialAuthExpired = true; handoff = null; $('initial-retry').hidden = true;
        hideIssued(); invalidateNodes(); $('workspace').hidden = true;
        globalThis.VUI_NAV ? VUI_NAV.replaceLogin() : location.replace('/login');
    };
    // One deadline includes headers and body. A tardy response cannot commit UI state.
    async function request(url, options = {}, consume = response => response.json()) {
        const controller = new AbortController();
        if (options.method && options.method !== 'GET' && !url.endsWith('/preview')) writing = true;
        let timer;
        const deadline = new Promise((_, reject) => {
            timer = setTimeout(() => {
                reject(new Error('请求超时，请刷新记录核对结果。'));
                controller.abort();
            }, 15000);
        });
        const read = async () => {
            const response = await fetch(url, {credentials:'same-origin', cache:'no-store', ...options,
                signal:controller.signal, headers:{'X-VUI-Request':'1', ...(options.body ? {'Content-Type':'application/json'} : {}), ...(options.headers || {})}});
            if (controller.signal.aborted) throw new Error('请求已过期');
            if (!response.ok) {
                let text = response.status === 401 ? '登录已过期' : '请求未完成';
                if (response.status !== 401) {
                    try { const value = await response.json(); text = typeof value.detail === 'string' ? value.detail : '输入格式不正确，未保存'; } catch {}
                }
                throw Object.assign(new Error(text), {status:response.status});
            }
            return {headers:response.headers, value:await consume(response)};
        };
        try { return await Promise.race([read(), deadline]); }
        catch (error) {
            if (error.status === 401 && url !== '/api/auth/me') expireSession();
            throw error;
        } finally {
            clearTimeout(timer);
            if (options.method && options.method !== 'GET') writing = false;
        }
    }
    async function json(url, options) { return (await request(url, options)).value; }
    async function verifySession(clear = false) {
        if (initialAuthExpired) return;
        if (clear) hideIssued();
        const check = ++sessionCheck;
        try { await json('/api/auth/me'); }
        catch (error) {
            if (check !== sessionCheck) return;
            if (error.status === 401) expireSession();
            else { hideIssued(); notice('登录状态未确认，已清除地址。请重新核对登录。', true); }
        }
    }
    try {
        const channel = new BroadcastChannel('vui-admin-session');
        channel.onmessage = event => { if (event.data === 'session-ended') void verifySession(true); };
    } catch { /* Focus revalidation also works without BroadcastChannel. */ }
    addEventListener('focus', () => { if (initialized) void verifySession(); });
    const lines = value => value.split(/\r?\n/).map(v => v.trim()).filter(Boolean);
    function collect() {
        const presets = Object.fromEntries([...document.querySelectorAll('[data-preset]')].map(n => [n.dataset.preset, n.checked]));
        const intranet = [...document.querySelectorAll('.zone')].map(n => ({suffix:n.querySelector('[data-suffix]').value.trim(),
            nameservers:n.querySelector('[data-dns]').value.split(/[\s,]+/).filter(Boolean)}));
        return {mode:$('mode').value, direct_domains:lines($('direct').value), proxy_domains:lines($('proxy').value),
            presets, bypass_cgnat:$('cgnat').checked, intranet};
    }
    const fingerprint = value => JSON.stringify(value, (_, item) => item && typeof item === 'object' && !Array.isArray(item) ? Object.fromEntries(Object.entries(item).sort(([a], [b]) => a.localeCompare(b))) : item);
    const dirty = () => savedForm !== fingerprint(collect());
    function updateState() {
        $('save-state').textContent = dirty() ? '有未保存草稿 · 订阅仍使用旧设置' : '已与保存版本一致 · 客户端需刷新订阅';
        $('preset-count').textContent = `${Object.values(collect().presets).filter(Boolean).length} / 40`;
        $('save').disabled = busy || !savedRevision || !dirty();
    }
    function edited() {
        editNumber++; updateState();
        $('preview-label').textContent = '表单已修改，预览需重新生成';
    }
    function addZone(zone = {suffix:'', nameservers:[]}) {
        const div = element('div', null, {class:'zone'});
        const suffix = element('label', '域名后缀');
        const suffixInput = element('input', null, {'data-suffix':'', placeholder:'corp.example', maxlength:'253'});
        suffixInput.value = zone.suffix; suffix.append(suffixInput);
        const dns = element('label', 'DNS 地址（逗号分隔）');
        const dnsInput = element('input', null, {'data-dns':'', placeholder:'192.0.2.53 或 system'});
        dnsInput.value = zone.nameservers.join(', '); dns.append(dnsInput);
        const remove = element('button', '移除区域', {type:'button'});
        remove.addEventListener('click', () => { div.remove(); edited(); });
        div.append(suffix, dns, remove); $('zones').append(div);
    }
    function fill(settings) {
        $('mode').value = settings.mode; $('direct').value = settings.direct_domains.join('\n');
        $('proxy').value = settings.proxy_domains.join('\n'); $('cgnat').checked = settings.bypass_cgnat;
        document.querySelectorAll('[data-preset]').forEach(n => { n.checked = Boolean(settings.presets[n.dataset.preset]); });
        $('zones').replaceChildren(); settings.intranet.forEach(addZone);
    }
    function showPlan(plan, name) {
        $('preview-label').textContent = name;
        $('rule-count').textContent = plan.sections.reduce((n, s) => n + s.rules.length, 0) + ' 条规则';
        $('rule-preview').textContent = plan.sections.map(s => '# ' + s.comment + '\n' + s.rules.join('\n')).join('\n\n');
        const labels = {LOCAL_OVERRIDE:'本地保护优先', INTRANET_OVERRIDE:'内网规则优先', DIRECT_OVERRIDE:'始终直连规则优先'};
        $('warnings').textContent = plan.warnings.map(w => `${labels[w.code] || w.code}：${w.count} 项覆盖`).join('；');
    }
    async function reload() {
        if (savedRevision && dirty() && !confirm('放弃未保存草稿，重新载入已保存版本？')) return;
        const current = editNumber;
        const superseded = () => {
            if (current === editNumber) return false;
            notice('载入期间表单已修改，已保留当前草稿。若要放弃草稿，请再次重新载入。');
            return true;
        };
        const value = await json('/api/routing/mihomo/snapshot');
        if (superseded()) return;
        const plan = await json('/api/routing/mihomo/preview');
        if (superseded()) return;
        if (!sameSavedRevision(value.revision, plan)) throw new Error('已保存设置与预览的版本不一致或无法确认，未载入新版本。已保留当前表单和预览；请重新载入或刷新页面后重试。');
        // Commit the read only after both requests succeed without newer form input.
        savedRevision = value.revision; fill(value.settings); savedForm = fingerprint(collect()); editNumber++;
        showPlan(plan, '已保存规则预览');
        updateState(); notice('已读取保存版本。编辑表单不会立即改变订阅。');
        return true;
    }
    // Invalidate local continuations, not the already-authorized server operation.
    function hideIssued() { issuedNumber++; issued = null; $('issued-urls').value = ''; $('issued').hidden = true; $('download').disabled = true; }
    function validIssued(value) {
        if (!Number.isSafeInteger(value?.id) || value.id <= 0 || !value.paths || typeof value.paths !== 'object') return false;
        const paths=Object.entries(value.paths);
        return paths.length > 0 && paths.every(([format,path]) => Object.hasOwn(formatLabels,format) &&
            typeof path === 'string' && /^\/sub\/[A-Za-z0-9_-]+\/(?:mihomo\.yaml|raw|sing-box\.json)$/.test(path) && path.endsWith('/'+format));
    }
    function showIssued(value) {
        issued = value; $('issued-urls').value = Object.values(value.paths).map(p => location.origin + p).join('\n');
        $('issued').hidden = false; $('download').disabled = downloading || !value.paths['mihomo.yaml'];
    }
    const selectedNodes = () => [...document.querySelectorAll('[data-node]:checked')]
        .filter(node => !node.disabled).map(node => Number(node.dataset.node));
    const selectedFormats = () => [...document.querySelectorAll('input[name="format"]:checked')].map(input => input.value);
    function compatibleFormats(ids) {
        return Object.keys(formatLabels).filter(format => ids.every(id => formatEligibility.get(id)?.includes(format)));
    }
    function updateGrantState() {
        const ids = selectedNodes(), formats = selectedFormats(), compatible = compatibleFormats(ids);
        const conflicts = formats.filter(format => !compatible.includes(format));
        const restricted = ids.filter(id => conflicts.some(format => !formatEligibility.get(id)?.includes(format)));
        $('delivery-format-note').textContent = restricted.length ? restricted.map(id => {
            const available = (formatEligibility.get(id) || []).map(format => formatLabels[format]).filter(Boolean).join('、');
            return (nodeLabels.get(id) || '节点 #'+id) + '可用格式：' + (available || '无');
        }).join('。') : '';
        $('select-compatible-formats').hidden = !conflicts.length || !compatible.length;
        $('create-grant').disabled = busy || initialAuthExpired || Boolean(uncertain) ||
            !validNodeRevision(nodeRevision) || conflicts.length > 0;
        $('grant-uncertain').hidden = !uncertain;
        $('retry-after-review').hidden = uncertain !== 'reviewed';
        const reviewed = uncertain === 'reviewed';
        $('retry-after-review').textContent = rotationId ? '已核对，允许再次更换' : '已核对，允许重新提交';
        for (const button of document.querySelectorAll('[data-rotate]')) {
            button.disabled = busy || Boolean(uncertain) || button.dataset.blocked === 'true';
        }
        if (rotationId) {
            $('grant-uncertain-note').textContent = '订阅 #' + rotationId + ' 更换结果未确认，旧地址可能已失效。' +
                (reviewed ? '记录无法找回新地址。若需重新签发，请确认后再次更换。' : '请先核对订阅记录。');
            return;
        }
        $('grant-uncertain-note').textContent = uncertain === 'reviewed' ?
            '已读取列表。已有记录可用原地址，遗失时可更换。确认没有新记录后再提交。' :
            '创建结果未确认。请先核对订阅记录。';
    }
    function invalidateNodes() {
        nodeReadNumber++; nodeRevision = '';
        formatEligibility.clear();
        nodeLabels.clear();
        document.querySelectorAll('[data-node]').forEach(input => { input.checked = false; input.disabled = true; });
        updateGrantState();
    }
    async function refreshNodes() {
        // A numeric ID is not an instance identity. Never carry selections across a read.
        invalidateNodes(); const number = nodeReadNumber;
        notice('正在刷新节点，旧选择已清除。');
        const [response, warnings] = await Promise.all([request('/api/inbounds'), json('/api/subscription/mihomo-warnings')]);
        const revision = response.headers.get('X-VUI-Node-Revision');
        if (!validNodeRevision(revision)) throw new Error('节点版本读取失败。' + nodeRefreshGuidance);
        const nodes = response.value;
        if (!Array.isArray(nodes) || !Array.isArray(warnings)) throw new Error('节点列表读取失败。' + nodeRefreshGuidance);
        if (number !== nodeReadNumber) return false;
        const invalid = new Set(warnings.map(w => w.inbound_id));
        const highlighted = handoff && validNodeRevision(handoff.revision);
        const eligibility = new Map();
        const labels = nodes.map(node => {
            const input = element('input', null, {type:'checkbox', 'data-node':String(node.id)});
            const formats = Array.isArray(node.subscription_formats) ? node.subscription_formats : [];
            eligibility.set(node.id, formats);
            input.disabled = node.enable !== true || invalid.has(node.id) || !formats.length;
            if (highlighted && !input.disabled && node.id === handoff.id && node.mutation_revision === handoff.revision) {
                input.checked = true;
            }
            const label = element('label', null, {class:'check'});
            label.append(input, document.createTextNode(`${node.remark || '节点 ' + node.id} · ${node.core}/${node.protocol}` + (input.disabled ? '（未验证或已禁用）' : '')));
            if (!input.disabled && !formats.includes('sing-box.json')) {
                const availableFormats = [];
                if (formats.includes('mihomo.yaml')) availableFormats.push('Mihomo YAML');
                if (formats.includes('raw')) availableFormats.push('Base64');
                if (availableFormats.length) label.append(element('small', '（' + availableFormats.join(' / ') + '）'));
            }
            return label;
        });
        // Commit labels and revision only after this node body and warnings succeed.
        $('nodes').replaceChildren(...labels);
        if (!nodes.length) $('nodes').textContent = '暂无节点，请先到节点管理创建。';
        handoff = null;
        formatEligibility = eligibility;
        nodeLabels = new Map(nodes.map(node => [node.id,node.remark]));
        nodeRevision = revision; updateGrantState(); return true;
    }
    async function refreshNodesAndGrants() {
        if (!await refreshNodes()) return;
        const number = nodeReadNumber;
        await refreshGrants();
        if (number === nodeReadNumber) notice('节点和订阅已刷新，请重新选择节点。');
    }
    async function refreshGrants() {
        const values = await json('/api/subscriptions');
        if (!Array.isArray(values)) throw new Error('订阅列表读取失败。');
        $('grants').replaceChildren();
        values.forEach(value => {
            const row = element('tr', null); const name = element('td', value.label);
            name.append(element('small', value.server));
            const identityInvalid = ['node_identity_missing', 'node_identity_changed'].includes(value.invalidation_reason);
            const reasons = {node_identity_missing:'旧授权缺少节点身份，请重新选择节点并创建订阅',
                node_identity_changed:'节点已删除、重建或身份异常，请重新创建订阅',
                nodes_unavailable:'原节点已停用，恢复后可用', credentials_changed:'密码变更后失效'};
            const status = identityInvalid ? reasons[value.invalidation_reason] : value.revoked ? '已撤销' : value.expired ? '已过期'
                : value.invalidated ? (Object.hasOwn(reasons, value.invalidation_reason) ? reasons[value.invalidation_reason] : '授权失效，请重新创建订阅') : '有效';
            const actions = element('td', null);
            const rotate = element('button', '更换地址 #' + value.id + '（旧地址失效）', {type:'button', 'data-rotate':String(value.id)});
            rotate.disabled = identityInvalid || value.invalidation_reason === 'nodes_unavailable';
            if (identityInvalid) rotate.title = '轮换不能恢复旧节点授权，请重新选择节点并创建订阅';
            rotate.dataset.blocked = String(rotate.disabled);
            rotate.disabled = busy || Boolean(uncertain) || rotate.disabled;
            rotate.addEventListener('click', () => operation(async () => {
                if (uncertain || initialAuthExpired) return;
                if (!confirm('轮换后旧地址失效，需更新客户端。继续？')) return;
                const days = Number($('days').value); if (!Number.isInteger(days) || days < 1 || days > 3650) throw new Error('有效天数须为 1–3650');
                hideIssued(); const number = issuedNumber;
                let result;
                try {
                    result = await json(`/api/subscriptions/${value.id}/rotate`, {method:'POST', body:JSON.stringify({expires_days:days})});
                    if (!validIssued(result)) throw new Error('更换响应未确认');
                } catch (error) {
                    if (markUncertain(error, number, value.id)) return;
                    throw error;
                }
                await deliver(result, number, true);
            }));
            const revoke = element('button', '撤销订阅', {type:'button', 'data-revoke':String(value.id)}); revoke.disabled = value.revoked;
            revoke.addEventListener('click', () => operation(async () => {
                if (!confirm('撤销该订阅？客户端将不能继续拉取配置。')) return;
                await json(`/api/subscriptions/${value.id}`, {method:'DELETE'});
                if (issued?.id === value.id) hideIssued(); await refreshGrants(); notice('订阅已撤销。');
            }));
            actions.append(rotate, revoke);
            row.append(name, element('td', `${value.inbound_ids.length} 节点 / ${value.formats.join(', ')}`), element('td', status),
                element('td', new Date(value.expires_at * 1000).toLocaleString()), actions);
            $('grants').append(row);
        });
        if (!values.length) { const row = element('tr', null); row.append(element('td', '尚未创建订阅', {colspan:'5'})); $('grants').append(row); }
    }
    function markUncertain(error, number, id = null) {
        if (initialAuthExpired || number !== issuedNumber ||
            (error.status && error.status < 500 && error.status !== 408)) return false;
        rotationId = id;
        uncertain = 'unconfirmed';
        notice(id ? '更换结果未确认，请核对订阅记录。' : '创建结果未确认，请核对订阅记录。', true);
        updateGrantState();
        $('grant-uncertain-note').focus?.();
        return true;
    }
    async function deliver(result, number, rotated) {
        if (number === issuedNumber) {
            showIssued(result);
            $('issued-title').focus?.();
        }
        try { await refreshGrants(); }
        catch (error) {
            if (!initialAuthExpired) notice(number === issuedNumber ?
                (rotated ? '已轮换，旧地址失效，列表读取失败。' : '订阅已创建，列表读取失败。') + '请保存地址后刷新列表。' :
                '订阅列表读取失败。', true);
            return;
        }
        if (number === issuedNumber) notice(rotated ? '已轮换，旧地址失效。新地址仅本次显示。' : '订阅已创建。导入客户端后刷新。');
    }
    async function operation(fn) {
        if (busy) return; busy = true;
        const controls = new Map();
        document.querySelectorAll('button').forEach(button => {
            if (button.closest?.('.vui-shell') || ['forget','copy','download'].some(id => button === $(id))) return;
            controls.set(button, button.disabled);
            button.disabled = true;
        });
        try { await fn(); }
        catch (error) { notice(error.status === 409 ? '保存版本冲突或配置尚未就绪：' + error.message : error.message, true); }
        finally {
            busy = false;
            controls.forEach((disabled, button) => { button.disabled = disabled; });
            if (savedRevision) updateState();
            updateGrantState();
            $('download').disabled = downloading || !issued?.paths['mihomo.yaml'];
        }
    }
    $('routing-form').addEventListener('submit', event => event.preventDefault());
    $('routing-form').addEventListener('input', edited);
    $('routing-form').addEventListener('change', edited);
    $('add-zone').addEventListener('click', () => { addZone(); edited(); });
    $('reload').addEventListener('click', () => operation(reload));
    $('preview').addEventListener('click', () => operation(async () => {
        const number = editNumber;
        const plan = await json('/api/routing/mihomo/preview', {method:'POST', body:JSON.stringify(collect())});
        if (number === editNumber) { showPlan(plan, '草稿预览 · 尚未保存'); notice('仅预览，没有修改订阅。'); }
    }));
    $('save').addEventListener('click', () => operation(async () => {
        const number = editNumber;
        const response = await request('/api/routing/mihomo', {method:'PUT', headers:{'If-Match':'"' + savedRevision + '"'}, body:JSON.stringify(collect())});
        const settings = response.value; savedRevision = response.headers.get('ETag').replaceAll('"', '');
        if (number === editNumber) { fill(settings); savedForm = fingerprint(collect()); }
        else { savedForm = fingerprint(settings); } // Preserve edits made while the save was in flight.
        const plan = await json('/api/routing/mihomo/preview');
        if (!sameSavedRevision(savedRevision, plan)) {
            if (number === editNumber) $('preview-label').textContent = '设置已保存 · 预览未更新，请重新载入';
            throw new Error('设置已保存，但预览版本已变化或无法确认。未显示该预览，当前表单已保留；请重新载入或刷新页面后核对。');
        }
        if (number === editNumber) showPlan(plan, '已保存规则预览');
        notice('设置已保存。请在客户端刷新原订阅地址；无需重新创建令牌。');
    }));
    $('refresh-grants').addEventListener('click', () => operation(refreshNodesAndGrants));
    $('grant-form').addEventListener('change', updateGrantState);
    $('select-compatible-formats').addEventListener('click', () => {
        const compatible = compatibleFormats(selectedNodes()), selected = selectedFormats();
        const retain = selected.filter(format => compatible.includes(format));
        for (const input of document.querySelectorAll('input[name="format"]')) {
            input.checked = (retain.length ? retain : compatible.slice(0,1)).includes(input.value);
        }
        updateGrantState();
    });
    $('review-uncertain').addEventListener('click', () => operation(async () => {
        await refreshGrants();
        uncertain = 'reviewed';
        $('subscription-records').focus?.();
    }));
    $('retry-after-review').addEventListener('click', () => {
        if (busy || uncertain !== 'reviewed') return;
        const id = rotationId;
        uncertain = ''; rotationId = null;
        updateGrantState();
        notice(id ? '如需新地址，请再次点击对应记录的更换按钮。' : '请确认后再创建。');
        const target = id && [...document.querySelectorAll('[data-rotate]')].find(n => n.dataset.rotate === String(id));
        (target || $('create-grant')).focus?.();
    });
    $('grant-form').addEventListener('submit', event => {
        event.preventDefault();
        if (uncertain || initialAuthExpired) return;
        operation(async () => {
            if (!validNodeRevision(nodeRevision)) throw new Error('节点版本尚未就绪。' + nodeRefreshGuidance);
            const ids = selectedNodes(), formats = selectedFormats();
            if (!ids.length || !formats.length) throw new Error('请选择至少一个已验证节点和输出格式');
            const compatible = compatibleFormats(ids);
            if (formats.some(format => !compatible.includes(format))) throw new Error('所选节点有不支持的格式。请调整选项后再创建。');
            hideIssued();
            const number = issuedNumber;
            let result;
            try {
                result = await json('/api/subscriptions', {method:'POST', body:JSON.stringify({label:$('label').value.trim(),
                    server:$('server').value.trim(), inbound_ids:ids, formats, expires_days:Number($('days').value),
                    expected_node_revision:nodeRevision})});
                if (!validIssued(result)) throw new Error('创建响应未确认');
            } catch (error) {
                if (error.status === 409 && error.message === nodeSelectionConflict) {
                    invalidateNodes();
                    throw new Error('节点列表已变化。' + nodeRefreshGuidance);
                }
                if (markUncertain(error, number)) return;
                throw error;
            }
            await deliver(result, number, false);
        });
    });
    $('forget').addEventListener('click', () => { hideIssued(); updateGrantState(); $('subscription-records').focus?.(); });
    $('copy').addEventListener('click', async () => {
        if (!issued) return;
        const number = issuedNumber;
        try { await navigator.clipboard.writeText($('issued-urls').value); if (number === issuedNumber) notice('地址已复制。'); }
        catch { if (number === issuedNumber) { $('issued-urls').focus(); $('issued-urls').select(); notice('无法自动复制，请复制已选中的地址。'); } }
    });
    $('download').addEventListener('click', async () => {
        if (downloading || !issued?.paths['mihomo.yaml']) return;
        const number = issuedNumber;
        downloading = true; $('download').disabled = true;
        try {
            const {value:blob} = await request(issued.paths['mihomo.yaml'], {},
                response => number === issuedNumber ? response.blob() : null);
            if (number !== issuedNumber) return;
            const objectUrl = URL.createObjectURL(blob);
            const a = element('a', null, {href:objectUrl, download:'vui-mihomo.yaml'}); document.body.append(a); a.click(); a.remove();
            setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
        } catch (error) {
            if (number === issuedNumber) notice(error.message, true);
        } finally {
            downloading = false;
            $('download').disabled = !issued?.paths['mihomo.yaml'];
        }
    });
    globalThis.VUI_NAV?.guard(() => !writing);
    addEventListener('beforeunload', event => { if (!initialAuthExpired && savedRevision && dirty()) { event.preventDefault(); event.returnValue = ''; } });
    addEventListener('pagehide', () => { hideIssued(); invalidateNodes(); });
    addEventListener('pageshow', event => { if (event.persisted) location.reload(); });
    function initialize() {
        if (initialized || initialAuthExpired || busy) return;
        return operation(async () => {
            notice('正在初次载入已保存的设置…');
            try {
                await json('/api/auth/me'); catalog = await json('/api/routing/mihomo/catalog');
                $('presets').replaceChildren();
                catalog.categories.forEach(category => {
                    const group = element('fieldset', null); group.append(element('legend', category.name_zh));
                    catalog.presets.filter(p => p.category === category.id).forEach(preset => {
                        const label = element('label', null, {class:'check'}); label.append(element('input', null, {type:'checkbox', 'data-preset':preset.id}), document.createTextNode(preset.name_zh)); group.append(label);
                    }); $('presets').append(group);
                });
                if (!await reload()) { $('initial-retry').hidden = false; return; }
                initialized = true; $('initial-retry').hidden = true;
                $('workspace').hidden = false;
            } catch (error) {
                if (error.status === 401) expireSession();
                $('initial-retry').hidden = initialAuthExpired;
                throw error;
            }
            await refreshNodesAndGrants();
        });
    }
    $('initial-retry').addEventListener('click', initialize);
    initialize();
})();
