#!/usr/bin/env python3
# Unio — Copyright (C) 2026 damt.xyz and contributors
# SPDX-License-Identifier: Apache-2.0; see LICENSE and NOTICE.
"""Lifecycle and fault-truthfulness suite for the automatic effort controller.

Offline deterministic tests covering the 0.5.34 observer/control lifecycle
repairs:
- wrong owner / active managed-owned lead refusal;
- post-spawn fault rollback (failed launch acknowledgement, failed journal
  write) leaving zero active observer processes and no false running record;
- auto-attempts journal cap before start and before settings apply;
- retryable admission skips summarized by condition without filling the
  durable decisions journal one row per poll, plus condition distinction
  between temporary refusals, unsupported transport and uncertain outcomes;
- transient native state/lock contention (attach.lock, auto.lock, atomic-
  replace transient read races) keeping the controller bounded and alive;
- dead observer status never displaying as running automatic effort;
- STOP lifecycle and concurrent final history retention on stop via fresh
  locked read.

All providers are mocked by a local deterministic websocket proxy; no real
daemon, model turn, global setting, live chat or real owner is touched.
"""
import contextlib
import fcntl
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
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
THREAD = 'fake-lifecycle-thread-1'
A1 = 'a1' * 16

FAKE_PROXY_TEMPLATE = '''#!/usr/bin/env python3
"""Generated fake `codex app-server proxy` for lifecycle fault tests."""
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
            effort = behavior().get('read_effort')
            if effort is None:
                effort = state.get('efforts', {}).get(thread_id, 'medium')
            read_cwd = behavior().get('read_cwd', CWD_DEFAULT)
            thread_doc = {
                'id': thread_id,
                'status': {'type': behavior().get('read_status', 'idle')},
                'reasoningEffort': effort,
                'model': behavior().get('read_model', MODEL),
                'turns': []}
            if read_cwd is not None:
                thread_doc['cwd'] = read_cwd
            reply({'id': request_id, 'result': {'thread': thread_doc}})
        elif method == 'thread/turns/list':
            pause_file = behavior().get('pause_file')
            entered_file = behavior().get('entered_file')
            if pause_file and Path(pause_file).exists():
                if entered_file:
                    Path(entered_file).write_text('in_cycle\\n')
                wait_end = time.monotonic() + 1.5
                while Path(pause_file).exists() and time.monotonic() < wait_end:
                    time.sleep(0.02)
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
                time.sleep(0.05)
                continue
            return message
    raise AssertionError('expected Refusal for %r' % (argv,))


def invoke(argv, tries=40):
    for attempt in range(tries):
        buffer = io.StringIO()
        try:
            with contextlib.redirect_stdout(buffer):
                code = cli.main(argv)
        except REFUSALS as exc:
            if attempt < tries - 1 and _transient(str(exc)):
                time.sleep(0.05)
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


def wait_until(pred, timeout=20.0, step=0.05, what='condition'):
    """Bounded wait; tolerant of a pre-observer state file being
    absent (a None document raises on dereference: a 'not yet'
    verdict, never a failure and never a relaxed assertion).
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


def pid_alive(pid):
    if not pid or pid <= 0:
        return False
    info = au._proc_stat(pid)
    return info is not None and info[0] not in ('Z', 'X')


WORKSPACES = []


class Workspace:
    counter = 0

    def __init__(self, base, tier='low'):
        Workspace.counter += 1
        WORKSPACES.append(self)
        self.root = Path(base) / ('lead-lifecycle-' + str(Workspace.counter))
        self.root.mkdir(mode=0o700)
        coord = self.root / 'coord'
        coord.mkdir(mode=0o700)
        (coord / 'work-policy.json').write_text(json.dumps({
            'schema_version': 1, 'mode': 'yolo', 'tier': tier,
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
                  .replace('__LOADED__', json.dumps([THREAD]))
                  .replace('__MODEL__', json.dumps(MODEL))
                  .replace('__CWD__', json.dumps(str(self.root))))
        self.binary.write_text(script, encoding='utf-8')
        os.chmod(self.binary, 0o700)
        self.behavior_path.write_text('{}', encoding='utf-8')
        self.children = []

    def behavior_doc(self):
        try:
            doc = json.loads(self.behavior_path.read_text())
        except ValueError:
            doc = {}
        return doc if isinstance(doc, dict) else {}

    def behavior(self, doc):
        merged = self.behavior_doc()
        merged.update(doc)
        self.behavior_path.write_text(json.dumps(merged), encoding='utf-8')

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
        state_path.write_text(json.dumps(state) + '\n', encoding='utf-8')
        os.chmod(state_path, 0o600)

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

    def live_child(self):
        proc = subprocess.Popen(['sleep', '300'])
        self.children.append(proc)
        with open('/proc/%d/stat' % proc.pid, 'rb') as stream:
            raw = stream.read(4096)
        rest = raw[raw.rfind(b')') + 2:].split()
        return proc, proc.pid, int(rest[19]), int(rest[3])

    def write_own(self, task, worker, pid, start, sid, bg=False,
                  boot_id=None):
        if boot_id is None:
            boot_id = au._current_boot()
        doc = {
            'schema_version': 1, 'boot_id': boot_id, 'worker': worker,
            'task': task, 'shell_pid': pid, 'shell_start': start,
            'shell_sid': sid, 'provider_pid': None,
            'provider_sid': None, 'provider_start': None,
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
            self.root / 'coord' / 'reports' / '.owners' / worker
            / (task + '.own'),
            self.root / 'coord' / 'reports' / (task + '.own'),
            self.root / 'coord' / 'reports' / (task + '.pid'),
        ):
            if path.exists() or path.is_symlink():
                path.unlink()

    def start_live_worker(self, task, worker, attempt_id, bg=False):
        proc, pid, start, sid = self.live_child()
        self.register_task(task, worker, attempt_id, pending=True)
        self.write_own(task, worker, pid, start, sid, bg=bg)
        return proc

    def auto_argv(self, control, *extra):
        return ['--project', str(self.root), 'auto', control] + list(extra)

    def attach(self):
        return invoke(['--project', str(self.root), 'attach', 'attach',
                       '--thread-id', THREAD, '--codex-binary',
                       str(self.binary), '--rpc-timeout', '3', '--json'])

    def auto_start(self, poll='0.08', quiet='2', rpc_timeout='2', *extra):
        return invoke(self.auto_argv(
            'start', '--thread-id', THREAD, '--codex-binary', str(self.binary),
            '--poll-interval', poll, '--quiet-polls', quiet, '--dwell', '0',
            '--rpc-timeout', rpc_timeout, '--json') + list(extra))

    def refuses_auto_start(self, *extra):
        return refuses(self.auto_argv(
            'start', '--thread-id', THREAD, '--codex-binary', str(self.binary),
            '--poll-interval', '0.08', '--quiet-polls', '2', '--dwell', '0',
            '--rpc-timeout', '2') + list(extra))

    def status(self):
        return call(self.auto_argv('status', '--json'))

    def auto_record(self):
        for attempt in range(40):
            try:
                return au.load_auto_record(Path(self.root), THREAD)
            except REFUSALS as exc:
                if attempt < 39 and _transient(str(exc)):
                    time.sleep(0.05)
                    continue
                raise

    def aj(self):
        for attempt in range(40):
            try:
                return au.aj_entries(Path(self.root), THREAD)
            except REFUSALS as exc:
                if attempt < 39 and _transient(str(exc)):
                    time.sleep(0.05)
                    continue
                raise

    def wire(self):
        if not self.log_path.exists():
            return []
        return [json.loads(line)
                for line in self.log_path.read_text().splitlines()
                if line.strip()]

    def settings_calls(self):
        return [rec for rec in self.wire()
                if rec.get('event') == 'rpc'
                and rec.get('method') == 'thread/settings/update']

    def stop_observer(self):
        payload, _, code = invoke(self.auto_argv('stop', '--json'))
        assert code == 0, payload
        return payload

    def force_stop(self):
        for proc in getattr(self, 'children', ()):
            if proc.poll() is None:
                try:
                    proc.kill()
                except OSError:
                    pass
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
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline:
                if not pid_alive(pid):
                    return
                time.sleep(0.05)
            try:
                os.killpg(pid, 9)
            except OSError:
                pass


def _write_managed_owner(root, stopped=False, corrupt=False):
    effort_dir = root / 'coord' / 'lead-effort'
    effort_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    sid = 'lead-' + '12' * 12
    owner_path = effort_dir / 'owner.json'
    if corrupt:
        owner_path.write_text('{corrupt', encoding='utf-8')
        os.chmod(owner_path, 0o600)
        return
    owner_path.write_text(json.dumps({'session_id': sid}) + '\n',
                          encoding='utf-8')
    os.chmod(owner_path, 0o600)
    state_path = effort_dir / (sid + '.json')
    state_path.write_text(json.dumps({
        'session_id': sid, 'stopped': stopped, 'workspace': str(root),
    }) + '\n', encoding='utf-8')
    os.chmod(state_path, 0o600)


def scenario_wrong_owner(base):
    print('wrong owner: managed owner guard and lead policy guard', flush=True)
    ws = Workspace(base)
    ws.turn('idle')
    _write_managed_owner(ws.root, stopped=False)
    msg = ws.refuses_auto_start()
    assert 'active managed owned lead' in msg, msg
    assert ws.wire() == []
    assert not (ws.root / 'coord' / 'lead-session-attach').exists()
    print('  ok    auto start refuses while an active managed owned lead '
          'exists (zero proxy calls, no attach/auto store created)', flush=True)

    _write_managed_owner(ws.root, corrupt=True)
    msg = ws.refuses_auto_start()
    assert 'unreadable' in msg, msg
    print('  ok    corrupt managed owner record refuses fail-closed',
          flush=True)

    ws2 = Workspace(base)
    ws2.turn('idle')
    (ws2.root / 'coord' / 'work-policy.json').write_text(json.dumps({
        'schema_version': 1, 'mode': 'yolo', 'tier': 'low',
        'lead_agent': 'claude', 'accounts': {'claude': 'claude-shared'},
    }) + '\n', encoding='utf-8')
    msg = ws2.refuses_auto_start()
    assert 'registered lead mismatch' in msg, msg
    assert ws2.wire() == []
    print('  ok    wrong registered lead_agent refuses before proxy spawn',
          flush=True)

    _write_managed_owner(ws.root, stopped=True)
    payload, _, code = ws.auto_start()
    assert code == 0, payload
    assert payload['auto']['observer']['alive'] is True
    ws.stop_observer()
    print('  ok    stopped managed owned lead permits auto start', flush=True)


def scenario_start_fault_after_spawn(base):
    print('start fault after local process is created: clean rollback',
          flush=True)
    ws = Workspace(base)
    ws.turn('idle')

    # Fault A: _proc_start_time returns None (failed launch acknowledgement)
    spawned = []
    real_popen = au.subprocess.Popen
    real_start_time = au._proc_start_time

    def tracking_popen(*pargs, **pkwargs):
        proc = real_popen(*pargs, **pkwargs)
        cmd = pargs[0] if pargs else pkwargs.get('args', [])
        if isinstance(cmd, (list, tuple)) and '--observe' in cmd:
            spawned.append(proc)
        return proc

    au.subprocess.Popen = tracking_popen
    au._proc_start_time = lambda pid: None
    try:
        msg = ws.refuses_auto_start()
    finally:
        au.subprocess.Popen = real_popen
        au._proc_start_time = real_start_time
    assert 'launch acknowledgement' in msg, msg
    assert len(spawned) == 1
    assert not pid_alive(spawned[0].pid), 'spawned observer must be killed'
    record = ws.auto_record()
    assert record is not None
    assert record['enabled'] is False
    assert record['observer_pid'] == 0
    assert record['observer_started'] == ''
    status = ws.status()
    assert status['mode'] == 'disabled'
    assert status['auto']['enabled'] is False
    assert status['auto']['observer']['alive'] is False
    print('  ok    failed launch acknowledgement kills spawned observer and '
          'leaves no false running record', flush=True)

    # Fault B: aj_append raises Refusal after local process was spawned
    spawned.clear()
    real_aj_append = au.aj_append

    def failing_aj(*a, **kw):
        raise at.Refusal('injected journal write refusal')

    au.subprocess.Popen = tracking_popen
    au.aj_append = failing_aj
    try:
        msg = ws.refuses_auto_start()
    finally:
        au.subprocess.Popen = real_popen
        au.aj_append = real_aj_append
    assert 'injected journal write refusal' in msg, msg
    assert len(spawned) == 1
    assert not pid_alive(spawned[0].pid), 'spawned observer must be killed'
    record = ws.auto_record()
    assert record['enabled'] is False
    assert record['observer_pid'] == 0
    status = ws.status()
    assert status['mode'] == 'disabled'
    assert status['auto']['enabled'] is False
    assert status['auto']['observer']['alive'] is False
    print('  ok    failed journal write after spawn kills spawned observer '
          'and leaves no false running record', flush=True)

    # Restart after previous stopped_at record must succeed cleanly
    payload, _, code = ws.auto_start()
    assert code == 0, payload
    assert payload['mode'] == 'automatic'
    assert payload['auto']['observer']['alive'] is True
    ws.stop_observer()
    print('  ok    subsequent auto start succeeds cleanly after stopped '
          'rollback record', flush=True)


def scenario_journal_cap(base):
    print('journal cap: pre-start refusal and pre-RPC observer suspend',
          flush=True)
    ws = Workspace(base)
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=1000)
    assert ws.attach()[2] == 0
    for idx in range(au.AJ_ENTRIES_BOUND):
        au.aj_append(ws.root, THREAD, {
            'v': au.AJ_VERSION, 'kind': 'decision', 'at': au._now(),
            'thread_id': THREAD, 'effort': 'low', 'signal': 'quiet_wait',
            'applied': True})
    msg = ws.refuses_auto_start()
    assert 'journal is full' in msg, msg
    assert ws.auto_record() is None
    print('  ok    auto start refuses when auto-attempts journal is at cap '
          '(no observer spawned)', flush=True)

    ws2 = Workspace(base)
    ws2.turn('idle')
    ws2.start_live_worker('task-jcap', 'worker-j', A1)
    payload, _, code = ws2.auto_start(poll='0.06', quiet='2')
    assert code == 0, payload
    assert len(ws2.aj()) == 1
    # Fill remaining capacity up to AJ_ENTRIES_BOUND while observer is idle
    for _ in range(au.AJ_ENTRIES_BOUND - 1):
        au.aj_append(ws2.root, THREAD, {
            'v': au.AJ_VERSION, 'kind': 'decision', 'at': au._now(),
            'thread_id': THREAD, 'effort': 'low', 'signal': 'quiet_wait',
            'applied': True})
    assert len(ws2.aj()) == au.AJ_ENTRIES_BOUND
    ws2.turn('idle', turn_id='t2', turn_status='completed', duration_ms=1000)
    wait_until(lambda: ws2.auto_record()['suspended'] == 'journal_full',
               what='observer suspends on journal_full before settings RPC')
    assert ws2.settings_calls() == [], 'zero settings RPCs when journal full'
    assert len(ws2.aj()) == au.AJ_ENTRIES_BOUND
    status = ws2.status()
    assert status['mode'] == 'suspended (journal_full)'
    ws2.stop_observer()
    print('  ok    observer suspends journal_full before making any settings '
          'RPC and truncates nothing', flush=True)


def scenario_admission_skip_and_distinction(base):
    print('retryable admission skips do not flood journal; condition '
          'distinctions', flush=True)
    ws = Workspace(base, tier='low')
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=1000)
    ws.start_live_worker('task-adm', 'worker-a', A1)
    slots_dir = (ws.root / 'coord' / '.locks' / 'work-policy-slots'
                 / 'codex-shared')
    slots_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    slot_path = slots_dir / 'wpslot-fixture.json'
    slot_path.write_text(json.dumps({
        'schema_version': 1, 'group': 'codex-shared', 'agent': 'codex',
        'worker': 'worker-1', 'task': 'task-1', 'kind': 'run',
        'created_at': '2026-11-23T10:00:00Z',
    }) + '\n', encoding='utf-8')
    # Start first with unlocked slot, then lock slot to trigger admission skip
    payload, _, code = ws.auto_start(poll='0.05', quiet='2')
    assert code == 0, payload
    fd = os.open(slot_path, os.O_RDWR | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        wait_until(lambda: 'temporary admission refusal' in
                   (ws.auto_record()['last_cycle_error'] or ''),
                   what='temporary admission refusal recorded')
        time.sleep(0.7)  # ~14 poll cycles under slot contention
        entries = ws.aj()
        assert len(entries) == 1, ('retryable admission skips must not fill '
                                   'journal: %r' % (entries,))
        status = ws.status()
        assert status['mode'] == 'automatic'
        assert status['auto']['observer']['alive'] is True
        assert status['condition']['kind'] == 'temporary_refusal'
        assert status['condition']['retryable'] is True
        assert ws.settings_calls() == []
        print('  ok    10+ retryable admission skips keep journal at 1 row '
              'and report temporary_refusal condition', flush=True)
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)

    wait_until(lambda: len(ws.settings_calls()) == 1
               and (ws.status()['requested'] or {}).get('effort') == 'low'
               and ws.status()['condition']['kind'] == 'ok',
               what='LOW applies and condition clears once admission contention clears')
    entries = ws.aj()
    assert len(entries) == 2 and entries[-1]['applied'] is True
    assert ws.status()['condition']['kind'] == 'ok'
    ws.stop_observer()

    # Unsupported transport vs uncertain setter outcome vs worker_unknown
    ws_rej = Workspace(base)
    ws_rej.turn('idle', turn_id='t1', turn_status='completed',
                duration_ms=1000)
    ws_rej.start_live_worker('task-rej', 'worker-r', A1)
    ws_rej.behavior({'settings': 'reject'})
    assert ws_rej.auto_start(poll='0.06', quiet='2')[2] == 0
    wait_until(lambda: (ws_rej.status()['requested'] or {}).get('ack')
               == 'unavailable', what='unavailable ack recorded')
    cond = ws_rej.status()['condition']
    assert cond['kind'] == 'unsupported_transport'
    assert cond['retryable'] is False
    ws_rej.stop_observer()

    ws_unc = Workspace(base)
    ws_unc.turn('idle', turn_id='t1', turn_status='completed',
                duration_ms=1000)
    ws_unc.start_live_worker('task-unc', 'worker-u', A1)
    ws_unc.behavior({'settings': 'silence'})
    assert ws_unc.auto_start(poll='0.06', quiet='2', rpc_timeout='0.6')[2] == 0
    wait_until(lambda: (ws_unc.status()['requested'] or {}).get('ack')
               == 'uncertain', timeout=20.0, what='uncertain ack recorded')
    cond = ws_unc.status()['condition']
    assert cond['kind'] == 'uncertain_outcome'
    assert cond['retryable'] is False
    ws_unc.stop_observer()

    # Worker Unknown (wrong boot_id) surfaces worker_unknown without LOW
    ws_unk = Workspace(base)
    ws_unk.turn('idle', turn_id='t1', turn_status='completed',
                duration_ms=1000)
    proc_unk, pid_unk, start_unk, sid_unk = ws_unk.live_child()
    boot = au._current_boot()
    wrong_boot = ('00000000-0000-4000-8000-000000000001'
                  if boot != '00000000-0000-4000-8000-000000000001'
                  else '00000000-0000-4000-8000-000000000002')
    ws_unk.register_task('task-unk', 'worker-k', A1, pending=True)
    ws_unk.write_own('task-unk', 'worker-k', pid_unk, start_unk, sid_unk,
                     boot_id=wrong_boot)
    assert ws_unk.auto_start(poll='0.06', quiet='2')[2] == 0
    wait_until(lambda: ws_unk.status()['condition']['kind'] == 'worker_unknown',
               what='worker_unknown condition recorded for stale boot_id')
    status_unk = ws_unk.status()
    assert status_unk['condition']['retryable'] is True
    assert status_unk['requested']['effort'] is None
    assert ws_unk.settings_calls() == []
    assert len(ws_unk.aj()) == 1
    ws_unk.stop_observer()
    print('  ok    distinct conditions for temporary_refusal, '
          'unsupported_transport, uncertain_outcome and worker_unknown',
          flush=True)


def scenario_transient_lock_contention(base):
    print('transient lock contention: observer stays alive and recovers',
          flush=True)
    ws = Workspace(base)
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=1000)
    ws.start_live_worker('task-lock', 'worker-l', A1)
    payload, _, code = ws.auto_start(poll='0.08', quiet='2')
    assert code == 0, payload
    pid = payload['auto']['observer']['pid']
    wait_until(lambda: (ws.status()['requested'] or {}).get('effort') == 'low',
               what='initial LOW settled')
    wait_until(lambda: any(
        watched.get('attempt_id') == A1
        and watched.get('state') == 'running'
        for watched in ws.auto_record()['context']['watched']),
        what='A1 is running in watched context')

    # Hold attach.lock past ml.LOCK_WAIT (5.0s) while the real terminal
    # XHIGH wake tries to queue pending via at._record_guard(root).
    attach_lock = ws.root / 'coord' / 'lead-session-attach' / 'attach.lock'
    fd = os.open(attach_lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        ws.turn('active', turn_id='t2', turn_status='inProgress')
        ws.register_task('task-lock', 'worker-l', A1, pending=False)
        ws.write_receipt('task-lock', 'worker-l', A1, exit_code=0)
        ws.clear_own('task-lock', 'worker-l')
        wait_until(lambda: 'temporary state/lock refusal' in
                   (ws.auto_record()['last_cycle_error'] or ''),
                   timeout=15.0,
                   what='observer reports transient attach.lock contention')
        assert pid_alive(pid), 'observer must NOT crash on ml.Refusal'
        status = ws.status()
        assert status['auto']['observer']['alive'] is True
        assert status['condition']['kind'] == 'temporary_refusal'
        assert status['condition']['retryable'] is True
        print('  ok    attach.lock contention (ml.Refusal) keeps observer '
              'alive and reports temporary_refusal', flush=True)
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)

    # Recovery queues the real terminal XHIGH wake while preserving the
    # acknowledged LOW request during the active turn.
    wait_until(lambda: ws.status()['last_cycle_error'] is None
               and (ws.status()['pending'] or {}).get('effort') == 'xhigh',
               timeout=15.0,
               what='observer recovers after attach.lock clears')
    status = ws.status()
    assert status['auto']['observer']['alive'] is True
    assert status['requested']['effort'] == 'low'
    assert status['requested']['ack'] == 'acknowledged'
    assert (status['current'] or {}).get('signal') == 'attempt_terminal_wake'
    ws.stop_observer()

    # Exercise observer_main in a separated child process main thread so
    # ordinary production SIGTERM/SIGINT signal setup runs intact, and
    # inject transient ml.Refusal races matching the live loaded class.
    ws2 = Workspace(base)
    ws2.turn('idle', turn_id='t1', turn_status='completed', duration_ms=1000)
    assert ws2.attach()[2] == 0
    rec = au._fresh_auto_record(ws2.root, THREAD, 'xhigh', 0.05, 2, 0.0, 2.0)
    rec['enabled'] = True
    au.save_auto_record(ws2.root, rec)

    recovered_flag = ws2.root / 'transient-recovered.flag'
    child_code = (
        'import importlib.util, os, sys\n'
        'from pathlib import Path\n'
        'source = Path(sys.argv[1])\n'
        'root = Path(sys.argv[2])\n'
        'thread_id = sys.argv[3]\n'
        'flag = Path(sys.argv[4])\n'
        'spec = importlib.util.spec_from_file_location('
        '"unio_lead_session_auto", source / "tools" / "lead-session-auto.py")\n'
        'mod = importlib.util.module_from_spec(spec)\n'
        'spec.loader.exec_module(mod)\n'
        'mod._load_siblings()\n'
        'rec = mod.load_auto_record(root, thread_id)\n'
        'rec["observer_pid"] = os.getpid()\n'
        'rec["observer_started"] = mod._proc_start_time(os.getpid()) or "1"\n'
        'mod.save_auto_record(root, rec)\n'
        'orig_load = mod.load_auto_record\n'
        'orig_save = mod.save_auto_record\n'
        'counts = {"load": 0, "save": 0}\n'
        'def flaky_load(r, tid):\n'
        '    counts["load"] += 1\n'
        '    if counts["load"] == 1:\n'
        '        raise mod.ml.Refusal("unsafe state file")\n'
        '    return orig_load(r, tid)\n'
        'def flaky_save(r, doc):\n'
        '    counts["save"] += 1\n'
        '    if counts["save"] == 1:\n'
        '        raise mod.ml.Refusal("session state busy")\n'
        '    res = orig_save(r, doc)\n'
        '    if counts["save"] >= 2:\n'
        '        flag.write_text("ok\\n", encoding="utf-8")\n'
        '    return res\n'
        'mod.load_auto_record = flaky_load\n'
        'mod.save_auto_record = flaky_save\n'
        'sys.exit(mod.observer_main(['
        '"--observe", "--project", str(root), "--thread-id", thread_id, '
        '"--poll-interval", "0.05", "--quiet-polls", "2", "--dwell", "0", '
        '"--rpc-timeout", "2"]))\n'
    )
    child = subprocess.Popen(
        [sys.executable, '-B', '-c', child_code,
         str(SOURCE), str(ws2.root), THREAD, str(recovered_flag)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        start_new_session=True,
    )
    ws2.children.append(child)
    try:
        wait_until(lambda: child.poll() is not None or recovered_flag.exists(),
                   timeout=15.0,
                   what='observer_main survives transient load/save refusals')
        assert child.poll() is None, (
            'observer_main exited unexpectedly: rc=%r stderr=%r'
            % (child.returncode, child.stderr.read()))
        child.send_signal(signal.SIGTERM)
        rc = child.wait(timeout=10.0)
        assert rc == 0, (rc, child.stdout.read(), child.stderr.read())
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5.0)
    log_text = au._observer_log_path(ws2.root, THREAD).read_text()
    assert 'temporary state refusal' in log_text
    assert 'record save failed' in log_text
    assert 'observer stopped by signal' in log_text
    print('  ok    observer_main stays bounded across transient load/save '
          'ml.Refusal races in main-thread child and recovers cleanly',
          flush=True)


def scenario_dead_status(base):
    print('dead status: dead observer never displays as running automatic '
          'effort', flush=True)
    ws = Workspace(base)
    ws.turn('idle')
    payload, _, code = ws.auto_start(poll='0.1', quiet='2')
    assert code == 0, payload
    pid = payload['auto']['observer']['pid']
    assert payload['mode'] == 'automatic'
    os.killpg(pid, signal.SIGKILL)
    wait_until(lambda: not pid_alive(pid), what='killed observer exits')

    payload, human, code = invoke(ws.auto_argv('status', '--json'))
    assert code == 0
    assert payload['mode'] == 'observer dead', payload
    assert payload['auto']['mode'] == 'observer dead', payload
    assert payload['auto']['enabled'] is False, payload
    assert payload['auto']['observer']['alive'] is False, payload
    assert payload['condition']['kind'] == 'observer_dead', payload
    _, human_text, code_h = invoke(ws.auto_argv('status'))
    assert code_h == 0
    assert 'observer dead' in human_text
    assert 'alive False' in human_text
    assert 'mode automatic' not in human_text
    print('  ok    dead observer displays observer dead (never automatic)',
          flush=True)

    # Restart after dead observer works cleanly
    payload, _, code = ws.auto_start(poll='0.1', quiet='2')
    assert code == 0
    assert payload['mode'] == 'automatic'
    assert payload['auto']['observer']['alive'] is True
    ws.stop_observer()
    print('  ok    auto start recovers cleanly after dead observer',
          flush=True)


def scenario_stop_and_concurrent_final_history(base):
    print('STOP and concurrent final history retention on stop', flush=True)
    ws = Workspace(base)
    ws.turn('idle', turn_id='t1', turn_status='completed', duration_ms=1000)
    ws.set_stop(True)
    msg = ws.refuses_auto_start()
    assert 'STOP' in msg, msg
    ws.set_stop(False)

    ws.start_live_worker('task-alpha', 'worker-a', A1)
    payload, _, code = ws.auto_start(poll='0.05', quiet='2')
    assert code == 0, payload
    wait_until(lambda: [h['effort'] for h in ws.auto_record()['history']]
               == ['low'], what='initial LOW history persisted')

    # Pause the observer inside its next cycle, complete the watched worker
    # with an immutable terminal receipt so that cycle computes XHIGH wake +
    # retired/terminal evidence, then call auto stop BEFORE the cycle
    # completes so stop reads pre-cycle record.
    pause_file = ws.root / 'pause.flag'
    entered_file = ws.root / 'entered.flag'
    pause_file.write_text('hold\n')
    ws.behavior({'pause_file': str(pause_file),
                 'entered_file': str(entered_file)})
    wait_until(lambda: entered_file.exists(),
               what='observer paused mid-cycle')

    ws.register_task('task-alpha', 'worker-a', A1, pending=False)
    ws.write_receipt('task-alpha', 'worker-a', A1, state='succeeded',
                     exit_code=0)
    ws.clear_own('task-alpha', 'worker-a')

    stop_result = {}

    def do_stop():
        stop_result['res'] = invoke(ws.auto_argv('stop', '--json'))

    stopper = threading.Thread(target=do_stop)
    stopper.start()
    time.sleep(0.15)  # allow cmd_stop to load pre-cycle record and send SIGTERM
    pause_file.unlink()
    stopper.join(timeout=10.0)
    assert not stopper.is_alive()
    payload, _, code = stop_result['res']
    assert code == 0, payload

    final = ws.auto_record()
    assert final['enabled'] is False
    assert final['observer_pid'] == 0
    assert [h['effort'] for h in final['history']] == ['low', 'xhigh'], final
    assert final['current']['signal'] == 'attempt_terminal_wake', final
    assert A1 in final['context']['seen_receipts'], final
    assert any(w['task'] == 'task-alpha' and w['state'] == 'terminal'
               for w in final['workers']), final
    print('  ok    concurrent final history, wake decision and worker state '
          'retained on stop via fresh locked read', flush=True)


def main():
    with tempfile.TemporaryDirectory(prefix='lead-auto-lifecycle-') as base:
        try:
            scenario_wrong_owner(base)
            scenario_start_fault_after_spawn(base)
            scenario_journal_cap(base)
            scenario_admission_skip_and_distinction(base)
            scenario_transient_lock_contention(base)
            scenario_dead_status(base)
            scenario_stop_and_concurrent_final_history(base)
        finally:
            for ws in WORKSPACES:
                ws.force_stop()
    print()
    print('all automatic lead-effort lifecycle fault checks passed')


if __name__ == '__main__':
    main()
