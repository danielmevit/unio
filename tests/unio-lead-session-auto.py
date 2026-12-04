#!/usr/bin/env python3
# Unio — Copyright (C) 2026 damt.xyz and contributors
# SPDX-License-Identifier: Apache-2.0; see LICENSE and NOTICE.
"""Automatic lead-effort controller suite: fake daemon proxy, zero providers.

Every check drives the production ``unio lead-session auto`` branch of
tools/lead-session.py end to end through its real CLI ``main()`` against an
executable fake ``codex app-server proxy`` (the PROVEN shared-daemon control
transport: RFC 6455 websocket upgrade over stdio, one JSON-RPC message per
TEXT frame) and a deterministic local attempt-ledger fixture (two worker
tasks, the validated 0.5.34 layout: coord/retries/<task>/state.json plus the
immutable per-attempt receipts under coord/results/<worker>/<task>.attempts/).

Proven here: LOW at the acknowledged quiet wait boundary; the exact-attempt
wake for XHIGH before substantive work; obsolete completions ignored; manual
override; interrupted Unknown; failed setter (unavailable + uncertain); STOP
hold and explicit resume; same-thread history; correct request-mode display;
and no extra calls (dedup + bounded steady-state RPCs).

Nothing here starts or stops any real daemon, sends a model turn, touches the
owner's real Codex thread or flips any feature flag: the fake proxy is this
test's own child and dies with the connector's own proxy kill. No Codex
binary, account or model call is ever touched. The rollout/model text is
never read: worker evidence is only exact attempt ids and receipts.
"""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[1]


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, SOURCE / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cli = _load('lead_session', 'tools/lead-session.py')
ml = cli.ml
pe = cli.pe
lp = cli.lp
at = cli.at
au = cli.au

REFUSALS = (cli.Refusal, ml.Refusal, pe.Refusal, lp.Refusal, at.Refusal)
MODEL = 'gpt-5.4-codex'
THREAD = 'fake-shared-thread-1'
OTHER = 'fake-shared-thread-2'

A1 = 'a1' * 16
A2 = 'a2' * 16
B1 = 'b1' * 16
G1 = 'c1' * 16
GHOST1 = 'ef' * 16
GHOST2 = 'f0' * 16

FORBIDDEN_METHODS = ('thread/resume', 'thread/start', 'thread/fork',
                     'turn/start', 'turn/steer', 'turn/interrupt',
                     'turn/settings/update',
                     'experimentalFeature/enablement/set')

FAKE_PROXY_TEMPLATE = '''#!/usr/bin/env python3
"""Generated fake `codex app-server proxy` for offline auto tests."""
import base64
import hashlib
import json
import os
import select
import sys
import time
from pathlib import Path

LOG_PATH = Path(__LOG__)
BEHAVIOR_PATH = Path(__BEHAVIOR__)
STATE_PATH = Path(__STATE__)
WS_GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
LOADED_DEFAULT = __LOADED__
MODEL = __MODEL__
CWD_DEFAULT = __CWD__
IDLE_DEADLINE = 120.0


def log(event, **facts):
    rec = {'event': event, 'pid': os.getpid()}
    rec.update(facts)
    line = (json.dumps(rec) + chr(10)).encode()
    fd = os.open(LOG_PATH, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, 'ab') as stream:
        stream.write(line)
        stream.flush()


def behavior():
    if BEHAVIOR_PATH.exists():
        try:
            doc = json.loads(BEHAVIOR_PATH.read_text())
        except ValueError:
            doc = {}
        if isinstance(doc, dict):
            return doc
    return {}


def loaded_ids():
    loaded = behavior().get('loaded')
    return LOADED_DEFAULT if loaded is None else loaded


def load_state():
    if STATE_PATH.exists():
        try:
            doc = json.loads(STATE_PATH.read_text())
            return doc if isinstance(doc, dict) else {}
        except ValueError:
            return {}
    return {}


def save_state(doc):
    tmp = STATE_PATH.with_name(STATE_PATH.name + '.tmp')
    tmp.write_text(json.dumps(doc))
    os.replace(tmp, STATE_PATH)


INPUT_BUFFER = b''


def read_bytes(count, deadline):
    global INPUT_BUFFER
    while len(INPUT_BUFFER) < count:
        if time.monotonic() > deadline:
            sys.exit(3)
        ready, _, _ = select.select([sys.stdin.buffer], [], [], 0.2)
        if not ready:
            continue
        chunk = os.read(sys.stdin.buffer.fileno(), 65536)
        if not chunk:
            log('eof')
            sys.exit(0)
        INPUT_BUFFER += chunk
    out, INPUT_BUFFER = INPUT_BUFFER[:count], INPUT_BUFFER[count:]
    return out


def write(data):
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def frame(code, payload):
    header = bytearray([code])
    length = len(payload)
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header += length.to_bytes(2, 'big')
    else:
        header.append(127)
        header += length.to_bytes(8, 'big')
    write(bytes(header) + payload)


def read_frame(deadline):
    head = read_bytes(2, deadline)
    opcode = head[0] & 0x0f
    length = head[1] & 0x7f
    masked = bool(head[1] & 0x80)
    if length == 126:
        length = int.from_bytes(read_bytes(2, deadline), 'big')
    elif length == 127:
        length = int.from_bytes(read_bytes(8, deadline), 'big')
    mark = read_bytes(4, deadline) if masked else b''
    payload = read_bytes(length, deadline)
    if masked:
        payload = bytes(byte ^ mark[index % 4]
                        for index, byte in enumerate(payload))
    return opcode, payload


def reply(doc):
    frame(0x81, json.dumps(doc).encode())


def main():
    log('argv', argv=sys.argv)
    deadline = time.monotonic() + IDLE_DEADLINE
    head = b''
    while b'\\r\\n\\r\\n' not in head:
        if time.monotonic() > deadline:
            sys.exit(3)
        ready, _, _ = select.select([sys.stdin.buffer], [], [], 0.2)
        if not ready:
            continue
        chunk = os.read(sys.stdin.buffer.fileno(), 65536)
        if not chunk:
            log('eof')
            sys.exit(0)
        head += chunk
        if len(head) > 8192:
            sys.exit(4)
    key = None
    for line in head.split(b'\\r\\n')[1:]:
        name, _, value = line.partition(b':')
        if name.strip().lower() == b'sec-websocket-key':
            key = value.strip().decode('ascii', 'replace')
    if key is None:
        write(b'HTTP/1.1 400 Bad Request\\r\\n\\r\\n')
        sys.exit(5)
    accept = base64.b64encode(hashlib.sha1(
        (key + WS_GUID).encode('ascii')).digest()).decode('ascii')
    write(('HTTP/1.1 101 Switching Protocols\\r\\n'
           'Upgrade: websocket\\r\\nConnection: Upgrade\\r\\n'
           'Sec-WebSocket-Accept: ' + accept + '\\r\\n\\r\\n').encode())
    while True:
        opcode, payload = read_frame(deadline)
        if opcode == 0x8:
            frame(0x88, b'')
            sys.exit(0)
        if opcode == 0x9:
            frame(0x8A, payload)
            continue
        if opcode != 0x1:
            continue
        try:
            doc = json.loads(payload)
        except ValueError:
            continue
        if not isinstance(doc, dict):
            continue
        method = doc.get('method')
        params = doc.get('params')
        if not isinstance(params, dict):
            params = {}
        if 'id' not in doc:
            log('notification', method=method)
            continue
        log('rpc', method=method, params=params)
        request_id = doc.get('id')
        if method == 'initialize':
            reply({'id': request_id, 'result': {
                'codexHome': '/fake', 'platformFamily': 'unix',
                'platformOs': 'linux', 'userAgent': 'fake-app-server/0'}})
        elif method == 'thread/loaded/list':
            reply({'id': request_id, 'result': {
                'data': loaded_ids(), 'nextCursor': None}})
        elif method == 'model/list':
            models = behavior().get('models', {MODEL: ['low', 'xhigh']})
            data = [{'id': name, 'model': name,
                     'supportedReasoningEfforts': [
                         {'reasoningEffort': effort}
                         for effort in efforts]}
                    for name, efforts in models.items()]
            reply({'id': request_id, 'result': {'data': data,
                                                 'nextCursor': None}})
        elif method == 'thread/read':
            thread_id = params.get('threadId')
            state = load_state()
            if (globals().get('fixture_saw_turns')
                    and behavior().get('late_manual')):
                if not state.get('fixture_manual_recorded'):
                    state.setdefault('efforts', {})[thread_id] = 'high'
                    state['fixture_manual_recorded'] = True
                    save_state(state)
                    log('fixture_owner_effort', observed='high')
            effort = behavior().get('read_effort')
            if effort is None:
                effort = state.get('efforts', {}).get(thread_id, 'medium')
            read_id = behavior().get('read_foreign_id', thread_id)
            if (behavior().get('read_foreign_id_after_settings')
                    and thread_id in state.get('efforts', {})):
                read_id = __OTHER__
            read_cwd = behavior().get('read_cwd', CWD_DEFAULT)
            thread_doc = {
                'id': read_id,
                'status': {'type': behavior().get('read_status', 'idle')},
                'reasoningEffort': effort,
                'model': behavior().get('read_model', MODEL),
                'turns': []}
            if read_cwd is not None:
                thread_doc['cwd'] = read_cwd
            reply({'id': request_id, 'result': {'thread': thread_doc}})
        elif method == 'thread/turns/list':
            if behavior().get('late_manual'):
                globals()['fixture_saw_turns'] = True
            if behavior().get('turns_malformed'):
                reply({'id': request_id, 'result': {
                    'data': [{'id': 'x'}]}})
                continue
            if behavior().get('turns_with_items'):
                reply({'id': request_id, 'result': {'data': [{
                    'id': 't1', 'status': 'inProgress',
                    'items': [{'type': 'agent_message'}]}]}})
                continue
            turn = behavior().get('turn')
            data = [] if turn is None else [turn]
            reply({'id': request_id, 'result': {'data': data,
                                                 'nextCursor': None}})
        elif method == 'experimentalFeature/list':
            features = behavior().get('features', [{
                'name': 'step_model_switching', 'enabled': False,
                'stage': 'underDevelopment'}])
            reply({'id': request_id, 'result': {'data': features,
                                                 'nextCursor': None}})
        elif method == 'thread/settings/update':
            mode = behavior().get('settings', 'ok')
            if mode == 'silence':
                log('settings_silence')
                continue
            if mode == 'reject':
                reply({'id': request_id, 'error': {
                    'code': -32602,
                    'message': 'fake daemon rejects this effort'}})
                continue
            state = load_state()
            state.setdefault('efforts', {})[params.get('threadId')] = \\
                params.get('effort')
            save_state(state)
            reply({'id': request_id, 'result': {}})
        else:
            reply({'id': request_id, 'error': {
                'code': -32601, 'message': 'fake method unsupported'}})


main()
'''


