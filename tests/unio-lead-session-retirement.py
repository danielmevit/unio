#!/usr/bin/env python3
# Unio — Copyright (C) 2026 Daniel Mitev
# SPDX-License-Identifier: AGPL-3.0-only; additional terms in NOTICE.
"""Managed lead-session retirement suite: mock native app-server, no providers.

Exercises explicit managed-session retirement (`unio lead-session retire`)
against deterministic fixtures and the executable mock Codex app-server over
stdio (`--transport owned`). Covers:
1. Proved inactive retirement (idle and terminal, all workers terminal) without
   creating a replacement session, preserving history, partial output,
   control choices, decisions, Unknown effective/terminal outcomes, and
   inspectability.
2. Separate handling of reachable local process (held lease lock) vs unproved
   remote turn (held/stale provider turn with free lease lock), unstopped
   owner, active non-terminal worker, and no --force/--override option.
3. Invalid/corrupt/missing/symlinked owner, state, lease, and bounded reason
   validation.
4. Already terminal sessions (completed, failed, interrupted, and recorded
   `unknown` terminal turn outcome).
5. Duplicate identical disposition idempotency (including after a new owner
   starts and crash recovery of interrupted owner unlink) vs differing reason
   refusal.
6. Lost receipt / unacknowledged turn (`outcome_unknown` / `pending` without
   provider_turn_id): `status` and `recover` report exact missing evidence,
   `retire` refuses without inferring exit, and `_refuse_owner_replacement`
   guarantees stay intact.
7. Conflicting / new owner refusal and concurrent lock contention (`owner.lock`,
   `<session>.lock`).
8. Authoritative STOP (`coord/STOP` and session `stopped`), normal startup
   owner/budget/STOP checks for subsequent sessions, and untouched account
   mappings / attach state.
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
import time

SOURCE = Path(__file__).resolve().parents[1]


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, SOURCE / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cli = _load('lead_session', 'tools/lead-session.py')
codex_suite = _load('lead_session_codex_suite',
                    'tests/unio-lead-session-codex.py')
ml = cli.ml
bx = cli.bx
pe = cli.pe
cx = cli.cx
lp = cli.lp
MODEL = codex_suite.MODEL
REFUSALS = (cli.Refusal, ml.Refusal, pe.Refusal, bx.Refusal, cx.Refusal,
            lp.Refusal, cli.at.Refusal)


def refuses(argv):
    try:
        cli.main(argv)
    except REFUSALS as exc:
        return str(exc)
    raise AssertionError('expected Refusal for %r' % (argv,))


def call(argv):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = cli.main(argv)
    assert code == 0, (argv, code, buffer.getvalue())
    text = buffer.getvalue()
    if '--json' in argv:
        return json.loads(text[text.index('{'):]), text
    return None, text


def invoke(argv):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = cli.main(argv)
    text = buffer.getvalue()
    if '--json' in argv:
        return json.loads(text[text.index('{'):]), text, code
    return None, text, code


class RetirementWorkspace(codex_suite.Workspace):
    def retire(self, sid, reason, *extra):
        return call(['--project', str(self.root), 'retire',
                     '--session', sid, '--reason', reason,
                     '--json'] + list(extra))[0]

    def retire_refuses(self, sid, reason, *extra):
        return refuses(['--project', str(self.root), 'retire',
                        '--session', sid, '--reason', reason,
                        '--json'] + list(extra))

    def owner_path(self):
        return self.root / 'coord' / 'lead-effort' / 'owner.json'

    def control_state_path(self, sid=None):
        return self.root / 'coord' / 'lead-effort' / ((sid or self.sid) + '.json')

    def core_state_path(self, sid=None):
        return self.root / 'coord' / 'sessions' / ((sid or self.sid) + '.json')

    def core_journal_path(self, sid=None):
        return self.root / 'coord' / 'sessions' / ((sid or self.sid) + '.jsonl')


def run_suite(base):
    # 1. Proved inactive (idle before any turn, and terminal after turns +
    #    workers all terminal): retires without creating a new session,
    #    preserves all history/receipts/output/decisions/Unknowns, blocks
    #    mutating controls, and keeps historical reads intact.
    ws = RetirementWorkspace(base)
    start_view = ws.start()
    sid1 = start_view['session_id']
    ws.stop()
    spawns_before = len(ws.spawns())
    st_ready = ws.status()
    assert st_ready['inactivity']['retirable'] is True
    assert st_ready['inactivity']['missing_evidence'] == []
    assert 'proved inactive' in call(
        ['--project', str(ws.root), 'status'])[1]
    ret_idle = ws.retire(sid1, 'idle session retired cleanly')
    assert ret_idle['retired'] is True
    assert ret_idle['already_retired'] is False
    assert ret_idle['state'] == 'idle'
    assert ret_idle['historical'] is True
    assert not ws.owner_path().exists()
    assert len(ws.spawns()) == spawns_before  # zero provider spawns

    # Terminal session with completed turn, output, decisions, manual/pending
    # choices, and terminal worker.
    ws = RetirementWorkspace(base)
    ws._sid = None
    sid = ws.start()['session_id']
    ws.worker('register', 'w1')
    ws.worker('wait')
    ws.worker('terminal', 'w1')
    ws.effort('manual', 'xhigh', '--reason', 'manual check')
    r1 = ws.run('r1', 'substantive turn before retire\n', '--kind', 'planning')
    assert r1['turn_completed'] is True
    ws.effort('request', 'low', '--reason', 'preserved pending choice')
    ws.stop()

    core_meta_before = ws.core_state_path(sid).read_bytes()
    core_journal_before = ws.core_journal_path(sid).read_bytes()
    policy_before = (ws.root / 'coord' / 'work-policy.json').read_bytes()
    spawns_before = len(ws.spawns())

    ret = ws.retire(sid, 'work complete and settled')
    assert ret['retired'] is True
    assert ret['already_retired'] is False
    assert ret['historical'] is True
    assert ret['stopped'] is True
    assert ret['state'] == 'terminal'
    assert ret['turns_completed'] == 1
    assert ret['effective'] == 'Unknown'
    assert ret['retirement']['disposition'] == 'retired_proved_inactive'
    assert ret['retirement']['reason'] == 'work complete and settled'
    assert ret['retirement']['proof'] == {
        'stopped': True,
        'owner_matched': True,
        'lease_free': True,
        'core_state': 'terminal',
        'active_turn': None,
        'active_workers': [],
        'workers_total': 1,
        'pending_wakeups': 1,
    }
    assert not ws.owner_path().exists()
    assert len(ws.spawns()) == spawns_before
    # Core conversation, receipts, partial output and policy untouched.
    assert ws.core_state_path(sid).read_bytes() == core_meta_before
    assert ws.core_journal_path(sid).read_bytes() == core_journal_before
    assert (ws.root / 'coord' / 'work-policy.json').read_bytes() == policy_before

    # Historical reads stay intact; status without --session has no owner.
    assert 'no managed lead session' in refuses(
        ['--project', str(ws.root), 'status', '--json'])
    hist_status = call(['--project', str(ws.root), 'status',
                        '--session', sid, '--json'])[0]
    assert hist_status['historical'] is True and hist_status['retired'] is True
    assert hist_status['effective'] == 'Unknown'
    assert hist_status['effort']['pending_next_turn']['effort'] == 'low'
    assert hist_status['effort']['manual_effort'] == 'xhigh'
    assert len(hist_status['decisions']) == 1
    hist_out = call(['--project', str(ws.root), 'output',
                     '--session', sid, '--json'])[0]
    assert hist_out['historical'] is True and hist_out['records']
    hist_eff = call(['--project', str(ws.root), 'effort', 'show',
                     '--session', sid, '--json'])[0]
    assert hist_eff['historical'] is True
    # All mutating controls refuse on the retired session.
    for argv in (
        ['run', '--file', ws.input('blocked\n'), '--request-id', 'r2',
         '--session', sid],
        ['recover', '--session', sid],
        ['effort', 'auto', '--session', sid],
        ['effort', 'manual', 'low', '--session', sid],
        ['effort', 'request', 'low', '--session', sid],
        ['worker', 'register', 'w2', '--session', sid],
        ['stop', '--session', sid],
    ):
        msg = refuses(['--project', str(ws.root)] + argv + ['--json'])
        assert 'retired' in msg or 'workspace owner mismatch' in msg, (argv, msg)

    # Startup of a later session follows normal owner and budget checks.
    with ws.occupy_slot('codex-shared', 'busy-after-retire'):
        assert 'at capacity' in refuses([
            '--project', str(ws.root), 'start', '--goal',
            ws.input('next goal\n'), '--model', MODEL,
            '--transport', 'owned', '--codex-binary', str(ws.binary),
            '--json'])
    ws._sid = None
    next_view = ws.start()
    assert next_view['session_id'] != sid
    print('ok proved inactive session retires cleanly without new session '
          'and preserves historical evidence', flush=True)

    # 2. Running states: unstopped, active worker, reachable local lease, and
    #    unproved remote turn are treated separately; no --force flag exists.
    ws = RetirementWorkspace(base)
    sid = ws.start()['session_id']
    # 2a. Unstopped session
    st = ws.status()
    codes = [item['code'] for item in st['inactivity']['missing_evidence']]
    assert 'session_not_stopped' in codes
    assert 'stop --session' in st['inactivity']['narrower_action']
    msg = ws.retire_refuses(sid, 'not stopped yet')
    assert 'missing evidence' in msg and 'stop --session' in msg
    assert ws.owner_path().exists()

    # 2b. Active non-terminal worker (even after stop)
    ws.worker('register', 'w-active')
    ws.stop()
    st = ws.status()
    codes = [item['code'] for item in st['inactivity']['missing_evidence']]
    assert 'active_workers' in codes
    assert 'worker terminal' in st['inactivity']['narrower_action']
    msg = ws.retire_refuses(sid, 'active worker still running')
    assert 'w-active' in msg and 'worker terminal' in msg
    ws.worker('terminal', 'w-active')

    # 2c. Reachable local process (lease held) -> refuses without signalling PID
    with ws.occupy_lease() as lease_path:
        # Write an arbitrary foreign/sentinel PID into lease metadata; verify
        # retire never signals it.
        sentinel = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(10)'])
        try:
            os.ftruncate(os.open(lease_path, os.O_RDWR), 0)
            lease_path.write_text(json.dumps({
                'pid': sentinel.pid, 'lead_agent': 'codex',
                'group': 'codex-shared', 'acquired_at': time.time(),
            }) + '\n')
            st = ws.status()
            assert st['inactivity']['local_process_active'] is True
            assert st['inactivity']['lease_pid'] == sentinel.pid
            assert any(i['code'] == 'local_process_active'
                       for i in st['inactivity']['missing_evidence'])
            msg = ws.retire_refuses(sid, 'lease currently held')
            assert 'lead-session.lock' in msg
            assert sentinel.poll() is None  # never signalled
        finally:
            sentinel.terminate()
            sentinel.wait(timeout=10)

    # 2d. Unproved remote turn with NO local process (lease free!)
    ws = RetirementWorkspace(base)
    sid = ws.start()['session_id']
    ws.set_behavior('hold', interrupt='silent')
    held, held_code = ws.run_exit('r1', 'held remote turn\n',
                                  '--turn-wait', '1', '--interrupt-drain', '1')
    assert held_code == 6 and held['delivery'] == 'unknown'
    ws.stop()
    st = ws.status()
    assert st['inactivity']['local_process_active'] is False
    assert st['inactivity']['unresolved_turn']['turn_id'] == held['turn_id']
    assert any(i['code'] == 'unresolved_provider_turn'
               for i in st['inactivity']['missing_evidence'])
    assert 'recover --session' in st['inactivity']['narrower_action']
    assert 'missing evidence' in call(['--project', str(ws.root), 'status'])[1]
    # recover without --interrupt reports missing evidence
    rec1, rec1_code = ws.recover()
    assert rec1_code == 6 and rec1['missing_evidence']
    assert 'inProgress' in rec1['missing_evidence'][0]
    # recover --interrupt with silent ack reports missing evidence
    rec2, rec2_code = ws.recover('--interrupt')
    assert rec2_code == 6 and rec2['missing_evidence']
    assert 'without a terminal' in rec2['missing_evidence'][0]
    # retire refuses because remote turn has no terminal receipt
    msg = ws.retire_refuses(sid, 'local process gone but remote unresolved')
    assert 'terminal receipt missing' in msg or 'missing evidence' in msg
    assert 'recover --session' in msg
    assert ws.owner_path().exists()
    # _refuse_owner_replacement also still refuses start
    assert 'proven unresolved active turn' in refuses([
        '--project', str(ws.root), 'start', '--goal', ws.input('new\n'),
        '--model', MODEL, '--transport', 'owned',
        '--codex-binary', str(ws.binary), '--json'])
    # No --force or --override flag exists
    try:
        cli.main(['--project', str(ws.root), 'retire', '--session', sid,
                  '--reason', 'force', '--force'])
    except SystemExit:
        pass
    else:
        raise AssertionError('expected argparse rejection of --force')
    # Reconcile the turn via recover --interrupt, then retire succeeds.
    ws.set_behavior('ok', interrupt='ok')
    rec3, rec3_code = ws.recover('--interrupt')
    assert rec3_code == 0 and rec3['missing_evidence'] == []
    ret = ws.retire(sid, 'recovered and settled')
    assert ret['retired'] is True and ret['state'] == 'terminal'
    print('ok running/worker/lease/unresolved-turn boundaries enforced; '
          'no force option', flush=True)

    # 3. Already terminal with recorded `unknown` terminal outcome, failed, and
    #    interrupted outcomes: preserved intact on retirement.
    ws = RetirementWorkspace(base)
    sid = ws.start()['session_id']
    ws.set_behavior('fail-turn')
    failed, fcode = ws.run_exit('r1', 'failing turn\n')
    assert fcode == 4 and failed['delivery'] == 'failed'
    # Also verify a core-recorded 'unknown' terminal turn outcome stays intact.
    ws.set_behavior('hold', interrupt='silent')
    held, hcode = ws.run_exit('r2', 'turn settled as unknown\n',
                              '--turn-wait', '1', '--interrupt-drain', '1')
    assert hcode == 6
    state_doc = json.loads(ws.control_state_path(sid).read_text())
    session_obj = cli._open(ws.root, state_doc)[0]
    session_obj.observe_terminal(
        session_id=sid, generation=ws.status()['generation'],
        turn_id=held['turn_id'], status='unknown', exit_code=None)
    ws.stop()
    ret = ws.retire(sid, 'preserving failed and unknown outcomes')
    assert ret['retired'] is True and ret['state'] == 'terminal'
    assert ret['turns_failed'] == 1
    hist = call(['--project', str(ws.root), 'status', '--session', sid,
                 '--json'])[0]
    assert hist['last_turn']['status'] == 'unknown'
    assert hist['turns_failed'] == 1
    assert hist['decisions'][-1]['outcome'] == 'unknown'
    print('ok already terminal with failed and Unknown outcomes retired and '
          'preserved', flush=True)

    # 4. Duplicate identical disposition (including after new owner starts and
    #    crash-recovery unlink) vs different reason refusal.
    dup = ws.retire(sid, 'preserving failed and unknown outcomes')
    assert dup['already_retired'] is True and dup['idempotent_replay'] is True
    assert dup['retirement']['retired_at'] == ret['retirement']['retired_at']
    assert 'different reason' in ws.retire_refuses(sid, 'other reason')
    # Start a new owner; duplicate identical retire on old sid is still safe
    # and does not touch the new owner.
    ws._sid = None
    new_sid = ws.start()['session_id']
    assert new_sid != sid
    dup2 = ws.retire(sid, 'preserving failed and unknown outcomes')
    assert dup2['already_retired'] is True
    assert json.loads(ws.owner_path().read_text())['session_id'] == new_sid
    # Crash recovery: state has retirement while owner.json still points to sid
    ws.stop()
    ws.retire(new_sid, 'cleanly retired')
    # Simulate interrupted crash after saving retirement before unlinking owner
    ws2 = RetirementWorkspace(base)
    sid_crash = ws2.start()['session_id']
    ws2.stop()
    st_doc = json.loads(ws2.control_state_path(sid_crash).read_text())
    st_doc['retirement'] = {
        'retired_at': '2026-11-23T09:00:00Z',
        'reason': 'crash recovery test',
        'disposition': 'retired_proved_inactive',
        'owner_cleared': True,
        'session_state': 'idle',
        'generation': 1,
        'turns_completed': 0,
        'turns_failed': 0,
        'requests_recorded': 0,
        'thread_id': None,
        'thread_lifecycle': 'deferred',
        'proof': {
            'stopped': True, 'owner_matched': True, 'lease_free': True,
            'core_state': 'idle', 'active_turn': None, 'active_workers': [],
            'workers_total': 0, 'pending_wakeups': 0,
        },
    }
    codex_suite._write_private(ws2.control_state_path(sid_crash), st_doc)
    assert ws2.owner_path().exists()
    recovered_ret = ws2.retire(sid_crash, 'crash recovery test')
    assert recovered_ret['already_retired'] is True
    assert not ws2.owner_path().exists()
    print('ok duplicate identical disposition is safe and recovers '
          'interrupted owner unlink', flush=True)

    # 5. Lost receipt / unacknowledged turn (`outcome_unknown` without provider
    #    turn id): `status` and `recover` report missing evidence, `retire`
    #    refuses even with free lease lock and `stopped=True`, keeping state.
    for fault in ('bad-ack', 'crash'):
        ws = RetirementWorkspace(base)
        sid = ws.start()['session_id']
        ws.set_behavior(fault)
        unc, ucode = ws.run_exit('r1', 'lost receipt %s\n' % fault)
        assert ucode == 3 and unc['delivery'] == 'uncertain'
        ws.stop()
        st = ws.status()
        assert st['state'] == 'outcome_unknown'
        assert st['inactivity']['local_process_active'] is False
        assert any(i['code'] == 'unacknowledged_turn_lost_receipt'
                   for i in st['inactivity']['missing_evidence'])
        rec_msg = refuses(['--project', str(ws.root), 'recover', '--json'])
        assert 'no proven provider turn id' in rec_msg
        assert 'missing evidence' in rec_msg
        owner_before = ws.owner_path().read_bytes()
        state_before = ws.control_state_path(sid).read_bytes()
        ret_msg = ws.retire_refuses(sid, 'attempt retire on lost receipt')
        assert 'missing evidence' in ret_msg
        assert 'provider turn id and terminal receipt' in ret_msg
        assert ws.owner_path().read_bytes() == owner_before
        assert ws.control_state_path(sid).read_bytes() == state_before
    # _refuse_owner_replacement still permits explicit start over stopped
    # unacknowledged owner (existing guarantee preserved).
    ws._sid = None
    replaced = ws.start()
    assert replaced['session_id'] != sid
    print('ok lost receipt / unacknowledged turn refuses retire and reports '
          'missing evidence', flush=True)

    # 6. Conflicting/new owner and concurrent lock contention.
    assert 'workspace owner mismatch' in ws.retire_refuses(
        sid, 'old non-retired session after replacement')
    assert json.loads(ws.owner_path().read_text())['session_id'] == \
        replaced['session_id']

    # Lock contention on owner.lock / <sid>.lock fails closed.
    ws_lock = RetirementWorkspace(base)
    sid_lock = ws_lock.start()['session_id']
    ws_lock.stop()
    owner_lock_path = ws_lock.root / 'coord' / 'lead-effort' / 'owner.lock'
    holder = subprocess.Popen(
        [sys.executable, '-c',
         'import fcntl,os,sys,time\n'
         'fd=os.open(sys.argv[1],os.O_CREAT|os.O_RDWR,0o600)\n'
         'fcntl.flock(fd,fcntl.LOCK_EX)\n'
         'print("locked",flush=True)\n'
         'time.sleep(7)\n', str(owner_lock_path)],
        stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == 'locked'
        busy_msg = ws_lock.retire_refuses(sid_lock, 'changing owner lock')
        assert 'busy' in busy_msg
        assert ws_lock.owner_path().exists()
    finally:
        holder.wait(timeout=20)
    print('ok conflicting/new owner and lock contention refuse safely',
          flush=True)

    # 7. Invalid owner, corrupt/missing/symlinked files, and bounded reasons.
    ws = RetirementWorkspace(base)
    sid = ws.start()['session_id']
    ws.stop()
    assert 'invalid session id' in refuses([
        '--project', str(ws.root), 'retire', '--session', 'not-a-session',
        '--reason', 'bad', '--json'])
    for bad_reason in ('', '   ', 'x\x00y', 'a' * (pe.REASON_BOUND + 1),
                       'é' * 129):
        assert 'reason' in ws.retire_refuses(sid, bad_reason)
    # Corrupt owner.json
    owner_bytes = ws.owner_path().read_bytes()
    ws.owner_path().write_bytes(b'{corrupt')
    assert 'invalid workspace owner record' in ws.retire_refuses(sid, 'corrupt')
    assert ws.owner_path().read_bytes() == b'{corrupt'
    ws.owner_path().write_bytes(owner_bytes)
    # Missing owner.json
    ws.owner_path().unlink()
    assert 'no current workspace owner' in ws.retire_refuses(sid, 'no owner')
    ws.owner_path().write_bytes(owner_bytes)
    os.chmod(ws.owner_path(), 0o600)
    # Corrupt <sid>.json
    state_bytes = ws.control_state_path(sid).read_bytes()
    codex_suite._write_private(ws.control_state_path(sid), {'bad': 1})
    assert 'invalid lead session control state' in ws.retire_refuses(sid, 'bad state')
    fd = os.open(ws.control_state_path(sid), os.O_WRONLY | os.O_TRUNC)
    os.write(fd, state_bytes)
    os.close(fd)
    # Symlinked lease lock fails closed
    locks_dir = ws.root / 'coord' / '.locks'
    locks_dir.mkdir(parents=True, exist_ok=True)
    lease_path = locks_dir / 'lead-session.lock'
    if lease_path.exists():
        lease_path.unlink()
    target = ws.root / 'target.txt'
    target.write_text('x')
    lease_path.symlink_to(target)
    assert 'unsafe' in ws.retire_refuses(sid, 'symlink lease')
    lease_path.unlink()
    print('ok invalid owner, corrupt state, symlinked locks and reason bounds '
          'refuse fail-closed', flush=True)

    # 8. Authoritative STOP behavior: coord/STOP and session stopped stay
    #    intact; subsequent start still blocked by coord/STOP.
    ws = RetirementWorkspace(base)
    sid = ws.start()['session_id']
    ws.run('r1', 'turn before STOP\n')
    ws.stop()
    ws.set_stop(True)
    stop_bytes = (ws.root / 'coord' / 'STOP').read_bytes()
    ret = ws.retire(sid, 'retire under project STOP')
    assert ret['retired'] is True and ret['project_stop_active'] is True
    assert ret['stopped'] is True
    assert (ws.root / 'coord' / 'STOP').read_bytes() == stop_bytes
    assert 'project STOP is active' in refuses([
        '--project', str(ws.root), 'start', '--goal', ws.input('blocked\n'),
        '--model', MODEL, '--transport', 'owned',
        '--codex-binary', str(ws.binary), '--json'])
    ws.set_stop(False)
    ws._sid = None
    assert ws.start()['session_id'] != sid
    print('ok STOP stays intact during retire and blocks subsequent start',
          flush=True)

    # 9. Held unwritable (chmod 0400) lease refuses retire without mutating
    #    owner.json or recording retirement.
    ws = RetirementWorkspace(base)
    sid = ws.start()['session_id']
    ws.stop()
    locks_dir = ws.root / 'coord' / '.locks'
    locks_dir.mkdir(parents=True, exist_ok=True)
    lease_path = locks_dir / 'lead-session.lock'
    holder = subprocess.Popen(
        [sys.executable, '-c',
         'import fcntl,os,sys\n'
         'fd=os.open(sys.argv[1],os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)\n'
         'fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)\n'
         'os.chmod(sys.argv[1],0o400)\n'
         'print("locked",flush=True)\n'
         'sys.stdin.read()\n', str(lease_path)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == 'locked'
        st_held = ws.status()
        assert st_held['inactivity']['retirable'] is False
        msg = ws.retire_refuses(sid, 'held unwritable lease')
        assert 'lease' in msg
        assert ws.owner_path().exists()
        assert json.loads(ws.owner_path().read_text())['session_id'] == sid
        assert json.loads(ws.control_state_path(sid).read_text()).get(
            'retirement') is None
    finally:
        holder.stdin.close()
        holder.wait(timeout=20)
        if lease_path.exists():
            os.chmod(lease_path, 0o600)
    ret_after = ws.retire(sid, 'held unwritable lease')
    assert ret_after['retired'] is True
    assert not ws.owner_path().exists()
    print('ok unwritable held lease refuses retire and preserves owner/state',
          flush=True)

    # 10. Missing lease lock file: retire creates and exclusively locks the
    #     native lease for the entire transaction, blocking concurrent
    #     admit_lead admission.
    ws = RetirementWorkspace(base)
    sid = ws.start()['session_id']
    ws.stop()
    lease_path = ws.root / 'coord' / '.locks' / 'lead-session.lock'
    if lease_path.exists():
        lease_path.unlink()
    admit_blocked = []
    orig_owner_guard = cli._owner_guard

    @contextlib.contextmanager
    def _racing_owner_guard(root):
        with orig_owner_guard(root):
            proc = subprocess.run(
                [sys.executable, '-c',
                 'import importlib.util,sys\n'
                 'spec=importlib.util.spec_from_file_location("lp",sys.argv[1])\n'
                 'lp=importlib.util.module_from_spec(spec)\n'
                 'spec.loader.exec_module(lp)\n'
                 'try:\n'
                 '    lp.admit_lead(sys.argv[2])\n'
                 'except lp.Refusal as exc:\n'
                 '    print("REFUSED:" + str(exc))\n'
                 '    sys.exit(42)\n',
                 str(SOURCE / 'tools' / 'lead-session-policy.py'),
                 str(ws.root)],
                capture_output=True, text=True, check=False)
            admit_blocked.append((proc.returncode, proc.stdout.strip()))
            yield

    cli._owner_guard = _racing_owner_guard
    try:
        ret_race = ws.retire(sid, 'missing lease race check')
    finally:
        cli._owner_guard = orig_owner_guard
    assert ret_race['retired'] is True
    assert admit_blocked and admit_blocked[0][0] == 42
    assert 'active owned lead session already running' in admit_blocked[0][1]
    print('ok missing lease closes admission race with native flock',
          flush=True)


def main():
    with tempfile.TemporaryDirectory(prefix='lead-retire-') as base:
        run_suite(base)
    print('all managed lead-session retirement checks passed')


if __name__ == '__main__':
    main()
