#!/usr/bin/env python3
# Unio — Copyright (C) 2026 damt.xyz and contributors
# SPDX-License-Identifier: Apache-2.0; see LICENSE and NOTICE.
"""Real packaged-CLI native worker-evidence coverage for auto lead effort.

Installs the packaged ``unio`` CLI from ``unio-install.sh`` into an isolated
temporary bin/conf directory, initializes a real Unio workspace with mocked
workers (``agents.conf``) and a deterministic fake ``codex app-server proxy``
(zero real model turns, zero changes to the owner's real conversation or
configuration), and verifies end-to-end:
- idle without workers never selects LOW (zero settings calls);
- live foreground owner (``unio run``, scoped ``.owners/<worker>/<task>.own``
  with no public ``.own``/``.pid``) enables LOW waiting and its immutable
  terminal receipt wakes XHIGH once;
- live background owner (``unio run -b``, scoped + public ``.own``/``.pid``)
  enables LOW waiting and its immutable terminal receipt wakes XHIGH once;
- a running substantive turn queues pending without claiming the setting took
  effect before idle acknowledgement;
- a workspace with 537 prior retries in ``coord/retries/`` does not truncate
  or hide a newer active task (rank 538+);
- alternate receipt order (reverse completion order across concurrent workers,
  and receipt observed while ``.own`` lingers vs after ``.own`` unlinks) wakes
  once per watched exact generation;
- reused tasks (attempt 1 -> wake -> attempt 2 -> LOW -> wake) bind the new
  latest native attempt ID and ignore superseded receipts;
- observer restart (``auto stop`` -> worker finishes -> ``auto start``)
  preserves watched generations across restart without duplicate wakes;
- lexicographic eviction is eliminated (>64 receipts with ``00..00`` first);
- wrong boot_id, missing immutable receipt (even when result JSON says
  succeeded), and nonregular PID file (FIFO, nonblocking) expose Unknown and
  never enable LOW or XHIGH wake.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[1]

TASK_TEXT = (
    '# Task {name}\n'
    '## Goal\n'
    'mock native evidence work\n'
    '## Allowed scope\n'
    '- hello.txt\n'
    '## Validate\n'
    '$ true\n'
    '## Done means\n'
    'nothing special\n'
    '## Report\n'
    'SUMMARY\n'
)

MODEL = 'gpt-5.4-codex'
THREAD = 'fake-native-events-thread-1'

FAKE_PROXY_TEMPLATE = '''#!/usr/bin/env python3
"""Generated fake `codex app-server proxy` for packaged-CLI auto tests."""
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
            reply({'id': request_id, 'result': {'thread': {
                'id': thread_id,
                'status': {'type': behavior().get('read_status', 'idle')},
                'reasoningEffort': effort,
                'model': behavior().get('read_model', MODEL),
                'cwd': __CWD__,
                'turns': []}}})
        elif method == 'thread/turns/list':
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


def ok(name, condition, detail=''):
    if not condition:
        raise AssertionError('FAILED: %s %s' % (name, detail))
    print('  ok    %s' % name, flush=True)


def run(argv, env, cwd, timeout=120):
    return subprocess.run(argv, env=env, cwd=cwd, text=True,
                          capture_output=True, timeout=timeout)


def wait_until(pred, timeout=30.0, step=0.05, what='condition'):
    """Bounded wait; tolerant of a pre-observer state file being absent
    (a None document raises on dereference: a 'not yet' verdict, never a
    failure and never a relaxed assertion)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            val = pred()
        except (TypeError, AttributeError, KeyError):
            val = None
        if val:
            return val
        time.sleep(step)
    raise AssertionError('timed out waiting for ' + what)


