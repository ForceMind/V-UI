"""Synthetic ASGI/SQLite maintenance boundary tests; no browser or real core."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, call, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.models import database
from app.middleware.auth import cookie_name
from app.services import auth_service, maintenance_auth as maintenance
import main

ORIGIN = 'https://panel.example.test'
BROWSER = {'Origin': ORIGIN, 'X-VUI-Request': '1'}


class MaintenanceAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='vui-maintenance-')
        self.addCleanup(self.temp.cleanup)
        engine = create_engine('sqlite:///' + str(Path(self.temp.name) / 'test.db'),
                               connect_args={'check_same_thread': False, 'timeout': 20})
        self.addCleanup(engine.dispose)
        self.addCleanup(patch.stopall)
        patch.multiple(database, engine=engine,
                       SessionLocal=sessionmaker(bind=engine, autoflush=False)).start()
        patch.dict(os.environ, {'VUI_PUBLIC_ORIGIN': ORIGIN}).start()
        database.Base.metadata.create_all(engine)
        patch.object(main.core_manager, 'inbound_routing_status', return_value={}).start()
        patch.object(main.core_manager, 'validate_inbound_change', return_value=None).start()
        patch('app.api.inbounds.apply_checked', return_value={'applied': True, 'running': False}).start()
        with database.SessionLocal() as db:
            # Existing synthetic account, never the provisioning/install path.
            db.add(database.User(username='tester', password_hash=auth_service.DUMMY_HASH, is_active=True))
            db.commit()
            self.owner = db.query(database.User).one().id
            self.admin_token = auth_service.secrets.token_urlsafe(32)
            db.add(auth_service.AdminSession(token_hash=auth_service.digest(self.admin_token),
                user_id=self.owner, credential_stamp=auth_service.digest(auth_service.DUMMY_HASH),
                created_at=int(time.time()), expires_at=int(time.time()) + 3600))
            db.commit()
        self.client = TestClient(main.app, base_url=ORIGIN, client=('127.0.0.1', 55001))
        self.addCleanup(self.client.close)
        self.client.cookies.set(cookie_name(), self.admin_token)

    def issue(self, scopes=None, seconds=1800):
        return maintenance.create_grant(self.owner, scopes or ['diagnose'], seconds)

    def bearer(self, scopes=None, seconds=1800):
        record, grant = self.issue(scopes, seconds)
        exchanged = self.client.post('/api/maintenance/exchange', json={'grant': grant},
                                     headers={'X-VUI-Request': '1'})
        self.assertEqual(exchanged.status_code, 200, exchanged.text)
        return record, {'Authorization': 'Bearer ' + exchanged.json()['token'], 'X-VUI-Request': '1'}

    def test_core_version_diagnostics_do_not_grant_component_selection_access(self):
        from app.services.core_manager import CoreManager
        _, headers = self.bearer(['diagnose'])
        remote = TestClient(main.app, base_url=ORIGIN)
        self.addCleanup(remote.close)
        with patch('app.api.proxy.get_core_manager', return_value=CoreManager()):
            response = remote.get('/api/proxy/capabilities', headers=headers)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(set(response.json()['cores']), {'sing-box', 'xray'})
            for private in ('artifact_id', 'binary_sha256', 'payload_manifest_sha256',
                            'fallback', 'selection_revision', 'builder_source'):
                self.assertNotIn(private, response.text)
            self.assertEqual(remote.get('/api/maintenance/core-selection', headers=headers).status_code, 403)
            self.assertEqual(remote.get('/api/proxy/capabilities').status_code, 401)

    def test_active_long_grant_survives_history_and_remains_revocable(self):
        record, bearer = self.bearer(seconds=maintenance.MAX_SECONDS)
        with database.SessionLocal() as db:
            now = int(time.time())
            for n in range(200):
                db.add(maintenance.MaintenanceGrant(owner_id=self.owner,
                    token_hash=maintenance.digest(str(n)), credential_stamp=maintenance.digest(auth_service.DUMMY_HASH),
                    scopes_json='["diagnose"]', created_at=now-600,
                    expires_at=now+3600 if n % 2 else now-1, revoked=bool(n % 2)))
            db.commit()
        rows = self.client.get('/api/maintenance/grants').json()
        self.assertEqual(len(rows), 200)
        self.assertEqual(rows[0]['id'], record['id'])
        self.assertEqual(rows[0]['link_state'], 'reusable')
        self.assertTrue(rows[0]['has_session'])
        self.assertEqual({r['link_state'] for r in rows[1:]}, {'revoked', 'expired'})
        self.assertEqual(self.client.delete('/api/maintenance/grants/'+str(record['id']), headers=BROWSER).status_code, 200)
        self.assertIsNone(maintenance.authenticate(bearer['Authorization'].split()[1]))

    def test_listing_distinguishes_link_from_session_after_password_change(self):
        once, _ = self.bearer()
        core, _ = self.issue(['diagnose', 'core_read'], maintenance.MAX_SECONDS)
        rows = {r['id']:r for r in maintenance.list_grants(self.owner)}
        self.assertEqual(rows[once['id']]['link_state'], 'consumed')
        self.assertTrue(rows[once['id']]['has_session'])
        self.assertEqual(rows[core['id']]['link_state'], 'single_use')
        self.assertFalse(rows[core['id']]['has_session'])
        with database.SessionLocal() as db:
            db.get(database.User, self.owner).password_hash = auth_service.DUMMY_HASH + 'changed'
            db.commit()
        for row in maintenance.list_grants(self.owner):
            self.assertEqual(row['link_state'], 'credentials_changed')
            self.assertFalse(row['has_session'])
            self.assertNotIn('token_hash', row)

    def test_admin_creation_one_time_link_and_hash_only_storage(self):
        response = self.client.post('/api/maintenance/grants', json={}, headers=BROWSER)
        self.assertEqual(response.status_code, 201, response.text)
        data = response.json()
        token = data['link'].split('#grant=')[1]
        self.assertTrue(data['link'].startswith(ORIGIN + '/maintenance#grant='))
        self.assertNotIn('?', data['link'])
        self.assertEqual(data['expires_at'] - data['created_at'], 1800)
        with database.SessionLocal() as db:
            grant = db.get(maintenance.MaintenanceGrant, data['id'])
            self.assertEqual(grant.token_hash, maintenance.digest(token))
            self.assertNotIn(token, json.dumps(grant.__dict__, default=str))
        listed = self.client.get('/api/maintenance/grants')
        self.assertNotIn(token, listed.text)
        self.assertNotIn('link', listed.json()[0])
        exchanged = self.client.post('/api/maintenance/exchange', json={'grant': token}, headers=BROWSER)
        self.assertEqual(exchanged.status_code, 200)
        self.assertNotIn('set-cookie', exchanged.headers)
        session = exchanged.json()['token']
        with database.SessionLocal() as db:
            row = db.query(maintenance.MaintenanceSession).one()
            self.assertEqual(row.token_hash, maintenance.digest(session))
            self.assertNotIn(session, json.dumps(row.__dict__, default=str))
        replay = self.client.post('/api/maintenance/exchange', json={'grant': token}, headers=BROWSER)
        self.assertEqual(replay.status_code, 401)
        self.assertNotIn(token, replay.text)
        self.assertIn('no-store', replay.headers['cache-control'])

    def test_180_day_link_reopens_in_new_client_until_original_deadline(self):
        start = int(time.time())
        duration = 180 * 24 * 60 * 60
        with patch.object(maintenance, 'time') as clock:
            clock.time.return_value = start
            response = self.client.post('/api/maintenance/grants', json={'expires_seconds': duration}, headers=BROWSER)
            self.assertEqual(response.status_code, 201, response.text)
            record = response.json()
            deadline = start + duration
            self.assertEqual(record['expires_at'], deadline)
            payload = {'grant': record['link'].split('#grant=')[1]}

            first_client = TestClient(main.app, base_url=ORIGIN)
            self.addCleanup(first_client.close)
            first = first_client.post('/api/maintenance/exchange', json=payload, headers=BROWSER)
            self.assertEqual(first.status_code, 200, first.text)
            first_client.close()

            clock.time.return_value = deadline - 1
            second_client = TestClient(main.app, base_url=ORIGIN)
            self.addCleanup(second_client.close)
            second = second_client.post('/api/maintenance/exchange', json=payload, headers=BROWSER)
            self.assertEqual(second.status_code, 200, second.text)
            self.assertNotEqual(first.json()['token'], second.json()['token'])
            headers = []
            for result in (first, second):
                self.assertNotIn('set-cookie', result.headers)
                self.assertEqual(result.json()['expires_at'], deadline)
                self.assertEqual(result.json()['scopes'], ['diagnose'])
                bearer = {**BROWSER, 'Authorization': 'Bearer ' + result.json()['token']}
                headers.append(bearer)
                session = second_client.get('/api/maintenance/session', headers=bearer)
                self.assertEqual(session.status_code, 200)
                self.assertEqual(session.json()['expires_at'], deadline)
                self.assertEqual(second_client.post('/api/maintenance/grants', headers=bearer, json={}).status_code, 403)

            with database.SessionLocal() as db:
                grant = db.get(maintenance.MaintenanceGrant, record['id'])
                self.assertEqual(grant.redeemed_at, start)
                self.assertEqual(grant.token_hash, maintenance.digest(payload['grant']))
                self.assertEqual(
                    {row.token_hash for row in db.query(maintenance.MaintenanceSession).filter_by(grant_id=grant.id)},
                    {maintenance.digest(result.json()['token']) for result in (first, second)},
                )

            clock.time.return_value = deadline
            self.assertEqual(second_client.post('/api/maintenance/exchange', json=payload, headers=BROWSER).status_code, 401)
            for bearer in headers:
                self.assertEqual(second_client.get('/api/maintenance/session', headers=bearer).status_code, 401)

    def test_revoke_180_day_link_and_every_issued_session(self):
        record, grant = self.issue(seconds=maintenance.MAX_SECONDS)
        remote = TestClient(main.app, base_url=ORIGIN)
        self.addCleanup(remote.close)
        payload = {'grant': grant}
        sessions = []
        for _ in range(2):
            result = remote.post('/api/maintenance/exchange', json=payload, headers=BROWSER)
            self.assertEqual(result.status_code, 200, result.text)
            headers = {**BROWSER, 'Authorization': 'Bearer ' + result.json()['token']}
            sessions.append(headers)
            self.assertEqual(remote.get('/api/maintenance/session', headers=headers).status_code, 200)

        revoked = self.client.delete(f"/api/maintenance/grants/{record['id']}", headers=BROWSER)
        self.assertEqual(revoked.status_code, 200, revoked.text)
        self.assertTrue(revoked.json()['revoked'])
        self.assertEqual(remote.post('/api/maintenance/exchange', json=payload, headers=BROWSER).status_code, 401)
        for headers in sessions:
            self.assertEqual(remote.get('/api/maintenance/session', headers=headers).status_code, 401)
        with database.SessionLocal() as db:
            self.assertFalse(db.query(maintenance.MaintenanceSession).filter_by(grant_id=record['id']).count())

    def test_180_day_grant_with_core_scope_still_exchanges_once(self):
        _, grant = self.issue(['diagnose', 'core_read'], seconds=maintenance.MAX_SECONDS)
        maintenance.exchange(grant, 'core-grant-client')
        with self.assertRaises(HTTPException) as replay:
            maintenance.exchange(grant, 'core-grant-client')
        self.assertEqual(replay.exception.status_code, 401)

    def test_waiting_for_exchange_lock_cannot_extend_grant(self):
        record, grant = self.issue(seconds=maintenance.MAX_SECONDS)
        deadline = record['expires_at']
        with patch.object(maintenance, 'take_exchange_budget'), patch.object(maintenance, 'time') as clock:
            clock.time.return_value = deadline - 1

            def acquired_lock(_conn, _cursor, statement, *_args):
                if statement == 'BEGIN IMMEDIATE':
                    clock.time.return_value = deadline

            event.listen(database.engine, 'after_cursor_execute', acquired_lock)
            try:
                with self.assertRaises(HTTPException) as expired:
                    maintenance.exchange(grant, 'waiting-client')
                self.assertEqual(expired.exception.status_code, 401)
            finally:
                event.remove(database.engine, 'after_cursor_execute', acquired_lock)
        with database.SessionLocal() as db:
            self.assertIsNone(db.get(maintenance.MaintenanceGrant, record['id']).redeemed_at)
            self.assertFalse(db.query(maintenance.MaintenanceSession).count())

    def test_api_rejects_over_max_and_noninteger_lifetimes(self):
        for seconds in (15552001, 59, True, '15552000', 15552000.0):
            with self.subTest(seconds=seconds):
                response = self.client.post('/api/maintenance/grants', json={'expires_seconds': seconds}, headers=BROWSER)
                self.assertEqual(response.status_code, 422)

    def test_new_max_does_not_extend_old_grants(self):
        start = int(time.time())
        with patch.object(maintenance.time, 'time', return_value=start):
            record, token = self.issue(seconds=60)
        with patch.object(maintenance.time, 'time', return_value=start + 60):
            self.issue(seconds=maintenance.MAX_SECONDS)
            with self.assertRaises(HTTPException):maintenance.exchange(token, 'old-short-grant')
        with database.SessionLocal() as db:
            self.assertEqual(db.get(maintenance.MaintenanceGrant, record['id']).expires_at, start + 60)

    def test_atomic_exchange_across_sessions(self):
        _, token = self.issue()
        def attempt(_):
            try:
                return maintenance.exchange(token, 'test-client')['token']
            except HTTPException as exc:
                return exc.status_code
        with ThreadPoolExecutor(max_workers=6) as pool:
            values = list(pool.map(attempt, range(6)))
        self.assertEqual(sum(type(value) is str for value in values), 1)
        self.assertEqual(values.count(401), 5)

    def test_revoke_expiry_password_reset_and_disabled_admin(self):
        for change in ['revoke', 'expiry', 'password', 'disabled']:
            with self.subTest(change=change):
                record, headers = self.bearer(seconds=maintenance.MAX_SECONDS)
                self.assertEqual(self.client.get('/api/maintenance/session', headers=headers).status_code, 200)
                if change == 'revoke':
                    maintenance.revoke_grant(self.owner, record['id'])
                else:
                    with database.SessionLocal() as db:
                        if change == 'expiry':
                            db.get(maintenance.MaintenanceGrant, record['id']).expires_at = int(time.time()) - 1
                        elif change == 'password':
                            db.get(database.User, self.owner).password_hash = auth_service.DUMMY_HASH + '-changed'
                        else:
                            db.get(database.User, self.owner).is_active = False
                        db.commit()
                self.assertEqual(self.client.get('/api/maintenance/session', headers=headers).status_code, 401)
                with database.SessionLocal() as db:
                    db.get(database.User, self.owner).password_hash = auth_service.DUMMY_HASH
                    db.get(database.User, self.owner).is_active = True
                    db.commit()

    def test_grant_bounds_persistent_exchange_limit_and_safe_audit(self):
        for seconds in [0, 59, maintenance.MAX_SECONDS + 1, True, '15552000', 15552000.0]:
            with self.assertRaises(HTTPException):
                self.issue(seconds=seconds)
        record, token = self.issue(seconds=7200)
        self.assertEqual(record['expires_at'] - record['created_at'], 7200)
        for _ in range(12):
            with self.assertRaises(HTTPException) as invalid:
                maintenance.exchange('invalid', 'dedicated-client')
            self.assertEqual(invalid.exception.status_code, 401)
        with self.assertRaises(HTTPException) as limited:
            maintenance.exchange(token, 'dedicated-client')
        self.assertEqual(limited.exception.status_code, 429)
        with database.SessionLocal() as db:
            self.assertGreater(db.query(maintenance.MaintenanceBucket).count(), 0)
        maintenance.audit(record['id'], '/attacker/path?token=' + token, 403, token)
        rows = maintenance.audit_rows()
        self.assertEqual(rows[0]['operation'], 'denied')
        self.assertIsNone(rows[0]['task_id'])
        self.assertNotIn(token, json.dumps(rows))
        for invalid_id in (token, 'vui_ms_' + 'A' * 43, '../backup', {'not':'a task'}):
            maintenance.audit(record['id'], 'GET /api/maintenance/tasks', 200, invalid_id)
            self.assertIsNone(maintenance.audit_rows()[0]['task_id'])

    def test_default_deny_precise_methods_and_no_admin_cookie_fallback(self):
        _, headers = self.bearer()
        for method, path, payload in [
                ('POST', '/api/inbounds', {'port': 1234, 'protocol': 'vless'}),
                ('GET', '/api/inbounds/1/editor', None),
                ('GET', '/api/subscription/raw', None),
                ('PUT', '/api/proxy/settings', {}),
                ('POST', '/api/maintenance/grants', {}),
                ('GET', '/api/maintenance/grants', None),
                ('DELETE', '/api/maintenance/grants/1', None),
                ('POST', '/api/auth/update', {}),
                ('GET', '/api/auth/me', None),
                ('GET', '/openapi.json', None),
                ('GET', '/api/files/list_files', None),
                ('POST', '/api/xray/inbounds', {}),
                ('GET', '/api/certificates/' + 'a' * 32 + '/fullchain.pem', None),
                ('GET', '/api/maintenance/session/extra', None),
                ('POST', '/api/maintenance/session', {})]:
            with self.subTest(method=method, path=path):
                result = self.client.request(method, path, json=payload, headers=headers)
                self.assertEqual(result.status_code, 403, result.text)
        self.assertEqual(self.client.get('/api/inbounds', headers=headers).status_code, 200)
        bad = {**headers, 'Authorization': 'Bearer invalid'}
        self.assertEqual(self.client.get('/api/inbounds', headers=bad).status_code, 401)

    def test_browser_origin_and_api_csrf_boundary_query_and_body_limits(self):
        _, headers = self.bearer()
        for changed in [{**headers, 'Origin': 'https://evil.example'},
                        {k: v for k, v in headers.items() if k != 'X-VUI-Request'}]:
            self.assertEqual(self.client.get('/api/maintenance/session', headers=changed).status_code, 403)
        self.assertEqual(self.client.get('/api/maintenance/session', headers={**headers, 'Origin': ORIGIN}).status_code, 200)
        self.assertEqual(self.client.post('/api/maintenance/grants', json={}, headers={'X-VUI-Request': '1'}).status_code, 403)
        self.assertEqual(self.client.get('/api/maintenance/session?token=fake', headers=headers).status_code, 422)
        self.assertEqual(self.client.request('GET', '/api/maintenance/session', content=b'x', headers=headers).status_code, 413)
        duplicate = self.client.post('/api/maintenance/tasks', content=b'{"action":"status","action":"stop"}',
            headers={**headers, 'Content-Type': 'application/json'})
        self.assertEqual(duplicate.status_code, 422)
        oversized = self.client.post('/api/maintenance/tasks', content=b' ' * 65537,
            headers={**headers, 'Content-Type': 'application/json'})
        self.assertEqual(oversized.status_code, 413)

    def test_nodes_payload_requires_relay_certificate_scopes_and_revision(self):
        _, headers = self.bearer(['nodes'])
        for payload in [{'routing_mode': 'direct'}, {'settings': {}}, {'stream_settings': {}},
                        {'profile': {'key_path': '/private/key'}}, {'certificate_id': 'a' * 32}]:
            result = self.client.put('/api/inbounds/1', json={**payload, 'expected_instance_revision': 'a' * 64}, headers=headers)
            self.assertEqual(result.status_code, 403, result.text)
        self.assertEqual(self.client.put('/api/inbounds/1', json={'enable': False}, headers=headers).status_code, 428)
        self.assertEqual(self.client.delete('/api/inbounds/1', headers=headers).status_code, 403)
        _, share = self.bearer(['share'])
        self.assertEqual(self.client.post('/api/subscriptions', json={}, headers=share).status_code, 428)
        self.assertEqual(self.client.delete('/api/subscriptions/1', headers=share).status_code, 403)
        _, destructive = self.bearer(['destructive'])
        self.assertEqual(self.client.post('/api/inbounds', json={}, headers=destructive).status_code, 403)
        self.assertEqual(self.client.post('/api/inbounds/1/delete', json={}, headers=destructive).status_code, 428)

    def test_local_password_delivery_requires_both_share_and_relay(self):
        from app.api import proxy_exports
        from app.services.local_connection import LocalConnection
        with patch.object(proxy_exports, 'get_local_exporter') as factory:
            factory.return_value.connection.return_value=LocalConnection(7891,'test-user','fake-long-private-password','a'*64)
            for scopes,expected in [(['diagnose'],403),(['relay'],403),(['share'],403),(['relay','share'],200)]:
                _,headers=self.bearer(scopes)
                response=self.client.post('/api/proxy/local-connection',json={'base_revision':'a'*64},headers=headers)
                self.assertEqual(response.status_code,expected,response.text)
                if expected==403:self.assertNotIn('fake-long-private-password',response.text)
            self.assertEqual(factory.return_value.connection.call_count,1)

    def test_task_actions_are_separate_scopes_and_payload_is_fixed(self):
        from app.services import maintenance_tasks
        with patch.object(maintenance_tasks, 'submit_task', return_value={'id': 'mt_fake', 'state': 'queued'}) as submit:
            for scopes, action, expected in [(['diagnose'], 'status', 202), (['diagnose'], 'restart', 403),
                    (['operate'], 'restart', 202), (['operate'], 'upgrade', 403),
                    (['upgrade'], 'upgrade', 202), (['upgrade'], 'restart', 403),
                    (['destructive'], 'upgrade', 403)]:
                _, headers = self.bearer(scopes)
                self.assertEqual(self.client.post('/api/maintenance/tasks', json={'action': action}, headers=headers).status_code, expected)
            _, headers = self.bearer(['operate', 'upgrade'])
            for payload in [{'action': 'shell'}, {'action': 'upgrade', 'url': 'https://evil'},
                            {'action': 'restart', 'unit': 'ssh'}, {'action': 'backup', 'path': '/'}]:
                before = submit.call_count
                self.assertEqual(self.client.post('/api/maintenance/tasks', json=payload, headers=headers).status_code, 422)
                self.assertEqual(submit.call_count, before)

    def test_catalog_routes_match_actual_registered_methods(self):
        paths = main.app.openapi()['paths']
        for entry in maintenance.CAPABILITIES:
            self.assertIn(entry['path'], paths)
            self.assertIn(entry['method'].lower(), paths[entry['path']])
        _, headers = self.bearer(['nodes'])
        catalog = self.client.get('/api/maintenance/catalog', headers=headers).json()['operations']
        self.assertTrue(any(item['path'].endswith('/editor') for item in catalog))
        self.assertTrue(any(item['path'] == '/api/maintenance/session' for item in catalog))
        self.assertFalse(any(item['scope'] == 'destructive' for item in catalog))
        _, headers = self.bearer(['certificates', 'nodes'])
        old_bind = self.client.post('/api/certificates/' + 'a' * 32 + '/bind-inbound', json={'inbound_id': 1}, headers=headers)
        self.assertEqual(old_bind.status_code, 403)
        result = self.client.post('/api/certificates', json={'accept_terms': True}, headers=headers)
        self.assertEqual(result.status_code, 409)

    def test_real_node_crud_and_explicit_share_reuse_existing_handlers(self):
        record, headers = self.bearer(['diagnose', 'nodes', 'share', 'relay'])
        created = self.client.post('/api/inbounds', json={'core': 'sing-box', 'protocol': 'shadowsocks',
            'port': 24001, 'remark': 'synthetic node'}, headers=headers)
        self.assertEqual(created.status_code, 200, created.text)
        node = created.json()['inbound']
        self.assertNotIn('password', node)
        editor = self.client.get('/api/inbounds/' + str(node['id']) + '/editor', headers=headers)
        self.assertEqual(editor.status_code, 200, editor.text)
        revision = editor.json()['mutation_revision']
        edited = self.client.put('/api/inbounds/' + str(node['id']), json={
            'remark': 'edited through maintenance', 'routing_mode': 'direct',
            'expected_instance_revision': revision}, headers=headers)
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertEqual(edited.json()['inbound']['routing_mode'], 'direct')
        exported = self.client.get('/api/subscription/link/' + str(node['id']) + '?host=node.example.test', headers=headers)
        self.assertEqual(exported.status_code, 200, exported.text)
        self.assertTrue(exported.text.startswith('ss://'))
        # The middleware cannot weaken the existing instance check.
        conflict = self.client.put('/api/inbounds/' + str(node['id']), json={
            'remark': 'must not save', 'expected_instance_revision': '0' * 64}, headers=headers)
        self.assertEqual(conflict.status_code, 409)
        with database.SessionLocal() as db:
            self.assertEqual(db.get(database.Inbound, node['id']).remark, 'edited through maintenance')
        maintenance.revoke_grant(self.owner, record['id'])
        self.assertEqual(self.client.get('/api/subscription/link/' + str(node['id']), headers=headers).status_code, 401)

    def test_relay_reuses_exact_if_match_before_store_mutation(self):
        _, headers = self.bearer(['diagnose', 'relay'])
        store = Mock()
        store.read_snapshot.return_value = {'revision': 'a' * 64, 'settings': {}}
        store.save_draft.return_value = {'revision': 'b' * 64, 'settings': {}}
        payload = {'local_proxy_enabled': False, 'relay_enabled': False,
                   'selected_upstream_id': None, 'local_port': 1080, 'local_username': ''}
        with patch('app.api.proxy.get_store', return_value=store):
            read = self.client.get('/api/proxy/settings', headers=headers)
            self.assertEqual(read.status_code, 200)
            self.assertEqual(read.headers['etag'], '"' + 'a' * 64 + '"')
            missing = self.client.put('/api/proxy/settings', json=payload, headers=headers)
            self.assertEqual(missing.status_code, 428)
            store.save_draft.assert_not_called()
            written = self.client.put('/api/proxy/settings', json=payload,
                headers={**headers, 'If-Match': read.headers['etag']})
            self.assertEqual(written.status_code, 200, written.text)
            self.assertEqual(store.save_draft.call_args.args[1], 'a' * 64)
            self.assertEqual(written.headers['etag'], '"' + 'b' * 64 + '"')

    def test_restore_is_destructive_fixed_backup_id_only(self):
        from app.services import maintenance_tasks
        with patch.object(maintenance_tasks, 'submit_task', return_value={'id': 'a' * 32, 'state': 'queued'}) as submit:
            _, operate = self.bearer(['operate', 'upgrade'])
            self.assertEqual(self.client.post('/api/maintenance/tasks', json={'action': 'restore',
                'backup_id': 'b' * 32}, headers=operate).status_code, 403)
            _, destructive = self.bearer(['destructive'])
            good = self.client.post('/api/maintenance/tasks', json={'action': 'restore',
                'backup_id': 'b' * 32}, headers=destructive)
            self.assertEqual(good.status_code, 202, good.text)
            submit.assert_called_once_with('restore', backup_id='b' * 32)
            for payload in [{'action': 'restore'}, {'action': 'restore', 'backup_id': '../private'},
                    {'action': 'restore', 'backup_id': 'b' * 32, 'path': '/tmp/x.zip'},
                    {'action': 'restore', 'backup_id': 'b' * 32, 'sha256': '0' * 64},
                    {'action': 'backup', 'backup_id': 'b' * 32}]:
                before = submit.call_count
                self.assertEqual(self.client.post('/api/maintenance/tasks', json=payload,
                    headers=destructive if payload['action'] == 'restore' else operate).status_code, 422)
                self.assertEqual(submit.call_count, before)
            records = maintenance.audit_rows()
            self.assertTrue(any(row['task_id'] == 'a' * 32 for row in records))

    def test_audit_retention_is_bounded_and_schema_is_metadata_only(self):
        now = int(time.time())
        with database.SessionLocal() as db:
            db.add_all([maintenance.MaintenanceAudit(operation='denied', status=403,
                created_at=now, grant_id=None) for _ in range(2005)])
            db.commit()
        maintenance.audit(None, 'denied', 403)
        with database.SessionLocal() as db:
            self.assertEqual(db.query(maintenance.MaintenanceAudit).count(), 2000)
        self.assertEqual(set(maintenance.audit_rows()[0]),
            {'id', 'grant_id', 'operation', 'created_at', 'status', 'task_id'})

    def test_implicit_certificate_unbind_checked_inside_guarded_node_transaction(self):
        _, headers = self.bearer(['nodes'])
        created = self.client.post('/api/inbounds', json={'core': 'sing-box',
            'protocol': 'shadowsocks', 'port': 24002}, headers=headers)
        self.assertEqual(created.status_code, 200, created.text)
        node = created.json()['inbound']
        manager = Mock()
        manager.binding.return_value = 'a' * 32
        with patch('app.certificates.manager.get_manager', return_value=manager):
            result = self.client.put('/api/inbounds/' + str(node['id']), json={
                'profile': {'security': 'none'}, 'expected_instance_revision': node['mutation_revision']}, headers=headers)
        self.assertEqual(result.status_code, 403, result.text)
        manager.unbind.assert_not_called()
        with database.SessionLocal() as db:
            self.assertEqual(db.get(database.Inbound, node['id']).stream_settings, {})

    def test_manual_tls_remote_editor_preserves_server_material_without_exposing_paths(self):
        for core, transport in [('sing-box', 'direct'), ('xray', 'raw')]:
            with self.subTest(core=core):
                manager = Mock(); manager.binding.return_value = None
                with patch('app.certificates.manager.get_manager', return_value=manager):
                    created = self.client.post('/api/inbounds', headers=BROWSER, json={
                        'core': core, 'protocol': 'vless', 'port': 24013 if core == 'xray' else 24012,
                        'profile': {'security': 'tls', 'transport': transport, 'server_name': 'old.example.test',
                            'certificate_path': '/private/fake/cert.pem', 'key_path': '/private/fake/key.pem'}})
                    self.assertEqual(created.status_code, 200, created.text)
                    identity = created.json()['inbound']['id']
                    _, headers = self.bearer(['nodes'])
                    editor = self.client.get(f'/api/inbounds/{identity}/editor', headers=headers)
                    self.assertEqual(editor.status_code, 200, editor.text)
                    value = editor.json(); profile = value['profile']
                    self.assertNotIn('certificate_path', profile); self.assertNotIn('key_path', profile)
                    profile['server_name'] = 'new.example.test'
                    edited = self.client.put(f'/api/inbounds/{identity}', headers=headers, json={
                        'profile': profile, 'expected_instance_revision': value['mutation_revision']})
                    self.assertEqual(edited.status_code, 200, edited.text)
                    self.assertNotIn('/private/', edited.text)
                    with database.SessionLocal() as db:
                        row = db.get(database.Inbound, identity)
                        stream = row.stream_settings
                        tls = stream['tlsSettings'] if core == 'xray' else stream['tls']
                        cert = tls['certificates'][0] if core == 'xray' else tls
                        self.assertEqual(cert['certificateFile' if core == 'xray' else 'certificate_path'], '/private/fake/cert.pem')
                        self.assertEqual(cert['keyFile' if core == 'xray' else 'key_path'], '/private/fake/key.pem')
                        self.assertEqual(tls['serverName' if core == 'xray' else 'server_name'], 'new.example.test')

    def test_core_selection_requires_new_explicit_scope(self):
        legacy = ['diagnose','nodes','share','relay','certificates','operate','upgrade','destructive']
        remote = TestClient(main.app, base_url=ORIGIN, client=('127.0.0.1',55002))
        self.addCleanup(remote.close)
        with patch('app.services.maintenance_tasks.core_selection_status', return_value={'outcome':'bundle_default'}) as read:
            for scopes in (['diagnose'], ['upgrade','destructive'], legacy):
                _, headers = self.bearer(scopes)
                self.assertEqual(remote.get('/api/maintenance/core-selection',headers=headers).status_code,403)
            read.assert_not_called()
            record, headers = self.bearer(['core_read'])
            response = remote.get('/api/maintenance/core-selection',headers=headers)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json(),{'outcome':'bundle_default'})
            self.assertEqual(remote.get('/api/maintenance/tasks',headers=headers).status_code,403)
            before = read.call_count
            self.assertEqual(remote.get('/api/maintenance/core-selection?source=untrusted',headers=headers).status_code,422)
            with patch('app.services.maintenance_tasks.revoke_core_binding',return_value={'revoked':True}):
                maintenance.revoke_grant(self.owner,record['id'])
            self.assertEqual(remote.get('/api/maintenance/core-selection',headers=headers).status_code,401)
            self.assertEqual(read.call_count,before)

    def test_core_selection_admin_and_expiry_keep_fixed_failure_boundary(self):
        with patch('app.services.maintenance_tasks.core_selection_status', side_effect=RuntimeError('/private/token/path')):
            response=self.client.get('/api/maintenance/core-selection')
            self.assertEqual(response.status_code,503)
            self.assertNotIn('/private',response.text)
        record,headers=self.bearer(['core_read'])
        with database.SessionLocal() as db:
            db.get(maintenance.MaintenanceGrant,record['id']).expires_at=int(time.time())-1
            db.commit()
        remote=TestClient(main.app,base_url=ORIGIN,client=('127.0.0.1',55003));self.addCleanup(remote.close)
        with patch('app.services.maintenance_tasks.core_selection_status') as read:
            self.assertEqual(remote.get('/api/maintenance/core-selection',headers=headers).status_code,401)
            read.assert_not_called()

    def test_all_nine_scopes_require_an_explicit_new_grant_payload(self):
        response=self.client.post('/api/maintenance/grants',json={'scopes':sorted(maintenance.SCOPES)},headers=BROWSER)
        self.assertEqual(response.status_code,201,response.text)
        self.assertIn('core_read',response.json()['scopes'])
        _,headers=self.bearer(['core_read'])
        remote=TestClient(main.app,base_url=ORIGIN);self.addCleanup(remote.close)
        catalog=remote.get('/api/maintenance/catalog',headers=headers).json()['operations']
        self.assertIn('/api/maintenance/core-selection',{row['path'] for row in catalog})
        self.assertNotIn('/api/maintenance/tasks',{row['path'] for row in catalog})

    def test_core_hints_new_scope_closed_input_and_fixed_errors(self):
        from app.services.core_hints import CoreHintsUnavailable
        remote=TestClient(main.app,base_url=ORIGIN);self.addCleanup(remote.close)
        with patch('app.services.core_hints.discover',return_value={'core':'sing-box','qualification':'unverified','hints':[],'truncated':False}) as discover:
            _,legacy=self.bearer(['diagnose','upgrade','destructive'])
            self.assertEqual(remote.get('/api/maintenance/core-candidates/sing-box',headers=legacy).status_code,403)
            discover.assert_not_called()
            _,headers=self.bearer(['core_read'])
            response=remote.get('/api/maintenance/core-candidates/sing-box',headers=headers)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['qualification'],'unverified')
            discover.assert_called_once_with('sing-box')
            self.assertEqual(remote.get('/api/maintenance/core-candidates/unknown',headers=headers).status_code,403)
            self.assertEqual(remote.get('/api/maintenance/core-candidates/sing-box?source=untrusted',headers=headers).status_code,422)
            self.assertEqual(discover.call_count,1)
            discover.return_value = {'core':'xray','qualification':'unverified','hints':[],'truncated':False}
            xray = remote.get('/api/maintenance/core-candidates/xray',headers=headers)
            self.assertEqual(xray.status_code,200);self.assertEqual(xray.json()['core'],'xray')
            discover.assert_called_with('xray')
            discover.side_effect=CoreHintsUnavailable('BUSY')
            self.assertEqual(remote.get('/api/maintenance/core-candidates/xray',headers=headers).status_code,429)
            discover.side_effect=RuntimeError('/private/metadata/token')
            response=remote.get('/api/maintenance/core-candidates/xray',headers=headers)
            self.assertEqual(response.status_code,503);self.assertNotIn('/private',response.text)


    def test_root_core_authority_is_bound_to_original_grant_and_revoke_is_root_first(self):
        remote=TestClient(main.app,base_url=ORIGIN);self.addCleanup(remote.close)
        record,headers=self.bearer(['core_read'])
        root='vui_cg_'+'b'*32+'_'+'c'*43
        with database.SessionLocal() as db:original_digest=db.get(maintenance.MaintenanceGrant,record['id']).token_hash
        with patch('app.services.maintenance_tasks.core_authority_status',return_value={'scopes':['core_operate'],'expires_at':record['expires_at'],'revoked':False}) as status:
            self.assertEqual(remote.get('/api/maintenance/core-authority',headers=headers).status_code,403)
            status.assert_not_called()
            response=remote.get('/api/maintenance/core-authority',headers={**headers,'X-VUI-Core-Authorization':root})
            self.assertEqual(response.status_code,200,response.text)
            status.assert_called_once_with(root,{'main_id':record['id'],'main_digest':original_digest})
            self.assertNotIn(root,response.text)
        with patch('app.services.maintenance_tasks.revoke_core_binding',side_effect=RuntimeError('fixed failure')):
            with self.assertRaises(HTTPException) as error:maintenance.revoke_grant(self.owner,record['id'])
            self.assertEqual(error.exception.status_code,503)
        with database.SessionLocal() as db:self.assertFalse(db.get(maintenance.MaintenanceGrant,record['id']).revoked)
        with patch('app.services.maintenance_tasks.revoke_core_binding',return_value={'revoked':True}) as revoke:
            maintenance.revoke_grant(self.owner,record['id'])
            revoke.assert_called_once_with(record['id'],original_digest)
        self.assertEqual(remote.get('/api/maintenance/core-authority',headers={**headers,'X-VUI-Core-Authorization':root}).status_code,401)


    def test_core_revoke_rechecks_original_binding_after_root_ack_without_holding_db_write_lock(self):
        record,_=self.issue(['core_read'])
        def changed(main_id,main_digest):
            with database.SessionLocal() as db:
                db.get(maintenance.MaintenanceGrant,main_id).token_hash='b'*64
                db.commit()
            return {'revoked':True}
        with patch('app.services.maintenance_tasks.revoke_core_binding',side_effect=changed):
            with self.assertRaises(HTTPException) as error:maintenance.revoke_grant(self.owner,record['id'])
            self.assertEqual(error.exception.status_code,409)
        with database.SessionLocal() as db:self.assertFalse(db.get(maintenance.MaintenanceGrant,record['id']).revoked)

    def test_core_task_read_and_observe_require_explicit_normal_core_scope(self):
        remote=TestClient(main.app,base_url=ORIGIN);self.addCleanup(remote.close)
        row={'id':'a'*32,'action':'observe','state':'queued','phase':'queued','created_at':1,'updated_at':1}
        _,old=self.bearer(['diagnose','operate','upgrade','destructive'])
        _,headers=self.bearer(['core_read'])
        with patch('app.services.maintenance_tasks.core_observe',return_value=row) as observe,\
             patch('app.services.maintenance_tasks.core_list',return_value=[]) as listing,\
             patch('app.services.maintenance_tasks.core_get',return_value=row) as get:
            for path in ('/api/maintenance/core-tasks','/api/maintenance/core-tasks/'+'a'*32):
                self.assertEqual(remote.get(path,headers=old).status_code,403)
                self.assertEqual(remote.get(path,headers=headers).status_code,200)
            self.assertEqual(remote.post('/api/maintenance/core-observations',json={},headers={**old,'Origin':ORIGIN}).status_code,403)
            self.assertEqual(remote.post('/api/maintenance/core-observations',json={},headers={**headers,'Origin':ORIGIN}).status_code,202)
            observe.assert_called_once_with();listing.assert_called_once_with();get.assert_called_once_with('a'*32)
            self.assertEqual(remote.post('/api/maintenance/core-observations',json={'source':'private'},headers={**headers,'Origin':ORIGIN}).status_code,422)
            self.assertEqual(remote.get('/api/maintenance/core-tasks?path=private',headers=headers).status_code,422)
            self.assertEqual(remote.post('/api/maintenance/core-observations',json={},headers=headers).status_code,403)

    def test_core_submit_requires_independent_key_origin_nonce_and_original_binding(self):
        remote=TestClient(main.app,base_url=ORIGIN);self.addCleanup(remote.close)
        record,normal=self.bearer(['core_read'])
        root='vui_cg_'+'b'*32+'_'+'c'*43
        headers={**normal,'Origin':ORIGIN,'Idempotency-Key':'d'*32,'X-VUI-Core-Authorization':root}
        body={'action':'update','parameters':{'core':'sing-box','release_id':123,'selection_revision':None}}
        row={'id':'a'*32,'action':'update','state':'queued','phase':'queued','created_at':1,'updated_at':1}
        with database.SessionLocal() as db:digest=db.get(maintenance.MaintenanceGrant,record['id']).token_hash
        with patch('app.services.maintenance_tasks.core_submit',return_value=row) as submit:
            for key in ('Origin','Idempotency-Key','X-VUI-Core-Authorization'):
                missing={name:value for name,value in headers.items() if name!=key}
                self.assertIn(remote.post('/api/maintenance/core-tasks',json=body,headers=missing).status_code,(403,422))
            self.assertEqual(self.client.post('/api/maintenance/core-tasks',json=body,headers=BROWSER).status_code,403)
            submit.assert_not_called()
            response=remote.post('/api/maintenance/core-tasks',json=body,headers=headers)
            self.assertEqual(response.status_code,202,response.text)
            submit.assert_called_once_with(root,{'main_id':record['id'],'main_digest':digest},'d'*32,'update',body['parameters'])
            self.assertNotIn(root,response.text)
            recovery={'recovery_kind':'backup','pending_transaction':'e'*32,'pending_sequence':1,'selection_revision':'f'*64}
            response=remote.post('/api/maintenance/core-tasks',json={'action':'recover','parameters':recovery},headers=headers)
            self.assertEqual(response.status_code,202,response.text)
            submit.assert_called_with(root,{'main_id':record['id'],'main_digest':digest},'d'*32,'recover',recovery)

    def test_core_task_payload_rejects_foreign_material_duplicate_json_and_wrong_types(self):
        remote=TestClient(main.app,base_url=ORIGIN);self.addCleanup(remote.close)
        _,normal=self.bearer(['core_read'])
        headers={**normal,'Origin':ORIGIN,'Idempotency-Key':'d'*32,'X-VUI-Core-Authorization':'vui_cg_'+'b'*32+'_'+'c'*43}
        base={'core':'xray','release_id':123,'selection_revision':None}
        rows=[{'action':'update','parameters':{**base,'path':'/private'}},
              {'action':'update','parameters':{**base,'release_id':True}},
              {'action':'backup','parameters':{'selection_revision':None}},
              {'action':'restore','parameters':{'selection_revision':'a'*64,'backup_task_id':'ordinary.zip'}},
              {'action':'recover','parameters':{'recovery_kind':'switch','pending_transaction':'b'*32,'pending_sequence':True,'selection_revision':None}}]
        with patch('app.services.maintenance_tasks.core_submit') as submit:
            for body in rows:
                self.assertEqual(remote.post('/api/maintenance/core-tasks',json=body,headers=headers).status_code,422)
            duplicate='{"action":"update","action":"backup","parameters":{"selection_revision":null}}'
            self.assertEqual(remote.post('/api/maintenance/core-tasks',content=duplicate,headers={**headers,'Content-Type':'application/json'}).status_code,422)
            self.assertEqual(remote.post('/api/maintenance/core-tasks?source=private',json={'action':'update','parameters':base},headers=headers).status_code,422)
            submit.assert_not_called()

    def test_service_diagnostics_only_visible_to_diagnose(self):
        remote = TestClient(main.app, base_url=ORIGIN)
        self.addCleanup(remote.close)
        path = '/api/maintenance/tasks'
        row = {'id': 'b' * 32, 'action': 'status', 'state': 'succeeded',
               'result': {'services': {}, 'diagnostics': {'public': 'unverified'}}}
        _, diagnostic = self.bearer(['diagnose'])
        _, operator = self.bearer(['operate'])
        with patch('app.services.maintenance_tasks.get_task', return_value=row), \
             patch('app.services.maintenance_tasks.list_tasks', return_value=[row]):
            for headers, visible in [(operator, False), (diagnostic, True)]:
                single = remote.get(path + '/' + row['id'], headers=headers)
                self.assertEqual(single.status_code, 200)
                self.assertEqual(remote.get(path, headers=headers).json(), [single.json()])
                self.assertEqual('diagnostics' in single.json()['result'], visible)
            self.assertEqual(remote.post(path, headers=operator, json={'action': 'status'}).status_code, 403)

    def test_original_task_lookup_requires_current_permission_and_keeps_namespace(self):
        remote = TestClient(main.app, base_url=ORIGIN)
        self.addCleanup(remote.close)
        task_id = 'a' * 32
        ordinary_path = '/api/maintenance/tasks/' + task_id
        core_path = '/api/maintenance/core-tasks/' + task_id
        ordinary = {'id': task_id, 'action': 'upgrade', 'state': 'failed', 'error': 'MAINTENANCE_INTERRUPTED'}
        core = {'id': task_id, 'action': 'recover', 'state': 'succeeded', 'phase': 'finished',
                'created_at': 1, 'updated_at': 2, 'result': {'outcome': 'restored_previous'}}
        _, diagnostic = self.bearer(['diagnose'])
        record, core_reader = self.bearer(['core_read'])
        with patch('app.services.maintenance_tasks.get_task', return_value=ordinary) as read_task, \
             patch('app.services.maintenance_tasks.core_get', return_value=core) as read_core, \
             patch('app.services.maintenance_tasks.submit_task') as submit, \
             patch('app.services.maintenance_tasks.core_submit') as submit_core, \
             patch('app.services.maintenance_tasks.revoke_core_binding', return_value={'revoked': True}):
            response = remote.get(ordinary_path, headers=diagnostic)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), ordinary)
            self.assertIn('no-store', response.headers['Cache-Control'])
            self.assertEqual(remote.get(core_path, headers=diagnostic).status_code, 403)
            self.assertEqual(remote.get(ordinary_path, headers=core_reader).status_code, 403)
            response = remote.get(core_path, headers=core_reader)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), core)
            self.assertIn('no-store', response.headers['Cache-Control'])

            maintenance.revoke_grant(self.owner, record['id'])
            self.assertEqual(remote.get(core_path, headers=core_reader).status_code, 401)
            _, new_reader = self.bearer(['core_read'])
            response = remote.get(core_path, headers=new_reader)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), core)
            read_task.assert_called_once_with(task_id)
            self.assertEqual(read_core.call_args_list, [call(task_id), call(task_id)])
            submit.assert_not_called()
            submit_core.assert_not_called()

    def test_core_request_lookup_is_authenticated_read_and_never_submits(self):
        remote=TestClient(main.app,base_url=ORIGIN);self.addCleanup(remote.close)
        record,headers=self.bearer(['core_read'])
        root='vui_cg_'+'b'*32+'_'+'c'*43
        with database.SessionLocal() as db:digest=db.get(maintenance.MaintenanceGrant,record['id']).token_hash
        with patch('app.services.maintenance_tasks.core_lookup',return_value={'not_found':True}) as lookup,\
             patch('app.services.maintenance_tasks.core_submit') as submit:
            path='/api/maintenance/core-requests/'+'d'*32
            self.assertEqual(remote.get(path,headers=headers).status_code,403)
            response=remote.get(path,headers={**headers,'X-VUI-Core-Authorization':root})
            self.assertEqual(response.status_code,200,response.text)
            lookup.assert_called_once_with(root,{'main_id':record['id'],'main_digest':digest},'d'*32)
            submit.assert_not_called()