# Transient read races while the observer atomically replaces its record
# (nlink drops to 0 on the old inode between open and fstat) are retried;
# genuine refusals are returned immediately.
TRANSIENT = ('unsafe state file', 'session state busy', 'state lock failed',
             'state read failed')


def _transient(message):
    return any(token in message for token in TRANSIENT)


def refuses(argv, tries=40):
    for attempt in range(tries):
        try:
            cli.main(argv)
        except REFUSALS as exc:
            message = str(exc)
            if attempt < tries - 1 and _transient(message):
                time.sleep(0.1)
                continue
            return message
    raise AssertionError('expected Refusal for %r' % (argv,))


def invoke(argv, tries=40):
    """Run one CLI command; return (payload, human text, exit code)."""
    for attempt in range(tries):
        buffer = io.StringIO()
        try:
            with contextlib.redirect_stdout(buffer):
                code = cli.main(argv)
        except REFUSALS as exc:
            if attempt < tries - 1 and _transient(str(exc)):
                time.sleep(0.1)
                continue
            raise
        text = buffer.getvalue()
        if '--json' in argv:
            start = text.index('{')
            return json.loads(text[start:]), text, code
        return None, text, code
    raise AssertionError('transient refusals persisted for %r' % (argv,))


def call(argv):
    payload, _, code = invoke(argv)
    assert code == 0, (argv, code, payload)
    return payload


def call_retry(argv, tries=40):
    """Admission can transiently refuse while the observer holds the lease
    during a mutating burst; retry those explicitly."""
    last = None
    for _ in range(tries):
        try:
            return call(argv)
        except AssertionError as exc:
            last = exc
            time.sleep(0.1)
    raise last