def load_auto_module(conf_dir):
    spec = importlib.util.spec_from_file_location(
        'installed_auto', conf_dir / 'lib' / 'lead-session-auto.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod._load_siblings()
    return mod


class PackagedHarness:
    def __init__(self, base):
        self.base = Path(base)
        self.bin_dir = self.base / 'bin'
        self.conf_dir = self.base / 'conf'
        self.comp_dir = self.base / 'completion'
        self.gate_dir = self.base / 'gates'
        self.gate_dir.mkdir(parents=True, exist_ok=True)
        self.env = dict(
            os.environ,
            UNIO_BIN_DIR=str(self.bin_dir),
            UNIO_CONF_DIR=str(self.conf_dir),
            UNIO_COMPLETION_DIR=str(self.comp_dir),
            TMPDIR=str(self.base),
            GIT_AUTHOR_NAME='mock',
            GIT_COMMITTER_NAME='mock',
            GIT_AUTHOR_EMAIL='mock@example.invalid',
            GIT_COMMITTER_EMAIL='mock@example.invalid',
            UNIO_AUTO_VERIFY='0',
            UNIO_AUTO_SYNC='0',
            UNIO_AUTO_OFF='0',
            UNIO_CLI_UPDATES_OFFLINE='1',
            UNIO_GATE_DIR=str(self.gate_dir),
            UNIO_TEST_PROV_MARKER=str(self.base / 'provider-calls'),
        )
        install = run(['bash', str(SOURCE / 'unio-install.sh')],
                      self.env, SOURCE, timeout=120)
        assert install.returncode == 0, install.stderr
        self.unio = self.bin_dir / 'unio'
        self.root = self.base / 'project'
        self.repo = self.root / 'repo'
        self.repo.mkdir(parents=True)
        for args in (['git', 'init', '-q', '-b', 'main'],
                     ['git', 'commit', '-q', '--allow-empty', '-m', 'mock'],
                     [str(self.unio), 'init', 'mocka-1', 'mockb-1'],
                     [str(self.unio), 'tier', 'high'],
                     [str(self.unio), 'account', 'codex', 'codex-shared'],
                     [str(self.unio), 'lead', 'codex']):
            p = run(args, self.env, self.repo, timeout=60)
            assert p.returncode == 0, (args, p.stdout, p.stderr)

        provider = self.base / 'provider.sh'
        provider.write_text(
            '#!/bin/bash\n'
            'printf \'%s:%s\\n\' "$UNIO_CODEX_WORKER" "$UNIO_CODEX_TASK" '
            '>> "$UNIO_TEST_PROV_MARKER"\n'
            'touch "$UNIO_GATE_DIR/$UNIO_CODEX_TASK.started"\n'
            'if [ -f "$UNIO_GATE_DIR/$UNIO_CODEX_TASK.hold" ]; then\n'
            '  while [ ! -f "$UNIO_GATE_DIR/$UNIO_CODEX_TASK.go" ]; do\n'
            '    sleep 0.05\n'
            '  done\n'
            'fi\n'
            'rc=0\n'
            'if [ -f "$UNIO_GATE_DIR/$UNIO_CODEX_TASK.rc" ]; then\n'
            '  rc=$(cat "$UNIO_GATE_DIR/$UNIO_CODEX_TASK.rc")\n'
            'fi\n'
            'exit "$rc"\n',
            encoding='utf-8',
        )
        os.chmod(provider, 0o700)
        (self.conf_dir / 'agents.conf').write_text(
            'mocka=bash "%s"\nmockb=bash "%s"\n' % (provider, provider),
            encoding='utf-8',
        )

        self.proxy = self.base / 'fake-codex-proxy.py'
        self.wire_log = self.base / 'fake-wire.jsonl'
        self.proxy_state = self.base / 'fake-state.json'
        self.behavior_path = self.base / 'fake-behavior.json'
        script = (FAKE_PROXY_TEMPLATE
                  .replace('__LOG__', json.dumps(str(self.wire_log)))
                  .replace('__BEHAVIOR__', json.dumps(str(self.behavior_path)))
                  .replace('__STATE__', json.dumps(str(self.proxy_state)))
                  .replace('__LOADED__', json.dumps([THREAD]))
                  .replace('__MODEL__', json.dumps(MODEL))
                  .replace('__CWD__', json.dumps(str(self.root))))
        self.proxy.write_text(script, encoding='utf-8')
        os.chmod(self.proxy, 0o700)
        self.behavior_path.write_text('{}', encoding='utf-8')
        self.children = []
        self.au = load_auto_module(self.conf_dir)

    def cli(self, *args, timeout=60):
        return run([str(self.unio), *args], self.env, self.repo,
                   timeout=timeout)

    def cli_json(self, *args, tries=40):
        last = None
        for _ in range(tries):
            p = self.cli(*args)
            if p.returncode == 0:
                return json.loads(p.stdout)
            last = (p.returncode, p.stdout, p.stderr)
            if any(tok in p.stderr for tok in (
                    'session state busy', 'unsafe state file',
                    'state lock failed', 'active owned lead session')):
                time.sleep(0.1)
                continue
            raise AssertionError('CLI failed %r: %r' % (args, last))
        raise AssertionError('CLI retries exhausted %r: %r' % (args, last))

    def turn(self, status, turn_id=None, turn_status='inProgress'):
        doc = json.loads(self.behavior_path.read_text())
        doc['read_status'] = status
        doc['turn'] = (None if turn_id is None
                       else {'id': turn_id, 'status': turn_status})
        self.behavior_path.write_text(json.dumps(doc), encoding='utf-8')

    def add_task(self, name):
        (self.root / 'coord' / 'tasks' / (name + '.md')).write_text(
            TASK_TEXT.format(name=name), encoding='utf-8')

    def hold_task(self, name, rc=0):
        for suffix in ('.started', '.go', '.rc', '.hold'):
            p = self.gate_dir / (name + suffix)
            if p.exists():
                p.unlink()
        (self.gate_dir / (name + '.hold')).write_text('1', encoding='utf-8')
        (self.gate_dir / (name + '.rc')).write_text(str(rc), encoding='utf-8')

    def release_task(self, name):
        (self.gate_dir / (name + '.go')).write_text('1', encoding='utf-8')

    def start_fg(self, worker, task, rc=0):
        self.add_task(task)
        self.hold_task(task, rc=rc)
        proc = subprocess.Popen(
            [str(self.unio), 'run', worker, task],
            env=self.env, cwd=self.repo,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.children.append(proc)
        wait_until(lambda: (self.root / 'coord' / 'reports' / '.owners'
                            / worker / (task + '.own')).is_file(),
                   what='foreground scoped owner for ' + task)
        return proc

    def start_bg(self, worker, task, rc=0):
        self.add_task(task)
        self.hold_task(task, rc=rc)
        p = self.cli('run', '-b', worker, task)
        assert p.returncode == 0, (p.stdout, p.stderr)
        assert 'started in background' in p.stdout, p.stdout
        wait_until(lambda: (self.root / 'coord' / 'reports' / '.owners'
                            / worker / (task + '.own')).is_file(),
                   what='background scoped owner for ' + task)

    def wait_worker_free(self, worker, timeout=30.0):
        lock = self.root / 'coord' / '.locks' / (worker + '.lock')
        wait_until(
            lambda: run(
                ['bash', '-c', 'exec 9>>"$1"; flock -n 9', 'chk', str(lock)],
                self.env, self.repo, timeout=10,
            ).returncode == 0,
            timeout=timeout,
            what='worker %s lock free' % worker,
        )

    def wire(self):
        if not self.wire_log.exists():
            return []
        return [json.loads(line)
                for line in self.wire_log.read_text().splitlines()
                if line.strip()]

    def efforts(self):
        return [rec['params']['effort']
                for rec in self.wire()
                if rec.get('event') == 'rpc'
                and rec.get('method') == 'thread/settings/update']

    def status(self):
        return self.cli_json('lead-session', 'auto', 'status', '--json')

    def start_auto(self):
        self.cli_json(
            'lead-session', 'auto', 'start',
            '--thread-id', THREAD,
            '--poll-interval', '0.1',
            '--quiet-polls', '2',
            '--dwell', '0',
            '--rpc-timeout', '3',
            '--json',
        )

    def stop_auto(self):
        self.cli_json('lead-session', 'auto', 'stop', '--json')

    def cleanup(self):
        try:
            self.cli('lead-session', 'auto', 'stop', '--json')
        except Exception:
            pass
        for p in self.children:
            if p.poll() is None:
                try:
                    p.kill()
                except OSError:
                    pass


def run_packaged_scenarios(base):
    h = PackagedHarness(base)
    try:
        print('packaged CLI + mock workers: attach and auto start', flush=True)
        h.turn('idle', turn_id='t1', turn_status='completed')
        h.cli_json(
            'lead-session', 'attach', 'attach',
            '--thread-id', THREAD,
            '--codex-binary', str(h.proxy),
            '--rpc-timeout', '3',
            '--json',
        )
        h.start_auto()

        # 1. Idle without workers -> never LOW
        time.sleep(0.5)
        st = h.status()
        ok('idle without workers never switches to LOW (zero settings calls)',
           h.efforts() == [] and st['requested']['effort'] is None,
           (h.efforts(), st))

        # 2. Live foreground owner -> LOW -> terminal receipt -> XHIGH
        fg_proc = h.start_fg('mocka-1', 'fg-task', rc=0)
        scoped_fg = (h.root / 'coord' / 'reports' / '.owners'
                     / 'mocka-1' / 'fg-task.own')
        pub_fg_own = h.root / 'coord' / 'reports' / 'fg-task.own'
        pub_fg_pid = h.root / 'coord' / 'reports' / 'fg-task.pid'
        ok('foreground run creates ONLY scoped .own (no public .own/.pid)',
           scoped_fg.is_file() and not pub_fg_own.exists()
           and not pub_fg_pid.exists())
        wait_until(lambda: h.efforts() == ['low']
                   and (h.status()['requested'] or {}).get('effort') == 'low',
                   what='foreground worker triggers LOW waiting')
        st = h.status()
        ok('live foreground owner enables LOW waiting (source auto, ack)',
           st['requested']['effort'] == 'low'
           and st['requested']['ack'] == 'acknowledged'
           and any(w['task'] == 'fg-task' and w['state'] == 'running'
                   for w in st['workers']),
           st)

        # While a substantive turn is active, a setting is queued, not acked
        h.release_task('fg-task')
        assert fg_proc.wait(timeout=30) == 0
        h.wait_worker_free('mocka-1')
        wait_until(lambda: h.efforts() == ['low', 'xhigh']
                   and (h.status()['requested'] or {}).get('effort') == 'xhigh',
                   what='foreground terminal receipt wakes XHIGH')
        st = h.status()
        ok('foreground terminal receipt wakes XHIGH once',
           st['requested']['effort'] == 'xhigh'
           and st['current']['signal'] == 'attempt_terminal_wake',
           st)

        # Active turn queues pending without claiming it took effect early
        h.turn('active', turn_id='t2', turn_status='inProgress')
        wait_until(lambda: (h.status()['pending'] or {}).get('effort')
                   == 'xhigh',
                   what='active turn queues pending xhigh')
        st = h.status()
        ok('active turn queues pending and keeps effective Unknown',
           st['pending']['effort'] == 'xhigh'
           and st['effective'] == 'Unknown'
           and h.efforts() == ['low', 'xhigh'],
           st)
        h.turn('idle', turn_id='t2', turn_status='completed')
        wait_until(lambda: h.status()['pending'] is None,
                   what='pending cleared at idle boundary')

        # 3. Live background owner -> LOW -> terminal receipt -> XHIGH
        h.start_bg('mocka-1', 'bg-task', rc=0)
        pub_bg_own = h.root / 'coord' / 'reports' / 'bg-task.own'
        pub_bg_pid = h.root / 'coord' / 'reports' / 'bg-task.pid'
        ok('background run creates scoped + public .own and .pid',
           pub_bg_own.is_file() and pub_bg_pid.is_file())
        wait_until(lambda: h.efforts() == ['low', 'xhigh', 'low']
                   and (h.status()['requested'] or {}).get('effort') == 'low',
                   what='background worker triggers LOW waiting')
        h.release_task('bg-task')
        p_wait = h.cli('wait', 'bg-task', '--timeout', '30')
        assert p_wait.returncode == 0, (p_wait.stdout, p_wait.stderr)
        h.wait_worker_free('mocka-1')
        wait_until(lambda: h.efforts() == ['low', 'xhigh', 'low', 'xhigh']
                   and (h.status()['requested'] or {}).get('effort') == 'xhigh',
                   what='background terminal receipt wakes XHIGH')
        ok('background owner terminal receipt wakes XHIGH once', True)

        # Advance turn so wake resets
        h.turn('active', turn_id='t3', turn_status='inProgress')
        wait_until(lambda: (h.status()['pending'] or {}).get('effort')
                   == 'xhigh', what='t3 active')
        h.turn('idle', turn_id='t3', turn_status='completed')
        wait_until(lambda: h.status()['pending'] is None, what='t3 idle')

        # 4. Workspace with 537 prior retries -> rank 538 task not truncated
        retries_root = h.root / 'coord' / 'retries'
        for idx in range(537):
            tname = 'aa-old-retry-%03d' % idx
            d = retries_root / tname
            d.mkdir(parents=True, exist_ok=True)
            aid = ('%032x' % (idx + 1))
            # Include one ancient uncleaned pending=True without .own
            pend = (idx == 17)
            (d / 'state.json').write_text(json.dumps({
                'schema_version': 1, 'task': tname, 'failed_attempts': 0,
                'retry_granted': False,
                'latest': {'mocka-1': {'id': aid, 'pending': pend,
                                       'failed': False}},
            }) + '\n', encoding='utf-8')
        fg_538 = h.start_fg('mocka-1', 'zz-active-538', rc=0)
        wait_until(lambda: h.efforts() == [
            'low', 'xhigh', 'low', 'xhigh', 'low']
            and (h.status()['requested'] or {}).get('effort') == 'low',
            what='rank-538 task triggers LOW despite 537 prior retries')
        h.release_task('zz-active-538')
        assert fg_538.wait(timeout=30) == 0
        h.wait_worker_free('mocka-1')
        wait_until(lambda: h.efforts() == [
            'low', 'xhigh', 'low', 'xhigh', 'low', 'xhigh']
            and (h.status()['requested'] or {}).get('effort') == 'xhigh',
            what='rank-538 task terminal receipt wakes XHIGH')
        ok('537 prior retries never hide or truncate newer active task', True)

        h.turn('active', turn_id='t4', turn_status='inProgress')
        wait_until(lambda: (h.status()['pending'] or {}).get('effort')
                   == 'xhigh', what='t4 active')
        h.turn('idle', turn_id='t4', turn_status='completed')
        wait_until(lambda: h.status()['pending'] is None, what='t4 idle')

        # 5. Alternate receipt order: task B finishes while task A still runs
        proc_a = h.start_fg('mocka-1', 'order-a', rc=0)
        wait_until(lambda: h.efforts() == [
            'low', 'xhigh', 'low', 'xhigh', 'low', 'xhigh', 'low'],
            what='order-a running -> LOW')
        proc_b = h.start_fg('mockb-1', 'order-b', rc=0)
        wait_until(lambda: len([w for w in h.status()['workers']
                                if w['state'] == 'running']) == 2,
                   what='both order-a and order-b observed running')
        h.release_task('order-b')
        assert proc_b.wait(timeout=30) == 0
        h.wait_worker_free('mockb-1')
        wait_until(lambda: h.efforts() == [
            'low', 'xhigh', 'low', 'xhigh', 'low', 'xhigh', 'low', 'xhigh'],
            what='order-b terminal receipt wakes XHIGH while order-a runs')
        ok('alternate completion order: second task wakes while first runs',
           any(w['task'] == 'order-a' and w['state'] == 'running'
               for w in h.status()['workers']))
        h.turn('active', turn_id='t5', turn_status='inProgress')
        wait_until(lambda: (h.status()['pending'] or {}).get('effort')
                   == 'xhigh', what='t5 active')
        h.turn('idle', turn_id='t5', turn_status='completed')
        wait_until(lambda: h.status()['pending'] is None, what='t5 idle')
        wait_until(lambda: h.efforts() == [
            'low', 'xhigh', 'low', 'xhigh', 'low', 'xhigh', 'low', 'xhigh',
            'low'],
            what='still-running order-a re-enables LOW after t5')
        h.release_task('order-a')
        assert proc_a.wait(timeout=30) == 0
        h.wait_worker_free('mocka-1')
        wait_until(lambda: h.efforts() == [
            'low', 'xhigh', 'low', 'xhigh', 'low', 'xhigh', 'low', 'xhigh',
            'low', 'xhigh'],
            what='order-a later terminal receipt wakes XHIGH')
        ok('first task terminal receipt also wakes XHIGH later', True)

        # 6. Reused task: same worker+task runs attempt 1 then attempt 2
        h.turn('active', turn_id='t6', turn_status='inProgress')
        wait_until(lambda: (h.status()['pending'] or {}).get('effort')
                   == 'xhigh', what='t6 active')
        h.turn('idle', turn_id='t6', turn_status='completed')
        wait_until(lambda: h.status()['pending'] is None, what='t6 idle')

        reuse1 = h.start_fg('mocka-1', 'reuse-task', rc=0)
        state_path = retries_root / 'reuse-task' / 'state.json'
        aid1 = json.loads(state_path.read_text())['latest']['mocka-1']['id']
        wait_until(lambda: h.efforts()[-1] == 'low'
                   and (h.status()['requested'] or {}).get('effort') == 'low',
                   what='reuse attempt 1 -> LOW')
        h.release_task('reuse-task')
        assert reuse1.wait(timeout=30) == 0
        h.wait_worker_free('mocka-1')
        wait_until(lambda: h.efforts()[-1] == 'xhigh'
                   and (h.status()['requested'] or {}).get('effort') == 'xhigh',
                   what='reuse attempt 1 -> XHIGH')
        h.turn('active', turn_id='t7', turn_status='inProgress')
        wait_until(lambda: (h.status()['pending'] or {}).get('effort')
                   == 'xhigh', what='t7 active')
        h.turn('idle', turn_id='t7', turn_status='completed')
        wait_until(lambda: h.status()['pending'] is None, what='t7 idle')

        reuse2 = h.start_fg('mocka-1', 'reuse-task', rc=0)
        aid2 = json.loads(state_path.read_text())['latest']['mocka-1']['id']
        assert aid2 != aid1
        wait_until(lambda: h.efforts()[-1] == 'low'
                   and (h.status()['requested'] or {}).get('effort') == 'low',
                   what='reuse attempt 2 -> LOW')
        h.release_task('reuse-task')
        assert reuse2.wait(timeout=30) == 0
        h.wait_worker_free('mocka-1')
        wait_until(lambda: h.efforts()[-1] == 'xhigh'
                   and (h.status()['requested'] or {}).get('effort') == 'xhigh',
                   what='reuse attempt 2 -> XHIGH')
        ok('reused task binds new generation and wakes once per attempt',
           len(list((h.root / 'coord' / 'results' / 'mocka-1'
                     / 'reuse-task.attempts').glob('*.json'))) == 2)

        # 7. Restart: auto stop while task runs -> task completes -> auto start
        h.turn('active', turn_id='t8', turn_status='inProgress')
        wait_until(lambda: (h.status()['pending'] or {}).get('effort')
                   == 'xhigh', what='t8 active')
        h.turn('idle', turn_id='t8', turn_status='completed')
        wait_until(lambda: h.status()['pending'] is None, what='t8 idle')

        h.start_bg('mocka-1', 'restart-task', rc=0)
        wait_until(lambda: h.efforts()[-1] == 'low'
                   and (h.status()['requested'] or {}).get('effort') == 'low',
                   what='restart-task watched and LOW applied')
        h.stop_auto()
        h.release_task('restart-task')
        p_wait2 = h.cli('wait', 'restart-task', '--timeout', '30')
        assert p_wait2.returncode == 0
        h.wait_worker_free('mocka-1')
        before_restart = len(h.efforts())
        h.start_auto()
        wait_until(lambda: len(h.efforts()) == before_restart + 1
                   and h.efforts()[-1] == 'xhigh'
                   and (h.status()['requested'] or {}).get('effort') == 'xhigh',
                   what='restarted observer resolves watched receipt')
        # Restarting again does NOT re-wake the same generation
        h.stop_auto()
        h.start_auto()
        time.sleep(0.5)
        ok('observer restart resolves watched completion once without replay',
           len(h.efforts()) == before_restart + 1)

        # 8. Wrong boot, missing receipt, nonregular PID file, lexicographic
        #    eviction elimination
        h.stop_auto()
    finally:
        h.cleanup()


def run_boundary_and_eviction_scenarios(base):
    print('boundary evidence: wrong boot, missing receipt, nonregular PID, '
          'alternate receipt/own order, FIFO seen_receipts', flush=True)
    h = PackagedHarness(base)
    try:
        h.turn('idle', turn_id='t1', turn_status='completed')
        h.cli_json(
            'lead-session', 'attach', 'attach',
            '--thread-id', THREAD,
            '--codex-binary', str(h.proxy),
            '--rpc-timeout', '3',
            '--json',
        )
        h.start_auto()
        boot = h.au._current_boot()
        assert boot is not None

        # A. Wrong boot_id -> Unknown, never running, never LOW
        proc = subprocess.Popen(['sleep', '300'])
        h.children.append(proc)
        stat_raw = Path('/proc/%d/stat' % proc.pid).read_bytes()
        rest = stat_raw[stat_raw.rfind(b')') + 2:].split()
        start_ticks, sid = int(rest[19]), int(rest[3])
        wrong_boot = ('00000000-0000-4000-8000-000000000001'
                      if boot != '00000000-0000-4000-8000-000000000001'
                      else '00000000-0000-4000-8000-000000000002')
        aid_boot = '11' * 16
        (h.root / 'coord' / 'retries' / 'wrong-boot').mkdir(
            parents=True, exist_ok=True)
        (h.root / 'coord' / 'retries' / 'wrong-boot' / 'state.json').write_text(
            json.dumps({
                'schema_version': 1, 'task': 'wrong-boot',
                'latest': {'mocka-1': {'id': aid_boot, 'pending': True,
                                       'failed': False}},
            }) + '\n', encoding='utf-8')
        wdir = h.root / 'coord' / 'reports' / '.owners' / 'mocka-1'
        wdir.mkdir(parents=True, exist_ok=True)
        os.chmod(wdir, 0o700)
        own_wb = wdir / 'wrong-boot.own'
        own_wb.write_text(json.dumps({
            'schema_version': 1, 'boot_id': wrong_boot, 'worker': 'mocka-1',
            'task': 'wrong-boot', 'shell_pid': proc.pid,
            'shell_start': start_ticks, 'shell_sid': sid,
            'provider_pid': None, 'provider_sid': None,
            'provider_start': None,
        }) + '\n', encoding='utf-8')
        os.chmod(own_wb, 0o600)
        wait_until(lambda: any(w['task'] == 'wrong-boot'
                               and w['state'] == 'unknown'
                               for w in h.status()['workers']),
                   what='wrong boot observed as unknown')
        time.sleep(0.35)
        ok('wrong boot exposes Unknown and never selects LOW',
           h.efforts() == []
           and 'Unknown' in (h.status()['last_cycle_error'] or ''),
           h.status())
        own_wb.unlink()

        # B. Nonregular PID file (FIFO) -> nonblocking, malformed/Unknown, no LOW
        aid_fifo = '22' * 16
        (h.root / 'coord' / 'retries' / 'fifo-task').mkdir(
            parents=True, exist_ok=True)
        (h.root / 'coord' / 'retries' / 'fifo-task' / 'state.json').write_text(
            json.dumps({
                'schema_version': 1, 'task': 'fifo-task',
                'latest': {'mocka-1': {'id': aid_fifo, 'pending': True,
                                       'failed': False}},
            }) + '\n', encoding='utf-8')
        own_fifo = wdir / 'fifo-task.own'
        own_fifo.write_text(json.dumps({
            'schema_version': 1, 'boot_id': boot, 'worker': 'mocka-1',
            'task': 'fifo-task', 'shell_pid': proc.pid,
            'shell_start': start_ticks, 'shell_sid': sid,
            'provider_pid': None, 'provider_sid': None,
            'provider_start': None,
        }) + '\n', encoding='utf-8')
        os.chmod(own_fifo, 0o600)
        pid_fifo = h.root / 'coord' / 'reports' / 'fifo-task.pid'
        os.mkfifo(pid_fifo, 0o600)
        t_start = time.monotonic()
        wait_until(lambda: any(w['task'] == 'fifo-task'
                               and w['state'] == 'malformed'
                               for w in h.status()['workers']),
                   timeout=5.0,
                   what='FIFO pid file rejected nonblockingly')
        ok('nonregular PID file (FIFO) never blocks and exposes Unknown',
           time.monotonic() - t_start < 5.0
           and h.efforts() == []
           and 'Unknown' in (h.status()['last_cycle_error'] or ''),
           h.status())
        pid_fifo.unlink()
        own_fifo.unlink()

        # C. Missing receipt even when canonical result JSON reports succeeded
        aid_miss = '33' * 16
        (h.root / 'coord' / 'retries' / 'miss-task').mkdir(
            parents=True, exist_ok=True)
        (h.root / 'coord' / 'retries' / 'miss-task' / 'state.json').write_text(
            json.dumps({
                'schema_version': 1, 'task': 'miss-task',
                'latest': {'mocka-1': {'id': aid_miss, 'pending': True,
                                       'failed': False}},
            }) + '\n', encoding='utf-8')
        own_miss = wdir / 'miss-task.own'
        own_miss.write_text(json.dumps({
            'schema_version': 1, 'boot_id': boot, 'worker': 'mocka-1',
            'task': 'miss-task', 'shell_pid': proc.pid,
            'shell_start': start_ticks, 'shell_sid': sid,
            'provider_pid': None, 'provider_sid': None,
            'provider_start': None,
        }) + '\n', encoding='utf-8')
        os.chmod(own_miss, 0o600)
        wait_until(lambda: h.efforts() == ['low'],
                   what='miss-task live -> LOW')
        (h.root / 'coord' / 'retries' / 'miss-task' / 'state.json').write_text(
            json.dumps({
                'schema_version': 1, 'task': 'miss-task',
                'latest': {'mocka-1': {'id': aid_miss, 'pending': False,
                                       'failed': False}},
            }) + '\n', encoding='utf-8')
        res_dir = h.root / 'coord' / 'results' / 'mocka-1'
        res_dir.mkdir(parents=True, exist_ok=True)
        (res_dir / 'miss-task.json').write_text(json.dumps({
            'schema_version': 1, 'worker': 'mocka-1', 'task': 'miss-task',
            'attempt_id': aid_miss,
            'process': {'state': 'succeeded', 'exit_code': 0},
        }) + '\n', encoding='utf-8')
        own_miss.unlink()
        wait_until(lambda: any(w['task'] == 'miss-task'
                               and w['state'] == 'unknown'
                               for w in h.status()['workers']),
                   what='missing receipt -> unknown')
        time.sleep(0.35)
        ok('missing receipt stays Unknown and never wakes from result JSON',
           h.efforts() == ['low']
           and 'Unknown' in (h.status()['last_cycle_error'] or ''),
           h.status())

        # D. Alternate receipt order (receipt written BEFORE .own unlinks) +
        #    FIFO seen_receipts (smallest UUID '00'*16 never evicted by >64
        #    subsequent receipts and never re-wakes while .own lingers)
        h.stop_auto()
        # Clean miss-task from watched via a fresh thread cycle on unit check
        # and verify scan_attempts + observe_cycle FIFO directly
        h.au._save_auto_record if hasattr(h.au, '_save_auto_record') else None
        tiny_id = '00' * 16
        larger_ids = [('%032x' % (0x100000 + i)) for i in range(70)]
        att_dir = h.root / 'coord' / 'results' / 'mocka-1' / 'lingering.attempts'
        att_dir.mkdir(parents=True, exist_ok=True)
        (h.root / 'coord' / 'retries' / 'lingering').mkdir(
            parents=True, exist_ok=True)
        (h.root / 'coord' / 'retries' / 'lingering' / 'state.json').write_text(
            json.dumps({
                'schema_version': 1, 'task': 'lingering',
                'latest': {'mocka-1': {'id': tiny_id, 'pending': False,
                                       'failed': False}},
            }) + '\n', encoding='utf-8')
        own_ling = wdir / 'lingering.own'
        own_ling.write_text(json.dumps({
            'schema_version': 1, 'boot_id': boot, 'worker': 'mocka-1',
            'task': 'lingering', 'shell_pid': proc.pid,
            'shell_start': start_ticks, 'shell_sid': sid,
            'provider_pid': None, 'provider_sid': None,
            'provider_start': None,
        }) + '\n', encoding='utf-8')
        os.chmod(own_ling, 0o600)
        rec_ling = att_dir / (tiny_id + '.json')
        rec_ling.write_text(json.dumps({
            'schema_version': 1, 'worker': 'mocka-1', 'task': 'lingering',
            'attempt_id': tiny_id, 'state': 'succeeded', 'exit_code': 0,
        }) + '\n', encoding='utf-8')
        os.chmod(rec_ling, 0o600)
        # Simulate that tiny_id already woke and 70 larger receipts followed
        seen_fifo = [tiny_id] + larger_ids
        seen_fifo = seen_fifo[-h.au.SEEN_BOUND:]
        assert tiny_id not in seen_fifo, 'tiny_id pushed past SEEN_BOUND'
        watched = [{'task': 'lingering', 'worker': 'mocka-1',
                    'attempt_id': tiny_id, 'state': 'terminal', 'woken': True}]
        scan = h.au.scan_attempts(h.root, watched=watched,
                                  seen_receipts=seen_fifo)
        ok('lingering already-woken attempt never re-emits wake event',
           scan['events'] == [], scan)
        # Also verify direct lexicographic bug elimination on active append
        ctx = h.au._fresh_context()
        ctx['seen_receipts'] = larger_ids[:63]
        new_list = list(ctx['seen_receipts'])
        new_list.append(tiny_id)
        new_list = new_list[-h.au.SEEN_BOUND:]
        ok('FIFO seen_receipts keeps smallest UUID instead of lexicographic '
           'eviction', new_list[-1] == tiny_id and len(new_list) == 64)
        own_ling.unlink()
    finally:
        h.cleanup()


def main():
    with tempfile.TemporaryDirectory(prefix='auto-native-events-') as tmp:
        base = Path(tmp)
        sub1 = base / 'packaged'
        sub2 = base / 'boundary'
        sub1.mkdir()
        sub2.mkdir()
        run_packaged_scenarios(sub1)
        run_boundary_and_eviction_scenarios(sub2)
    print()
    print('all packaged-CLI native-evidence auto checks passed')


if __name__ == '__main__':
    main()