def wait_until(pred, timeout=25.0, step=0.05, what='condition'):
    """Bounded wait; tolerant of a pre-observer state file being absent.

    A reader whose record is not on disk yet (the observer has not saved
    its first state) raises TypeError/AttributeError/KeyError on the
    None document; that is a 'not yet' verdict, never a failure: the wait
    keeps polling until the same bounded timeout. This tolerance never
    relaxes an assertion of successful start or any post-wait check -
    a condition that never appears still times out.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            done = pred()
        except (TypeError, AttributeError, KeyError):
            done = False
        if done:
            return
        time.sleep(step)
    raise AssertionError('timed out waiting for ' + what)




def settled_efforts(ws, efforts):
    """The wire log is written when the fake receives the RPC; the durable
    record save follows a moment later, so waits must key on the record."""
    def check():
        if ws.efforts() != efforts:
            return False
        record = ws.attach_record()
        return record is not None and record['effort']['requested'] == \
            efforts[-1]
    return check

def assert_forbidden_absent(ws):
    names = [rec.get('method') for rec in ws.wire()
             if rec.get('event') == 'rpc']
    for method in FORBIDDEN_METHODS:
        assert method not in names, ('forbidden RPC seen: ' + method)


def assert_same_thread(ws):
    for rec in ws.wire():
        if rec.get('event') == 'rpc':
            thread_id = (rec.get('params') or {}).get('threadId')
            if thread_id is not None:
                assert thread_id == THREAD, ('foreign thread on the wire: '
                                             + str(rec))


WORKSPACES = []


class Workspace:
    counter = 0

    def __init__(self, base):
        Workspace.counter += 1
        WORKSPACES.append(self)
        self.root = Path(base) / ('lead-auto-' + str(Workspace.counter))
        self.root.mkdir(mode=0o700)
        coord = self.root / 'coord'
        coord.mkdir(mode=0o700)
        (coord / 'work-policy.json').write_text(json.dumps({
            'schema_version': 1, 'mode': 'yolo', 'tier': 'low',
            'lead_agent': 'codex', 'accounts': {'codex': 'codex-shared'},
        }) + '\n', encoding='utf-8')
        self.binary = self.root / 'fake-codex-proxy.py'
        self.log_path = self.root / 'fake-wire-log.jsonl'
        self.state_path = self.root / 'fake-state.json'
        self.behavior_path = self.root / 'fake-behavior.json'
        script = (FAKE_PROXY_TEMPLATE
                  .replace('__LOG__', json.dumps(str(self.log_path)))
                  .replace('__BEHAVIOR__', json.dumps(str(self.behavior_path)))
                  .replace('__STATE__', json.dumps(str(self.state_path)))
                  .replace('__LOADED__', json.dumps([THREAD, OTHER]))
                  .replace('__MODEL__', json.dumps(MODEL))
                  .replace('__CWD__', json.dumps(str(self.root)))
                  .replace('__OTHER__', json.dumps(OTHER)))
        self.binary.write_text(script, encoding='utf-8')
        os.chmod(self.binary, 0o700)
        self.behavior_path.write_text('{}', encoding='utf-8')

    # -- fixtures ----------------------------------------------------------

    def behavior_doc(self):
        try:
            doc = json.loads(self.behavior_path.read_text())
        except ValueError:
            doc = {}
        return doc if isinstance(doc, dict) else {}

    def behavior(self, doc):
        merged = self.behavior_doc()
        merged.update(doc)
        tmp = self.behavior_path.with_name(self.behavior_path.name + '.tmp')
        tmp.write_text(json.dumps(merged), encoding='utf-8')
        os.replace(tmp, self.behavior_path)

    def turn(self, thread_status, turn_id=None, turn_status='inProgress',
             duration_ms=None):
        doc = {'read_status': thread_status}
        if turn_id is None:
            doc['turn'] = None
        else:
            turn = {'id': turn_id, 'status': turn_status}
            if duration_ms is not None:
                turn['durationMs'] = duration_ms
            doc['turn'] = turn
        self.behavior(doc)

    def set_stop(self, active=True):
        stop_file = self.root / 'coord' / 'STOP'
        if active:
            stop_file.write_text('STOP\n')
        elif stop_file.exists():
            stop_file.unlink()

    def register_task(self, task, worker, attempt_id, pending=True,
                      failed=False):
        directory = self.root / 'coord' / 'retries' / task
        directory.mkdir(parents=True, exist_ok=True)
        state = {'schema_version': 1, 'task': task,
                 'latest': {worker: {'id': attempt_id, 'pending': pending,
                                     'failed': failed}}}
        state_path = directory / 'state.json'
        tmp = directory / 'state.json.tmp'
        tmp.write_text(json.dumps(state) + '\n', encoding='utf-8')
        os.chmod(tmp, 0o600)
        os.replace(tmp, state_path)

    def live_child(self):
        proc = subprocess.Popen(['sleep', '300'])
        with open('/proc/%d/stat' % proc.pid, 'rb') as stream:
            raw = stream.read(4096)
        rest = raw[raw.rfind(b')') + 2:].split()
        return proc, proc.pid, int(rest[19]), int(rest[3])

    def write_own(self, task, worker, pid, start, sid, bg=True,
                  boot_id=None, provider_pid=None, provider_sid=None,
                  provider_start=None):
        if boot_id is None:
            boot_id = au._current_boot()
        doc = {
            'schema_version': 1, 'boot_id': boot_id, 'worker': worker,
            'task': task, 'shell_pid': pid, 'shell_start': start,
            'shell_sid': sid, 'provider_pid': provider_pid,
            'provider_sid': provider_sid, 'provider_start': provider_start,
        }
        owners_dir = self.root / 'coord' / 'reports' / '.owners'
        owners_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(owners_dir, 0o700)
        worker_dir = owners_dir / worker
        worker_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(worker_dir, 0o700)
        scoped_path = worker_dir / (task + '.own')
        scoped_path.write_text(json.dumps(doc) + '\n', encoding='utf-8')
        os.chmod(scoped_path, 0o600)
        if bg:
            reports = self.root / 'coord' / 'reports'
            own_path = reports / (task + '.own')
            own_path.write_text(json.dumps(doc) + '\n', encoding='utf-8')
            os.chmod(own_path, 0o600)
            pid_path = reports / (task + '.pid')
            pid_path.write_text('%d\n' % pid, encoding='utf-8')
            os.chmod(pid_path, 0o600)

    def clear_own(self, task, worker):
        for path in (
            self.root / 'coord' / 'reports' / '.owners' / worker / (task + '.own'),
            self.root / 'coord' / 'reports' / (task + '.own'),
            self.root / 'coord' / 'reports' / (task + '.pid'),
        ):
            if path.exists() or path.is_symlink():
                path.unlink()

    def dead_identity(self):
        proc = subprocess.Popen(['true'])
        with open('/proc/%d/stat' % proc.pid, 'rb') as stream:
            raw = stream.read(4096)
        rest = raw[raw.rfind(b')') + 2:].split()
        pid, start, sid = proc.pid, int(rest[19]), int(rest[3])
        proc.wait(timeout=5)
        return pid, start, sid

    def inject_pending(self, effort):
        """Queue a stale pending choice in the attach record (the guarded
        record store is the production writer; a queued field is intent
        only and must never erase an outstanding latched wake)."""
        root = Path(self.root)
        with at._record_guard(root):
            fresh = at._load_record(root, THREAD)
            assert fresh is not None
            fresh['pending'] = {'effort': effort, 'reason': 'auto: quiet_wait',
                                'updated_at': fresh['effort'].get('updated_at')
                                or fresh['created_at']}
            at._save_record(root, fresh)

    def write_receipt(self, task, worker, attempt_id, state='succeeded',
                      exit_code=0):
        directory = (self.root / 'coord' / 'results' / worker
                     / (task + '.attempts'))
        directory.mkdir(parents=True, exist_ok=True)
        receipt_path = directory / (attempt_id + '.json')
        receipt_path.write_text(json.dumps({
            'schema_version': 1, 'worker': worker, 'task': task,
            'attempt_id': attempt_id, 'state': state,
            'exit_code': exit_code}) + '\n', encoding='utf-8')
        os.chmod(receipt_path, 0o600)

    # -- CLI helpers -------------------------------------------------------

    def attach_argv(self, *extra):
        return ['--project', str(self.root), 'attach', 'attach',
                '--thread-id', THREAD, '--codex-binary', str(self.binary),
                '--rpc-timeout', '3', '--json'] + list(extra)

    def attach(self, *extra):
        return invoke(self.attach_argv(*extra))

    def refuses_attach(self, *extra):
        return refuses(self.attach_argv(*extra))

    def auto_argv(self, control, *extra):
        return (['--project', str(self.root), 'auto', control]
                + list(extra))

    def auto_start(self, *extra):
        return invoke(self.auto_argv(
            'start', '--thread-id', THREAD, '--poll-interval', '0.1',
            '--quiet-polls', '2', '--dwell', '0', '--rpc-timeout', '3',
            '--json') + list(extra))

    def refuses_auto_start(self, *extra):
        return refuses(self.auto_argv(
            'start', '--thread-id', THREAD, '--codex-binary', str(self.binary),
            '--poll-interval', '0.1', '--quiet-polls', '2', '--dwell', '0',
            '--rpc-timeout', '3') + list(extra))

    def auto(self, control, *extra):
        return invoke(self.auto_argv(control, '--json') + list(extra))

    def auto_call(self, control, *extra):
        return call_retry(self.auto_argv(control, '--json') + list(extra))

    def refuses_auto(self, control, *extra):
        return refuses(self.auto_argv(control) + list(extra))

    # -- observation -------------------------------------------------------

    def wire(self, after=None):
        if not self.log_path.exists():
            return []
        records = [json.loads(line)
                   for line in self.log_path.read_text().splitlines()
                   if line.strip()]
        return records if after is None else records[after:]

    def settings_calls(self):
        return [rec for rec in self.wire()
                if rec.get('event') == 'rpc'
                and rec.get('method') == 'thread/settings/update']

    def efforts(self):
        return [rec['params']['effort'] for rec in self.settings_calls()]

    def _read_retry(self, fn):
        for attempt in range(40):
            try:
                return fn()
            except REFUSALS as exc:
                if attempt < 39 and _transient(str(exc)):
                    time.sleep(0.1)
                    continue
                raise

    def attach_record(self):
        def read():
            directory = self.root / 'coord' / 'lead-session-attach'
            for path in sorted(directory.glob('attach-*.json')):
                doc = json.loads(path.read_text())
                if doc.get('thread_id') == THREAD:
                    return doc
            return None
        return self._read_retry(read)

    def auto_record(self):
        return self._read_retry(
            lambda: au.load_auto_record(Path(self.root), THREAD))

    def aj(self):
        return self._read_retry(
            lambda: au.aj_entries(Path(self.root), THREAD))

    def journal_entries(self):
        def read():
            path = at._journal_path(Path(self.root), THREAD)
            if not path.exists():
                return []
            return [json.loads(line)
                    for line in path.read_text().splitlines()
                    if line.strip()]
        return self._read_retry(read)

    def stop_observer(self):
        payload, _, code = self.auto('stop')
        assert code == 0
        return payload

    def force_stop(self):
        try:
            record = self.auto_record()
        except Exception:
            record = None
        if record is not None and record.get('observer_pid'):
            pid = record['observer_pid']
            try:
                os.killpg(pid, 15)
            except OSError:
                pass
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                try:
                    os.kill(pid, 0)
                except OSError:
                    return
                time.sleep(0.05)
            try:
                os.killpg(pid, 9)
            except OSError:
                pass


# -- scenarios --------------------------------------------------------------

def start_controller(ws):
    payload, _, code = ws.attach()
    assert code == 0, (code, payload)
    payload, text, code = ws.auto_start()
    assert code == 0, (code, text)
    return payload


def scenario_start_guards(base):
    print('start guards: idle exact-session boundary, loaded thread, '
          'duplicate and identity binding', flush=True)
    ws = Workspace(base)
    ws.turn('active', turn_id='t9', turn_status='inProgress')
    msg = ws.refuses_attach()
    assert 'idle' in msg, msg
    ws.turn('idle')
    payload, _, code = ws.attach()
    assert code == 0
    ws.turn('active', turn_id='t9', turn_status='inProgress')
    msg = ws.refuses_auto_start()
    assert 'idle' in msg, msg
    print('  ok    auto start refuses during a running turn (idle boundary '
          'only; no turn is touched)', flush=True)

    ws2 = Workspace(base)
    ws2.behavior({'loaded': [OTHER]})
    msg = ws2.refuses_auto_start()
    assert 'not loaded' in msg, msg
    print('  ok    auto start refuses a thread that is not loaded in the '
          'daemon (never resumes or creates one)', flush=True)

    ws3 = Workspace(base)
    ws3.turn('idle')
    start_controller(ws3)
    msg = ws3.refuses_auto_start()
    assert 'already running' in msg, msg
    print('  ok    a second auto start refuses while the observer is alive',
          flush=True)
    ws3.stop_observer()

    ws4 = Workspace(base)
    ws4.turn('idle')
    start_controller(ws4)
    ws4.stop_observer()
    path = au._auto_path(Path(ws4.root), THREAD)
    record = json.loads(path.read_text())
    record['thread_id'] = OTHER
    path.write_text(json.dumps(record) + '\n', encoding='utf-8')
    msg = ws4.refuses_auto('status')
    assert 'bind' in msg or 'misnamed' in msg, msg
    print('  ok    a foreign/misnamed controller record refuses instead of '
          'being repaired', flush=True)


def scenario_wire(base):
    ws = Workspace(base)
    print('auto start at an idle boundary: opt-in, zero settings calls, '
          'LOW waiting, dedup, display, same thread', flush=True)
    ws.turn('idle')
    payload = start_controller(ws)
    assert payload['auto']['enabled'] is True
    assert payload['auto']['observer']['alive'] is True
    assert payload['mode'] == 'automatic'
    assert payload['requested']['effort'] is None
    assert payload['effective'] == 'Unknown'
    assert payload['feature']['state'] == 'disabled'
    assert 'underDevelopment' in (payload['feature']['stage'] or '')
    names = {rec['method'] for rec in ws.wire() if rec.get('event') == 'rpc'}
    assert 'thread/settings/update' not in names
    assert 'thread/turns/list' in names and 'experimentalFeature/list' in names
    attach = ws.attach_record()
    assert attach is not None and attach['thread_id'] == THREAD
    assert attach['effort']['requested'] is None
    assert any(entry['kind'] == 'lifecycle' and entry['event'] == 'started'
               for entry in ws.aj())
    print('  ok    auto start attaches at the idle boundary with ZERO '
          'settings calls; the feature probe is read-only (disabled/'
          'underDevelopment)', flush=True)

    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=5000)
    time.sleep(0.4)
    assert ws.efforts() == [], ('idle without workers must not select LOW: %r'
                                % ws.efforts())
    proc, pid, start, sid = ws.live_child()
    try:
        ws.register_task('task-wire', 'worker-w', A1, pending=True)
        ws.write_own('task-wire', 'worker-w', pid, start, sid, bg=False)
        wait_until(settled_efforts(ws, ['low']),
                   what='LOW applied at the verified waiting boundary')
        wait_until(lambda: (ws.auto_record()['current'] or {}).get('signal')
                   == 'quiet_wait', what='quiet_wait decision persisted')
        attach = ws.attach_record()
        assert attach['effort']['requested'] == 'low'
        assert attach['effort']['source'] == 'auto'
        assert attach['effort']['ack'] == 'acknowledged'
        record = ws.auto_record()
        assert record['current']['signal'] == 'quiet_wait'
        assert record['current']['effort'] == 'low'
        status = call(ws.auto_argv('status', '--json'))
        assert status['mode'] == 'automatic'
        assert status['requested']['effort'] == 'low'
        assert status['requested']['source'] == 'auto'
        assert status['requested']['ack'] == 'acknowledged'
        assert status['pending'] is None
        assert status['attach_auto_flag'] is True
        assert status['effective'] == 'Unknown'
        assert status['native_observed']['effort'] == 'low'
        print('  ok    positively recognized quiet wait (with verified '
              'scoped owner) selects concrete requested LOW (source auto, '
              'acknowledged); idle without workers stays unchanged',
              flush=True)

        time.sleep(0.3)   # let the mutation cycle settle
        frozen = len(ws.settings_calls())
        wire0 = len(ws.wire())
        wait_until(lambda: len([r for r in ws.wire(after=wire0)
                                if r.get('event') == 'rpc']) >= 3,
                   what='steady-state read burst')
        time.sleep(0.2)
        assert len(ws.settings_calls()) == frozen, 'no extra settings calls'
        delta = ws.wire(after=wire0)
        methods = [rec['method'] for rec in delta if rec.get('event') == 'rpc']
        assert methods and set(methods) <= {'initialize', 'thread/read',
                                            'thread/turns/list'}, methods
        assert len(methods) % 3 == 0 and len(methods) >= 3, methods
        assert 'thread/settings/update' not in methods
        assert 'experimentalFeature/list' not in methods and 'model/list' not in methods
        print('  ok    no extra calls: settled decisions are never re-sent '
              'and each steady-state cycle is exactly one bounded read burst '
              '(%d RPCs, %d cycles)' % (len(methods), len(methods) // 3),
              flush=True)

        intents = [e for e in ws.journal_entries() if e['kind'] == 'intent']
        results = {e['attempt']: e for e in ws.journal_entries()
                   if e['kind'] == 'result'}
        assert any(e['source'] == 'auto' and e['requested'] == 'low'
                   for e in intents), intents
        assert all(e['attempt'] in results for e in intents)
        assert results[intents[-1]['attempt']]['ack'] == 'acknowledged'
        print('  ok    the auto-source setter keeps its durable intent-before-'
              'RPC receipt pair in the unchanged attach journal', flush=True)

        assert_forbidden_absent(ws)
        assert_same_thread(ws)
        assert ws.auto_record()['thread_id'] == THREAD
        print('  ok    same-thread history: every thread-scoped RPC carries '
              'the exact attached thread id; no turn/start, no thread '
              'resume/start/fork, no turn/settings, no feature toggle ever '
              'crosses the wire', flush=True)

        payload = ws.stop_observer()
        assert payload['auto']['observer']['alive'] is False
        assert ws.auto_record()['enabled'] is False
        print('  ok    auto stop signals ONLY the observer process group; the '
              'attach record stays active', flush=True)
    finally:
        try:
            proc.kill()
        except OSError:
            pass


def scenario_wake(base):
    ws = Workspace(base)
    print('exact-attempt wake: LOW wait, ghost receipts ignored, exact '
          'terminal receipt wakes XHIGH before substantive work, obsolete '
          'completion ignored, active turn queues only', flush=True)
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=4000)
    proc, pid, start, sid = ws.live_child()
    proc2 = None
    try:
        ws.register_task('task-alpha', 'worker-a', A1, pending=True)
        ws.write_own('task-alpha', 'worker-a', pid, start, sid)
        start_controller(ws)
        wait_until(settled_efforts(ws, ['low']), what='LOW waiting')

        dpid, dstart, dsid = ws.dead_identity()
        ws.register_task('task-beta', 'worker-b', B1, pending=True)
        ws.write_own('task-beta', 'worker-b', dpid, dstart, dsid, bg=False)
        wait_until(lambda: {w['task']: w['state']
                             for w in (ws.auto_record()['workers'])}
                   .get('task-alpha') == 'running'
                   and {w['task']: w['state']
                        for w in ws.auto_record()['workers']}
                   .get('task-beta') == 'unknown',
                   what='two worker tasks observed (running / interrupted-'
                        'Unknown)')
        print('  ok    two worker tasks are observed from the exact ledgers: '
              'the live attempt is running, the attempt without a receipt '
              'and live ownership is interrupted-Unknown', flush=True)

        # ghost receipts (attempt ids that are NOT the current latest) must
        # never wake: no settings call, no wake signal
        ws.write_receipt('task-alpha', 'worker-a', GHOST1, exit_code=0)
        ws.write_receipt('task-beta', 'worker-b', GHOST2, exit_code=0)
        wait_until(lambda: ws.auto_record()['context']['obsolete'] >= 2,
                   what='ghost receipts counted as obsolete')
        time.sleep(0.5)
        assert ws.efforts() == ['low'], ws.efforts()
        record = ws.auto_record()
        assert record['current']['signal'] == 'quiet_wait'
        status = call(ws.auto_argv('status', '--json'))
        assert 'Unknown' in (status['last_cycle_error'] or '')
        print('  ok    obsolete/unregistered completion receipts are '
              'ignored (counted, never a wake); the interrupted attempt '
              'keeps an actionable Unknown status and the switches stay '
              'pending', flush=True)

        # the EXACT current attempt id of task-alpha reaches a terminal
        # receipt -> XHIGH before any substantive turn starts
        ws.register_task('task-alpha', 'worker-a', A1, pending=False)
        ws.write_receipt('task-alpha', 'worker-a', A1, state='succeeded',
                         exit_code=0)
        ws.clear_own('task-alpha', 'worker-a')
        wait_until(settled_efforts(ws, ['low', 'xhigh']),
                   what='exact-attempt wake for XHIGH')
        wait_until(lambda: (ws.auto_record()['current'] or {}).get('signal')
                   == 'attempt_terminal_wake', what='wake decision persisted')
        record = ws.auto_record()
        assert record['current']['signal'] == 'attempt_terminal_wake'
        assert record['current']['effort'] == 'xhigh'
        attach = ws.attach_record()
        assert attach['effort']['requested'] == 'xhigh'
        assert attach['effort']['source'] == 'auto'
        assert attach['effort']['ack'] == 'acknowledged'
        assert ws.behavior_doc()['read_status'] == 'idle'
        assert_forbidden_absent(ws)
        status = call(ws.auto_argv('status', '--json'))
        assert status['requested']['effort'] == 'xhigh'
        assert status['mode'] == 'automatic'
        alpha = [w for w in status['workers'] if w['task'] == 'task-alpha']
        assert alpha and alpha[0]['state'] == 'terminal'
        assert alpha[0]['exit_code'] == 0
        assert 'never treated as accepted delivery' in status['caution']
        print('  ok    the exact-attempt terminal receipt wakes XHIGH at the '
              'idle boundary BEFORE substantive work (no turn started; the '
              'exit 0 is reported, never claimed as accepted delivery)',
              flush=True)

        frozen = len(ws.settings_calls())
        time.sleep(0.5)
        assert len(ws.settings_calls()) == frozen
        print('  ok    the woken XHIGH is held while the results await the '
              'turn; no extra calls', flush=True)

        # a running substantive turn is never relabelled: only the pending
        # choice is queued, no setter fires while active
        ws.turn('active', turn_id='t2', turn_status='inProgress')
        wait_until(lambda: (ws.attach_record()['pending'] or {}).get('effort')
                   == 'xhigh', what='pending queued while the turn runs')
        time.sleep(0.4)
        assert ws.efforts() == ['low', 'xhigh'], ws.efforts()
        print('  ok    while a turn runs the choice is only QUEUED as '
              'pending; the running turn is never relabelled (no setter)',
              flush=True)

        # clear task-beta's dead own and start a verified waiting worker for
        # the next wait cycle after t2 completes
        ws.clear_own('task-beta', 'worker-b')
        proc2, pid2, start2, sid2 = ws.live_child()
        ws.register_task('task-delta', 'worker-d', A2, pending=True)
        ws.write_own('task-delta', 'worker-d', pid2, start2, sid2, bg=False)

        # the turn completes: the pending choice is consumed at the idle
        # boundary (already the acknowledged requested level -> settled,
        # queue cleared, no extra call), then the verified quiet wait lowers
        # to LOW
        ws.turn('idle', turn_id='t2', turn_status='completed',
                duration_ms=9000)
        wait_until(lambda: ws.attach_record()['pending'] is None,
                   what='pending consumed at the idle boundary')
        assert ws.efforts() == ['low', 'xhigh']
        wait_until(settled_efforts(ws, ['low', 'xhigh', 'low']),
                   what='LOW again after the quiet wait')
        wait_until(lambda: len(ws.auto_record()['history']) >= 3
                   and ws.auto_record()['history'][-1]['signal'] == 'quiet_wait',
                   what='final quiet_wait history persisted')
        record = ws.auto_record()
        assert record['history'][-1]['signal'] == 'quiet_wait'
        assert [h['effort'] for h in record['history']] == \
            ['low', 'xhigh', 'low']
        assert_forbidden_absent(ws)
        assert_same_thread(ws)
        print('  ok    same thread retained across the whole lifecycle; the '
              'queued choice is consumed at the idle boundary and the next '
              'verified quiet wait selects LOW again', flush=True)
    finally:
        for p in (proc, proc2):
            if p is not None:
                try:
                    p.kill()
                except OSError:
                    pass
    ws.stop_observer()


def scenario_manual(base):
    ws = Workspace(base)
    print('manual override: owner pin suspends automation, resume is '
          'authority only, stop', flush=True)
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=3000)
    proc, pid, start, sid = ws.live_child()
    try:
        ws.register_task('task-manual', 'worker-m', A1, pending=True)
        ws.write_own('task-manual', 'worker-m', pid, start, sid, bg=False)
        start_controller(ws)
        wait_until(settled_efforts(ws, ['low']), what='LOW waiting')

        payload = ws.auto_call('manual', '--effort', 'xhigh',
                               '--reason', 'owner choice')
        assert payload['requested']['effort'] == 'xhigh'
        assert payload['requested']['source'] == 'manual'
        attach = ws.attach_record()
        assert attach['owner_pin']['effort'] == 'xhigh'
        assert attach['auto'] is False
        record = ws.auto_record()
        assert record['suspended'] == 'owner'
        status = call(ws.auto_argv('status', '--json'))
        assert status['mode'] == 'suspended (owner)'
        assert status['owner_pin']['effort'] == 'xhigh'
        print('  ok    auto manual --effort applies the concrete owner level '
              '(source manual) and pins automation off', flush=True)

        frozen = len(ws.settings_calls())
        time.sleep(0.6)
        assert len(ws.settings_calls()) == frozen, 'no automatic mutation ' \
                                                  'while suspended'
        print('  ok    while suspended the observer keeps observing read-only '
              'and performs NO mutation', flush=True)

        payload = ws.auto_call('resume')
        assert payload['resolutions'] == 1
        record = ws.auto_record()
        assert record['suspended'] == ''
        status = call(ws.auto_argv('status', '--json'))
        assert status['mode'] == 'automatic'
        print('  ok    auto resume restores authority (mode automatic) and '
              'never claims retroactive delivery', flush=True)

        payload = ws.stop_observer()
        assert payload['auto']['observer']['alive'] is False
        assert ws.auto_record()['enabled'] is False
        assert_forbidden_absent(ws)
        assert_same_thread(ws)
    finally:
        try:
            proc.kill()
        except OSError:
            pass


def scenario_stop(base):
    ws = Workspace(base)
    print('STOP: no connection and no mutation while active; never '
          'auto-resumed', flush=True)
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=3000)
    proc_w, pid_w, start_w, sid_w = ws.live_child()
    proc = None
    try:
        ws.register_task('task-stopwait', 'worker-s', B1, pending=True)
        ws.write_own('task-stopwait', 'worker-s', pid_w, start_w, sid_w,
                     bg=False)
        start_controller(ws)
        wait_until(settled_efforts(ws, ['low']), what='LOW waiting')

        ws.set_stop(True)
        wait_until(lambda: (call(ws.auto_argv('status', '--json'))['auto']
                            ['suspended'] == 'stop'),
                   what='the observer records the STOP hold')
        wire0 = len(ws.wire())
        settings0 = len(ws.settings_calls())
        time.sleep(0.8)
        assert len(ws.wire()) == wire0, 'the observer makes NO connection ' \
                                        'while STOP is active'
        assert len(ws.settings_calls()) == settings0
        status = call(ws.auto_argv('status', '--json'))
        assert status['stop_active'] is True
        assert status['auto']['suspended'] == 'stop'
        print('  ok    while STOP is active the observer stays alive but makes '
              'no connection and no call at all', flush=True)

        ws.set_stop(False)
        wait_until(lambda: 'never auto-resumed' in
                   (ws.auto_record()['suspended_reason'] or ''),
                   what='the STOP-lift note is recorded')
        wire0 = len(ws.wire())
        time.sleep(0.8)
        assert len(ws.settings_calls()) == settings0, 'STOP never auto-resumes'
        assert len(ws.wire()) == wire0, 'mutations stay paused (no ' \
                                        'connection) until the explicit resume'
        print('  ok    after STOP lifts the mutations stay paused until the '
              'explicit owner resume (never auto-resumed)', flush=True)

        ws.auto_call('resume')
        ws.register_task('task-stopwait', 'worker-s', B1, pending=False)
        ws.write_receipt('task-stopwait', 'worker-s', B1, exit_code=0)
        ws.clear_own('task-stopwait', 'worker-s')
        wait_until(settled_efforts(ws, ['low', 'xhigh']),
                   what='mutations resume after the explicit resume')
        print('  ok    after the explicit resume the exact-attempt wake '
              'applies XHIGH again', flush=True)
    finally:
        for p in (proc_w, proc):
            if p is not None:
                try:
                    p.kill()
                except OSError:
                    pass
    ws.stop_observer()
    assert_forbidden_absent(ws)
    assert_same_thread(ws)


def scenario_failed_setter(base):
    ws = Workspace(base)
    print('failed setter: typed rejection recorded as unavailable, timeout '
          'as uncertain, no blind retry, resume is authority only', flush=True)
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=3000)
    ws.behavior({'settings': 'reject'})
    proc_w, pid_w, start_w, sid_w = ws.live_child()
    proc = None
    try:
        ws.register_task('task-failset', 'worker-f', B1, pending=True)
        ws.write_own('task-failset', 'worker-f', pid_w, start_w, sid_w,
                     bg=False)
        start_controller(ws)
        wait_until(lambda: len(ws.settings_calls()) == 1
                   and ws.attach_record()['effort']['ack'] == 'unavailable',
                   what='the rejected LOW attempt is recorded')
        attach = ws.attach_record()
        assert attach['effort']['requested'] == 'low'
        assert attach['effort']['source'] == 'auto'
        assert attach['effort']['ack'] == 'unavailable'
        entries = ws.journal_entries()
        results = [e for e in entries if e['kind'] == 'result']
        assert results and results[-1]['ack'] == 'unavailable'
        assert results[-1]['error']
        time.sleep(0.5)
        assert len(ws.settings_calls()) == 1, 'no blind retry of the ' \
                                              'rejected target'
        status = call(ws.auto_argv('status', '--json'))
        assert status['requested']['ack'] == 'unavailable'
        print('  ok    a typed provider rejection is recorded as unavailable '
              'with its durable receipt; the same target is never retried',
              flush=True)

        # a NEW target (the wake) is a new operation: send it, then let the
        # RPC time out -> uncertain (interrupted) acknowledgement
        ws.behavior({'settings': 'silence'})
        ws.register_task('task-failset', 'worker-f', B1, pending=False)
        ws.write_receipt('task-failset', 'worker-f', B1, exit_code=0)
        ws.clear_own('task-failset', 'worker-f')
        wait_until(lambda: len(ws.settings_calls()) == 2
                   and ws.attach_record()['effort']['requested'] == 'xhigh',
                   timeout=30.0, what='the XHIGH attempt is sent')
        wait_until(lambda: ws.attach_record()['effort']['ack'] == 'uncertain',
                   timeout=30.0, what='the timed-out attempt is uncertain')
        entries = ws.journal_entries()
        results = {e['attempt']: e for e in entries if e['kind'] == 'result'}
        intents = [e for e in entries if e['kind'] == 'intent']
        assert all(e['attempt'] in results for e in intents)
        assert results[2]['ack'] == 'uncertain'
        time.sleep(0.5)
        assert len(ws.settings_calls()) == 2, 'no blind retry while the ' \
                                              'acknowledgement is uncertain'
        wait_until(lambda: 'no blind retry' in
                   (ws.auto_record()['last_cycle_error'] or ''),
                   what='the blocked uncertain target is reported')
        status = call(ws.auto_argv('status', '--json'))
        assert status['requested']['ack'] == 'uncertain'
        assert 'no blind retry' in (status['last_cycle_error'] or '')
        print('  ok    a timed-out setter is uncertain (interrupted '
              'Unknown), journaled, and blocked - never blindly retried',
              flush=True)

        # the owner resume acknowledges AUTHORITY only: the original
        # uncertain receipt stays intact and the same target may then be
        # attempted again as a NEW attempt
        ws.behavior({'settings': 'ok'})
        ws.auto_call('resume')
        wait_until(lambda: len(ws.settings_calls()) == 3
                   and ws.attach_record()['effort']['ack'] == 'acknowledged',
                   what='the resumed NEW attempt is acknowledged')
        entries = ws.journal_entries()
        results = {e['attempt']: e for e in entries if e['kind'] == 'result'}
        assert results[2]['ack'] == 'uncertain', 'the original uncertain ' \
                                                 'receipt is preserved'
        assert results[3]['ack'] == 'acknowledged'
        resolutions = [e for e in entries
                       if e['kind'] == 'owner-resolution']
        assert resolutions, 'the owner resolution receipt is journaled'
        attach = ws.attach_record()
        assert attach['effort']['requested'] == 'xhigh'
        assert attach['effort']['ack'] == 'acknowledged'
        print('  ok    resume keeps the original uncertain receipt intact '
              '(the cap exit and evidence are preserved) and allows a NEW '
              'attempt, which is then acknowledged', flush=True)
    finally:
        for p in (proc_w, proc):
            if p is not None:
                try:
                    p.kill()
                except OSError:
                    pass
    ws.stop_observer()
    assert_forbidden_absent(ws)
    assert_same_thread(ws)


def scenario_degraded_metadata(base):
    ws = Workspace(base)
    print('degraded metadata: an exact completion remains pending until '
          'metadata is valid', flush=True)
    proc, pid, start, sid = ws.live_child()
    try:
        aid = A1
        ws.turn('idle', 't1', 'completed', 3000)
        ws.register_task('task-metadata', 'worker-m', aid, pending=True)
        ws.write_own('task-metadata', 'worker-m', pid, start, sid, bg=False)
        start_controller(ws)
        wait_until(settled_efforts(ws, ['low']), what='verified waiting LOW')

        ws.behavior({'read_status': 'systemError'})
        ws.register_task('task-metadata', 'worker-m', aid, pending=False)
        ws.write_receipt('task-metadata', 'worker-m', aid, exit_code=0)
        ws.clear_own('task-metadata', 'worker-m')
        wait_until(lambda: any(w['task'] == 'task-metadata'
                               and w['worker'] == 'worker-m'
                               and w['attempt_id'] == aid
                               and w['state'] == 'terminal'
                               and w['exit_code'] == 0
                               for w in ws.auto_record()['workers']),
                   what='the exact worker is observed terminal during systemError')
        record = ws.auto_record()
        assert aid not in record['context']['seen_receipts'], \
            'invalid metadata must not acknowledge the completion receipt'
        assert not record['context']['wake'], \
            'invalid metadata must leave the wake unset'
        assert ws.efforts() == ['low'], \
            'no XHIGH may go on the wire while metadata is invalid'

        ws.behavior({'read_status': 'idle'})
        wait_until(settled_efforts(ws, ['low', 'xhigh']),
                   what='the exact completion wakes XHIGH after recovery')
        assert ws.efforts() == ['low', 'xhigh']
        assert_same_thread(ws)
        print('  ok    the exact completion stays unacknowledged during '
              'systemError and wakes XHIGH on the same thread after recovery',
              flush=True)
    finally:
        if proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
        proc.wait(timeout=5)
        ws.stop_observer()
    assert_forbidden_absent(ws)


def scenario_interrupted(base):
    ws = Workspace(base)
    print('interrupted attempt: exact evidence unavailable keeps the '
          'switches pending with an actionable status; the exact current '
          'attempt still wakes', flush=True)
    ws.turn('idle')   # no turn at all yet
    start_controller(ws)
    time.sleep(0.4)
    assert ws.settings_calls() == [], 'no turn and no wake: zero calls'

    proc, pid, start, sid = ws.live_child()
    try:
        ws.register_task('task-gamma', 'worker-g', G1, pending=True)
        ws.write_own('task-gamma', 'worker-g', pid, start, sid, bg=False)
        wait_until(lambda: any(w['task'] == 'task-gamma'
                               and w['state'] == 'running'
                               for w in ws.auto_record()['workers']),
                   what='task-gamma observed live before interruption')
        proc.kill()
        proc.wait(timeout=5)
        ws.clear_own('task-gamma', 'worker-g')
        wait_until(lambda: any(w['task'] == 'task-gamma'
                               and w['state'] == 'unknown'
                               for w in ws.auto_record()['workers']),
                   what='the interrupted attempt is observed as unknown')
        record = ws.auto_record()
        gamma = [w for w in record['workers'] if w['task'] == 'task-gamma']
        assert gamma and gamma[0]['state'] == 'unknown'
        assert gamma[0]['attempt_id'] == G1
        assert ws.settings_calls() == [], 'an interrupted attempt never wakes'
        status = call(ws.auto_argv('status', '--json'))
        assert 'Unknown' in (status['last_cycle_error'] or '')
        assert 'stay pending' in status['last_cycle_error']
        print('  ok    an attempt without a terminal receipt and without live '
              'ownership is interrupted-Unknown: no wake, switches stay '
              'pending, actionable status - no inference from generic log text',
              flush=True)

        ws.write_receipt('task-gamma', 'worker-g', GHOST1, exit_code=0)
        wait_until(lambda: ws.auto_record()['context']['obsolete'] >= 1,
                   what='the ghost receipt is counted obsolete')
        time.sleep(0.4)
        assert ws.settings_calls() == []
        print('  ok    a receipt for a non-current attempt id is obsolete and '
              'ignored', flush=True)

        ws.register_task('task-gamma', 'worker-g', G1, pending=False)
        ws.write_receipt('task-gamma', 'worker-g', G1, state='failed',
                         exit_code=2)
        wait_until(settled_efforts(ws, ['xhigh']),
                   what='the exact current attempt wakes even on a failed exit')
        wait_until(lambda: any(w['task'] == 'task-gamma'
                               and w['state'] == 'terminal'
                               and w['exit_code'] == 2
                               for w in ws.auto_record()['workers']),
                   what='the terminal attempt exit is reported')
        status = call(ws.auto_argv('status', '--json'))
        gamma = [w for w in status['workers'] if w['task'] == 'task-gamma']
        assert gamma[0]['state'] == 'terminal' and gamma[0]['exit_code'] == 2
        assert status['requested']['effort'] == 'xhigh'
        assert status['requested']['source'] == 'auto'
        print('  ok    the EXACT current attempt id wakes XHIGH (a terminal '
              'event, not a delivery claim; the failed exit is reported)',
              flush=True)
    finally:
        if proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
    ws.stop_observer()
    assert_forbidden_absent(ws)
    assert_same_thread(ws)


def scenario_late_manual_interleaving(base):
    ws = Workspace(base)
    print('a manual HIGH arriving after turn metadata suspends automation '
          'before any setter', flush=True)
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=3000)
    proc, pid, start, sid = ws.live_child()
    try:
        ws.register_task('task-manual-window', 'worker-manual', A1,
                         pending=True)
        ws.write_own('task-manual-window', 'worker-manual', pid, start, sid,
                     bg=False)
        ws.behavior({'late_manual': True})
        start_controller(ws)
        wait_until(lambda: any(row.get('event') == 'fixture_owner_effort'
                               for row in ws.wire()),
                   what='the fake owner changes the second read to HIGH')
        wait_until(lambda: ws.auto_record()['suspended'] == 'native',
                   what='the persisted native suspension is observed')
        assert ws.settings_calls() == [], ws.settings_calls()
        attach = ws.attach_record()
        assert attach['auto'] is False
        assert attach['native']['effort'] == 'high'
        assert ws.auto_record()['suspended'] == 'native'
        print('  ok    the second same-thread read observes HIGH and suspends '
              'without a settings RPC', flush=True)
    finally:
        try:
            proc.kill()
        except OSError:
            pass
    ws.stop_observer()
    assert_forbidden_absent(ws)
    assert_same_thread(ws)


def scenario_late_low_lost_ownership(base):
    ws = Workspace(base)
    print('a dwell-deferred quiet LOW is not written after its live owner '
          'becomes unknown', flush=True)
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=3000)
    proc = None
    proc2 = None
    try:
        proc, pid, start, sid = ws.live_child()
        ws.register_task('task-late-initial', 'worker-late-initial', A1,
                         pending=True)
        ws.write_own('task-late-initial', 'worker-late-initial', pid, start,
                     sid, bg=False)
        payload, text, code = ws.attach()
        assert code == 0, (code, text)
        payload, text, code = ws.auto_start('--dwell', '5')
        assert code == 0, (code, text)
        wait_until(settled_efforts(ws, ['low']), what='initial verified LOW')

        ws.register_task('task-late-initial', 'worker-late-initial', A1,
                         pending=False)
        ws.write_receipt('task-late-initial', 'worker-late-initial', A1,
                         exit_code=0)
        ws.clear_own('task-late-initial', 'worker-late-initial')
        wait_until(settled_efforts(ws, ['low', 'xhigh']),
                   what='the exact receipt applies verified XHIGH')
        wait_until(lambda: ws.auto_record()['context']['wake_ack'] is True,
                   what='the XHIGH wake is acknowledged')
        record = ws.auto_record()
        assert record['dwell'] == 5.0
        dwell_deadline = time.monotonic() + record['dwell']

        ws.turn('active', turn_id='t2', turn_status='inProgress')
        wait_until(lambda: ws.auto_record()['context']['turn_id'] == 't2'
                   and ws.auto_record()['context']['wake'] is False,
                   what='the acknowledged wake retires at the next turn boundary')
        proc2, pid2, start2, sid2 = ws.live_child()
        ws.register_task('task-disappears', 'worker-disappears', A2,
                         pending=True)
        ws.write_own('task-disappears', 'worker-disappears', pid2, start2,
                     sid2, bg=False)
        ws.turn('idle', turn_id='t2', turn_status='completed', duration_ms=3000)
        wait_until(lambda: (ws.auto_record()['current'] or {}).get('signal')
                   == 'quiet_wait' and len(ws.settings_calls()) == 2,
                   what='quiet LOW is selected but deferred by dwell')
        ws.clear_own('task-disappears', 'worker-disappears')
        wait_until(lambda: any(row.get('task') == 'task-disappears'
                               and row.get('state') == 'unknown'
                               for row in ws.auto_record()['workers']),
                   what='the lost owner has an unknown exit')

        def thread_read_count():
            return sum(row.get('method') == 'thread/read'
                       for row in ws.wire())

        unknown_poll_count = thread_read_count()
        wait_until(lambda: time.monotonic() >= dwell_deadline, timeout=9,
                   what='the original dwell deadline passes')
        polls_at_deadline = thread_read_count()
        assert polls_at_deadline >= unknown_poll_count
        wait_until(lambda: thread_read_count() > polls_at_deadline, timeout=9,
                   what='the observer polls again after the dwell deadline')

        assert ws.efforts() == ['low', 'xhigh'], ws.efforts()
        assert len(ws.settings_calls()) == 2, ws.settings_calls()
        record = ws.auto_record()
        assert any(row.get('task') == 'task-disappears'
                   and row.get('state') == 'unknown'
                   for row in record['workers']), record['workers']
        print('  ok    a post-deadline observer poll confirms no deferred '
              'LOW setter fires after ownership is lost', flush=True)
    finally:
        for child in (proc, proc2):
            if child is not None:
                try:
                    child.kill()
                except OSError:
                    pass
    ws.stop_observer()
    assert_forbidden_absent(ws)
    assert_same_thread(ws)


def scenario_native_manual(base):
    ws = Workspace(base)
    print('native manual change suspends automation and is never '
          'overwritten', flush=True)
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=3000)
    proc, pid, start, sid = ws.live_child()
    try:
        ws.register_task('task-native', 'worker-n', A1, pending=True)
        ws.write_own('task-native', 'worker-n', pid, start, sid, bg=False)
        start_controller(ws)
        wait_until(settled_efforts(ws, ['low']), what='LOW waiting')
        # the owner changes the effort natively (TUI): the fake now reads high
        ws.behavior({'read_effort': 'high'})
        wait_until(lambda: ws.auto_record()['suspended'] == 'native',
                   what='native manual change suspends automation')
        attach = ws.attach_record()
        assert attach['auto'] is False
        assert attach['native']['effort'] == 'high'
        frozen = len(ws.settings_calls())
        time.sleep(0.6)
        assert len(ws.settings_calls()) == frozen, 'the native value is never ' \
                                                  'overwritten'
        status = call(ws.auto_argv('status', '--json'))
        assert status['mode'] == 'suspended (native)'
        print('  ok    a fresh native reading outside the anchors suspends '
              'automation and no setter overwrites the owner\'s value',
              flush=True)
        ws.stop_observer()
        assert_forbidden_absent(ws)
        assert_same_thread(ws)
    finally:
        try:
            proc.kill()
        except OSError:
            pass


def scenario_ack_wake_latch(base):
    ws = Workspace(base)
    print('acknowledged wake latch: routine active is quiet, an exact '
          'receipt wakes alone, a stale pending LOW and a dwell deferral '
          'never erase the wake, retirement only at a later observed turn '
          'boundary', flush=True)
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=4000)
    proc, pid, start, sid = ws.live_child()
    proc2 = None
    try:
        ws.register_task('task-latch', 'worker-l', A1, pending=True)
        ws.write_own('task-latch', 'worker-l', pid, start, sid, bg=False)
        start_controller(ws)
        wait_until(settled_efforts(ws, ['low']), what='LOW waiting')

        # deterministic regression: unknown/routine active turn while the
        # same trusted native worker still runs - mere activity must never
        # fabricate the proven turn_in_progress XHIGH (the quiet-wait
        # decision is unchanged, only the quiet count resets).
        ws.turn('active', turn_id='t2', turn_status='inProgress')
        wait_until(lambda: ws.auto_record()['context']['turn_id'] == 't2',
                   what='the routine active turn is adopted')
        time.sleep(0.5)
        record = ws.auto_record()
        assert record['current']['signal'] == 'quiet_wait', record['current']
        assert record['current']['effort'] == 'low'
        assert record['context']['wake'] is False
        assert ws.efforts() == ['low'], ws.efforts()
        print('  ok    a routine active turn (named worker still running, '
              'no fresh receipt) never selects turn_in_progress XHIGH',
              flush=True)

        # deterministic regression: an exact fresh terminal receipt while
        # the turn is still active is the ONLY XHIGH source; the wake is
        # preserved and only intent is queued (no native setter fires
        # while active).
        ws.register_task('task-latch', 'worker-l', A1, pending=False)
        ws.write_receipt('task-latch', 'worker-l', A1, state='succeeded',
                         exit_code=0)
        ws.clear_own('task-latch', 'worker-l')
        wait_until(lambda: (ws.auto_record()['current'] or {}).get('signal')
                   == 'attempt_terminal_wake',
                   what='the exact receipt wakes XHIGH while active')
        record = ws.auto_record()
        assert record['current']['effort'] == 'xhigh'
        assert record['context']['wake'] is True
        assert record['context']['wake_ack'] is False
        wait_until(lambda: (ws.attach_record()['pending'] or {}).get('effort')
                   == 'xhigh',
                   what='the queued wake is recorded as pending intent')
        time.sleep(0.5)
        assert ws.efforts() == ['low'], \
            'no native setter while a turn is active'
        print('  ok    the exact receipt while active selects the XHIGH '
              'wake once, keeps the latched wake outstanding and queues '
              'only intent (zero settings calls while active)', flush=True)

        # the turn completes: the wake applies at the acknowledged idle
        # boundary, the pending intent is cleared record-only, and the
        # latched wake still holds until a SUBSEQUENT observed turn
        # boundary (never at the consumption boundary).
        ws.turn('idle', turn_id='t2', turn_status='completed',
                duration_ms=9000)
        wait_until(settled_efforts(ws, ['low', 'xhigh']),
                   what='the woken XHIGH applies at the idle boundary')
        wait_until(lambda: ws.attach_record()['pending'] is None,
                   what='the consumed pending choice is cleared')
        wait_until(lambda: ws.auto_record()['context']['wake_ack'] is True,
                   what='the concrete acknowledged native level arms the '
                        'latch')
        time.sleep(0.5)
        record = ws.auto_record()
        assert record['context']['wake'] is True
        assert record['context']['wake_ack'] is True
        assert ws.efforts() == ['low', 'xhigh'], ws.efforts()
        attach = ws.attach_record()
        assert attach['effort']['requested'] == 'xhigh'
        assert attach['effort']['ack'] == 'acknowledged'
        print('  ok    the acknowledged matching native requested level '
              'arms the latch; idle polls alone never retire the wake',
              flush=True)

        # deterministic regression: a successfully applied wake followed by
        # a new turn retires exactly at the observed turn boundary, and
        # only then can the verified quiet wait select LOW again.
        proc2, pid2, start2, sid2 = ws.live_child()
        ws.register_task('task-after', 'worker-l', B1, pending=True)
        ws.write_own('task-after', 'worker-l', pid2, start2, sid2, bg=False)
        ws.turn('active', turn_id='t3', turn_status='inProgress')
        wait_until(lambda: ws.auto_record()['context']['wake'] is False,
                   what='the acknowledged wake retires at the turn boundary')
        record = ws.auto_record()
        assert record['context']['wake_ack'] is False
        assert record['context']['turn_id'] == 't3'
        assert record['current']['signal'] == 'attempt_terminal_wake'
        ws.turn('idle', turn_id='t3', turn_status='completed',
                duration_ms=9000)
        wait_until(settled_efforts(ws, ['low', 'xhigh', 'low']),
                   what='LOW after the completed turn of the retired wake')
        wait_until(lambda: (ws.auto_record()['current'] or {}).get('signal')
                   == 'quiet_wait',
                   what='the final quiet wait decision is persisted')
        record = ws.auto_record()
        assert record['context']['wake'] is False
        print('  ok    the successfully applied wake retires only at the '
              'next observed turn boundary, then the verified quiet wait '
              'selects LOW again', flush=True)
    finally:
        for p in (proc, proc2):
            if p is not None:
                try:
                    p.kill()
                except OSError:
                    pass
    ws.stop_observer()
    assert_forbidden_absent(ws)
    assert_same_thread(ws)

    # deterministic regression: a dwell-deferred apply and a stale pending
    # LOW queued before the wake can never erase or consume the latched
    # XHIGH before any native update.
    ws2 = Workspace(base)
    print('dwell deferral + stale pending LOW: intent can never erase the '
          'latched wake', flush=True)
    ws2.turn('idle', turn_id='t1', turn_status='completed', duration_ms=4000)
    proc3 = None
    try:
        proc3, pid3, start3, sid3 = ws2.live_child()
        ws2.register_task('task-dwell', 'worker-d', A1, pending=True)
        ws2.write_own('task-dwell', 'worker-d', pid3, start3, sid3, bg=False)
        payload, text, code = ws2.attach()
        assert code == 0, (code, text)
        payload, text, code = ws2.auto_start('--dwell', '600')
        assert code == 0, (code, text)
        assert ws2.auto_record()['dwell'] == 600.0
        wait_until(settled_efforts(ws2, ['low']), what='LOW waiting')

        # the exact receipt wakes XHIGH, but the dwell defers the apply:
        # the wake must stay outstanding across the deferral.
        ws2.register_task('task-dwell', 'worker-d', A1, pending=False)
        ws2.write_receipt('task-dwell', 'worker-d', A1, state='succeeded',
                          exit_code=0)
        ws2.clear_own('task-dwell', 'worker-d')
        wait_until(lambda: (ws2.auto_record()['current'] or {}).get('signal')
                   == 'attempt_terminal_wake',
                   what='the exact receipt wakes XHIGH under the dwell')
        time.sleep(0.5)
        record = ws2.auto_record()
        assert record['context']['wake'] is True
        assert record['context']['wake_ack'] is False
        assert ws2.efforts() == ['low'], \
            'the dwell deferral never erases the wake with a premature call'

        # a stale pending LOW (intent queued before the wake, before any
        # native update) must never be consumed at an idle boundary while
        # the wake is outstanding.
        ws2.inject_pending('low')
        time.sleep(0.5)
        record = ws2.auto_record()
        attach = ws2.attach_record()
        assert record['current']['signal'] == 'attempt_terminal_wake'
        assert record['current']['effort'] == 'xhigh'
        assert record['context']['wake'] is True
        assert record['context']['wake_ack'] is False
        assert attach['pending'] is not None
        assert attach['pending']['effort'] == 'low'
        assert ws2.efforts() == ['low'], 'a stale pending LOW never applies'

        # a turn wholly missed between polls is an unrelated observation:
        # it never consumes the unacknowledged wake either.
        ws2.turn('idle', turn_id='t2b', turn_status='completed',
                 duration_ms=5000)
        wait_until(lambda: ws2.auto_record()['context']['turn_id'] == 't2b',
                   what='the fully missed turn is adopted')
        time.sleep(0.5)
        record = ws2.auto_record()
        attach = ws2.attach_record()
        assert record['context']['wake'] is True
        assert record['current']['signal'] == 'attempt_terminal_wake'
        assert attach['pending'] is not None
        assert attach['pending']['effort'] == 'low'
        assert ws2.efforts() == ['low']
        print('  ok    a dwell-deferred wake, a stale pending LOW and a '
              'missed turn never consume or erase the latched XHIGH before '
              'any native update', flush=True)
    finally:
        if proc3 is not None:
            try:
                proc3.kill()
            except OSError:
                pass
    ws2.stop_observer()
    assert_forbidden_absent(ws2)
    assert_same_thread(ws2)


def scenario_native_identity(base):
    ws = Workspace(base)
    print('native workspace identity: physical membership by samefile/'
          'canonical paths, zero calls for foreign or nested-Git cwds',
          flush=True)
    repo = ws.root / 'repo'
    repo.mkdir()
    (repo / '.git').mkdir()
    alias = Path(base) / (ws.root.name + '-alias')
    os.symlink(repo, alias)
    foreign = Path(base) / 'foreign-workspace'
    foreign.mkdir()
    nested = ws.root / 'scratch' / 'nested-git'
    nested.mkdir(parents=True)
    (nested / '.git').mkdir()
    nested_cwd = nested / 'sub'
    nested_cwd.mkdir()
    ws.behavior({'read_cwd': str(repo)})
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=3000)
    proc, pid, start, sid = ws.live_child()
    try:
        ws.register_task('task-ident', 'worker-i', A1, pending=True)
        ws.write_own('task-ident', 'worker-i', pid, start, sid, bg=False)
        start_controller(ws)
        wait_until(settled_efforts(ws, ['low']),
                   what='LOW applies at a direct-child main-clone cwd')

        # samefile alias acceptance: the daemon reports the clone through
        # an alias spelling; canonical identity accepts it.
        ws.behavior({'read_cwd': str(alias)})
        ws.register_task('task-ident', 'worker-i', A1, pending=False)
        ws.write_receipt('task-ident', 'worker-i', A1, exit_code=0)
        ws.clear_own('task-ident', 'worker-i')
        wait_until(settled_efforts(ws, ['low', 'xhigh']),
                   what='the wake applies through the samefile alias cwd')
        attach = ws.attach_record()
        assert attach['effort']['requested'] == 'xhigh'
        assert attach['effort']['ack'] == 'acknowledged'
        ws.turn('active', turn_id='t2', turn_status='inProgress')
        wait_until(lambda: A1 in ws.auto_record()['context']['seen_receipts']
                   and ws.auto_record()['context']['turn_id'] == 't2'
                   and ws.auto_record()['context']['wake'] is False,
                   what='the acknowledged wake retires at the boundary')
        print('  ok    a direct-child main clone and a samefile alias '
              'spelling of it are accepted by physical identity', flush=True)

        # back to LOW at the verified clone so a later wake is a new
        # target (the decision dedup never re-sends a settled pair).
        # the first worker already ended; a distinct live waiter is
        # still pending before this idle boundary.
        ws.register_task('task-still-waiting', 'worker-m', G1, pending=True)
        ws.write_own('task-still-waiting', 'worker-m', pid, start, sid, bg=False)
        ws.turn('idle', turn_id='t2', turn_status='completed',
                duration_ms=9000)
        wait_until(settled_efforts(ws, ['low', 'xhigh', 'low']),
                   what='LOW returns after the retired wake')

        # Establish scoped live ownership before the test workspace
        # moves. A terminal receipt without that history is ignored.
        ws.register_task('task-ident2', 'worker-i', B1, pending=True)
        ws.write_own('task-ident2', 'worker-i', pid, start, sid, bg=False)
        wait_until(lambda: any(
            entry['attempt_id'] == B1 and entry['state'] == 'running'
            for entry in ws.auto_record()['context']['watched']),
            what='the second exact attempt is observed before it completes')

        # a foreign cwd refuses with ZERO settings calls (pre-write).
        ws.behavior({'read_cwd': str(foreign)})
        ws.register_task('task-ident2', 'worker-i', B1, pending=False)
        ws.write_receipt('task-ident2', 'worker-i', B1, exit_code=0)
        ws.clear_own('task-ident2', 'worker-i')
        wait_until(lambda: 'not physically inside this workspace'
                   in (ws.auto_record()['last_cycle_error'] or ''),
                   what='the foreign cwd is refused before any write')
        time.sleep(0.5)
        assert ws.efforts() == ['low', 'xhigh', 'low'], \
            'a foreign thread cwd never receives an automatic write'

        # a nested unrelated Git repository refuses the same way.
        ws.behavior({'read_cwd': str(nested_cwd)})
        wait_until(lambda: 'unrelated Git'
                   in (ws.auto_record()['last_cycle_error'] or ''),
                   what='the nested unrelated Git cwd is refused')
        time.sleep(0.5)
        assert ws.efforts() == ['low', 'xhigh', 'low'], \
            'a nested unrelated Git cwd never receives an automatic write'
        print('  ok    foreign and nested unrelated Git cwds block every '
              'automatic write with zero settings calls', flush=True)

        # restoring the verified member cwd lets the outstanding wake
        # apply again (the refusal never erased the receipt evidence).
        ws.behavior({'read_cwd': str(repo)})
        wait_until(settled_efforts(ws, ['low', 'xhigh', 'low', 'xhigh']),
                   what='the wake applies after the cwd is verified again')
    finally:
        try:
            proc.kill()
        except OSError:
            pass
    ws.stop_observer()
    assert_forbidden_absent(ws)
    assert_same_thread(ws)


def scenario_uncertainty_gate(base):
    ws = Workspace(base)
    print('uncertainty gate: an unresolved ambiguous AUTO acknowledgement '
          'denies automatic writes of ANY level until the owner resolves',
          flush=True)
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=3000)
    proc, pid, start, sid = ws.live_child()
    try:
        ws.register_task('task-gate', 'worker-g', A1, pending=True)
        ws.write_own('task-gate', 'worker-g', pid, start, sid, bg=False)
        start_controller(ws)
        wait_until(settled_efforts(ws, ['low']), what='LOW waiting')

        # the wake apply times out: durable uncertain intent, never success
        ws.behavior({'settings': 'silence'})
        ws.register_task('task-gate', 'worker-g', A1, pending=False)
        ws.write_receipt('task-gate', 'worker-g', A1, exit_code=0)
        ws.clear_own('task-gate', 'worker-g')
        wait_until(lambda: ws.attach_record()['effort']['requested']
                   == 'xhigh'
                   and ws.attach_record()['effort']['ack'] == 'uncertain',
                   timeout=30.0,
                   what='the timed-out wake apply stays uncertain')
        time.sleep(0.5)
        assert len(ws.settings_calls()) == 2
        print('  ok    the ambiguous AUTO acknowledgement is preserved as '
              'durable uncertain intent (never invented success)', flush=True)

        # a fresh observer run must not write ANY level while the
        # ambiguity stays unresolved - not even a fresh LOW target.
        ws.behavior({'settings': 'ok'})
        receipt = (ws.root / 'coord' / 'results' / 'worker-g'
                   / 'task-gate.attempts' / (A1 + '.json'))
        receipt.unlink()
        ws.stop_observer()
        ws.turn('idle', turn_id='t2', turn_status='completed',
                duration_ms=3000)
        ws.register_task('task-gate', 'worker-g', A2, pending=True)
        ws.write_own('task-gate', 'worker-g', pid, start, sid, bg=False)
        payload, text, code = ws.auto_start()
        assert code == 0, (code, text)
        wait_until(lambda: 'no automatic settings write of ANY level'
                   in (ws.auto_record()['last_cycle_error'] or ''),
                   what='the any-level denial is reported')
        time.sleep(0.5)
        assert ws.efforts() == ['low', 'xhigh'], \
            'an unresolved ambiguous AUTO ack denies writes of any level'
        print('  ok    even a fresh LOW target is denied while the '
              'ambiguous AUTO acknowledgement stays unresolved', flush=True)

        # the explicit owner resolution lifts the gate. the original
        # unconsumed wake retries with authority; the failure history
        # stays on the wire. running A2 allows LOW only after that wake
        # retires and t3 completes with positive duration.
        ws.auto_call('resume')
        wait_until(settled_efforts(ws, ['low', 'xhigh', 'xhigh']),
                   what='the original unconsumed wake retries with authority')
        wait_until(lambda: ws.attach_record()['effort']['requested']
                   == 'xhigh'
                   and ws.attach_record()['effort']['ack'] == 'acknowledged'
                   and ws.auto_record()['context']['wake_ack'] is True,
                   what='the retried XHIGH is acknowledged')
        ws.turn('active', turn_id='t3', turn_status='inProgress')
        wait_until(lambda: ws.auto_record()['context']['turn_id'] == 't3'
                   and ws.auto_record()['context']['wake'] is False,
                   what='the acknowledged wake retires at the t3 boundary')
        ws.turn('idle', turn_id='t3', turn_status='completed',
                duration_ms=3000)
        wait_until(settled_efforts(ws, ['low', 'xhigh', 'xhigh', 'low']),
                   what='the real running A2 allows LOW after the boundary')
        attach = ws.attach_record()
        assert attach['effort']['requested'] == 'low'
        assert attach['effort']['ack'] == 'acknowledged'
        print('  ok    the explicit owner resume retries the unconsumed '
              'wake, then running A2 allows acknowledged LOW', flush=True)
    finally:
        try:
            proc.kill()
        except OSError:
            pass
    ws.stop_observer()
    assert_forbidden_absent(ws)
    assert_same_thread(ws)


def scenario_latch_repro(base):
    """The deterministic synthetic-metadata repro: a stored acknowledged
    pair never arms or retires a latched wake without matching fresh
    native idle evidence (the exact GLM failure at db85574)."""
    print('latch repro: stored acknowledged values, active turns, stale '
          'acks and missed boundaries never erase the latched wake',
          flush=True)
    ceiling = 'xhigh'
    context = au._fresh_context()
    context.update({'turn_id': 't1', 'turn_status': 'completed',
                    'wake': True, 'wake_ack': False,
                    'wake_at': '2026-11-29T16:51:59Z', 'quiet': 0})
    base_facts = {
        'metadata_ok': True, 'status': 'active',
        'turn': {'id': 't2', 'status': 'inProgress'},
        'new_wake': [], 'waiting_verified': True, 'pending_effort': None,
        'native_requested': 'xhigh', 'native_ack': 'acknowledged',
        'native_fresh': 'medium',
        'native_ack_at': '2026-11-29T16:51:00Z',
    }
    # the exact repro: a stored acknowledged pair, an ACTIVE observation
    # and no matching fresh readback must not arm the latch.
    assert au.decide(context, dict(base_facts), 2, ceiling) is None
    assert context['wake'] is True and context['wake_ack'] is False
    # a turn boundary wholly missed between polls must not retire the
    # unarmed wake.
    facts = dict(base_facts, status='idle',
                 turn={'id': 't3', 'status': 'completed'})
    assert au.decide(context, facts, 2, ceiling) is None
    assert context['turn_id'] == 't3'
    assert context['wake'] is True and context['wake_ack'] is False
    # A matching idle native reading and acknowledged setting arm the
    # latch even when the acknowledgement timestamp predates this wake.
    facts = dict(facts, native_fresh='xhigh')
    assert au.decide(context, facts, 2, ceiling) is None
    assert context['wake'] is True and context['wake_ack'] is True
    # A latch armed on the current observation cannot retire on that
    # observation's same boundary.
    context = au._fresh_context()
    context.update({'turn_id': 't2', 'turn_status': 'inProgress',
                    'wake': True, 'wake_ack': False,
                    'wake_at': '2026-11-29T16:51:59Z', 'quiet': 0})
    boundary_facts = dict(
        base_facts, status='idle', native_fresh='xhigh',
        turn={'id': 't3', 'status': 'completed'})
    assert au.decide(context, boundary_facts, 2, ceiling) is None
    assert context['turn_id'] == 't3'
    assert context['wake'] is True and context['wake_ack'] is True
    # retirement only at a subsequent observed turn boundary.
    facts = dict(facts, status='active',
                 turn={'id': 't4', 'status': 'inProgress'})
    assert au.decide(context, facts, 2, ceiling) is None
    assert context['wake'] is False and context['wake_ack'] is False
    assert context['wake_at'] == ''
    # an unknown wake age (a legacy record) never arms from stale data.
    context = au._fresh_context()
    context.update({'turn_id': 't1', 'turn_status': '', 'wake': True,
                     'wake_ack': False, 'wake_at': '', 'quiet': 0})
    assert au.decide(context, dict(facts, status='idle',
                                    native_fresh='xhigh',
                                    native_ack_at='2026-11-29T16:52:10Z'),
                     2, ceiling) is None
    assert context['wake'] is True and context['wake_ack'] is False
    # a mere active turn never triggers XHIGH on its own.
    context = au._fresh_context()
    context.update({'turn_id': 't1', 'turn_status': 'completed'})
    assert au.decide(context, dict(base_facts, new_wake=[]), 2,
                     ceiling) is None
    # a Low ceiling clamps the wake target and arms from matching low.
    context = au._fresh_context()
    facts = dict(base_facts, status='idle',
                turn={'id': 't9', 'status': 'completed'},
                new_wake=[A1], native_fresh='medium',
                native_requested='low', native_ack='acknowledged',
                native_ack_at='')
    decision = au.decide(context, facts, 2, 'low')
    assert decision is not None and decision['effort'] == 'low'
    assert context['wake'] is True and context['wake_ack'] is False
    facts = dict(facts, new_wake=[], native_fresh='low',
                native_ack_at='2026-11-29T16:52:10Z')
    assert au.decide(context, facts, 2, 'low') is None
    assert context['wake_ack'] is True
    # a verified quiet ongoing worker still allows Low when no wake is
    # owed.
    context = au._fresh_context()
    context.update({'turn_id': 't1', 'turn_status': 'completed'})
    facts = dict(base_facts, status='idle',
                 turn={'id': 't1', 'status': 'completed'},
                 native_requested=None, native_ack=None,
                 native_fresh='medium', native_ack_at='')
    assert au.decide(context, facts, 2, ceiling) is None
    decision = au.decide(context, facts, 2, ceiling)
    assert decision is not None and decision['effort'] == 'low'
    print('  ok    the latch arms only from matching fresh native idle '
          'evidence with an applicable acknowledgement, retires only at '
          'a subsequent observed boundary, and quiet Low still flows',
          flush=True)


def main():
    with tempfile.TemporaryDirectory(prefix='lead-auto-') as base:
        try:
            scenario_start_guards(base)
            scenario_wire(base)
            scenario_wake(base)
            scenario_ack_wake_latch(base)
            scenario_native_identity(base)
            scenario_uncertainty_gate(base)
            scenario_latch_repro(base)
            scenario_manual(base)
            scenario_stop(base)
            scenario_failed_setter(base)
            scenario_degraded_metadata(base)
            scenario_interrupted(base)
            scenario_late_manual_interleaving(base)
            scenario_late_low_lost_ownership(base)
            scenario_native_manual(base)
        finally:
            for ws in WORKSPACES:
                ws.force_stop()
    print()
    print('all automatic lead-effort checks passed')


if __name__ == '__main__':
    main()
