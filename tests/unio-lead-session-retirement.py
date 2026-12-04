#!/usr/bin/env python3
# Unio — Copyright (C) 2026 damt.xyz and contributors
# SPDX-License-Identifier: Apache-2.0; see LICENSE and NOTICE.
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
   refusal. The persisted `owner_cleared` field is a precise bool: True
   (legacy) and False (interrupted) stay valid and behave as saved, while the
   JSON integers 0 and 1 are refused.
6. Lost receipt / unacknowledged turn (`outcome_unknown` / `pending` without
   provider_turn_id): `status` and `recover` report exact missing evidence,
   `retire` refuses without inferring exit, and `_refuse_owner_replacement`
   guarantees stay intact.
7. Conflicting / new owner refusal and concurrent lock contention (`owner.lock`,
   `<session>.lock`).
8. Authoritative STOP (`coord/STOP` and session `stopped`), normal startup
   owner/budget/STOP checks for subsequent sessions, and untouched account
   mappings / attach state.
9. Truthful partial owner clearance: an exact owner-file unlink refusal is
   recorded with `owner_cleared=false` while the original owner reservation
   and failure are kept (status stays retired-but-not-historical), an
   identical retry clears exactly the old owner, a newer owner is never
   touched, and a directory-sync failure after the unlink (durability
   Unknown) never claims a durable owner clearance.
"""
import contextlib
import errno
import fcntl
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import stat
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
    # Owned retirement fixture: a persisted retirement record written straight
    # into the private control state, exactly like a crash between the
    # storage operations leaves it.
    def inject_retirement(ws_, sid_, cleared, reason='crash recovery test'):
        st_doc = json.loads(ws_.control_state_path(sid_).read_text())
        st_doc['retirement'] = {
            'retired_at': '2026-11-23T09:00:00Z',
            'reason': reason,
            'disposition': 'retired_proved_inactive',
            'owner_cleared': cleared,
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
        codex_suite._write_private(ws_.control_state_path(sid_), st_doc)

    # Simulate interrupted crash after saving retirement before unlinking owner
    ws2 = RetirementWorkspace(base)
    sid_crash = ws2.start()['session_id']
    ws2.stop()
    inject_retirement(ws2, sid_crash, True)
    assert ws2.owner_path().exists()
    recovered_ret = ws2.retire(sid_crash, 'crash recovery test')
    assert recovered_ret['already_retired'] is True
    assert not ws2.owner_path().exists()
    print('ok duplicate identical disposition is safe and recovers '
          'interrupted owner unlink', flush=True)

    # 4b. `owner_cleared` must be type bool: the JSON integers 0 and 1 (which
    #     compare equal to False and True) refuse, while True (legacy) and
    #     False (interrupted) records stay valid and behave as saved.
    ws_bool = RetirementWorkspace(base)
    sid_bool = ws_bool.start()['session_id']
    ws_bool.stop()
    for bad_cleared in (0, 1):
        inject_retirement(ws_bool, sid_bool, bad_cleared,
                          'owner-clear bool fixture')
        corrupt_bytes = ws_bool.control_state_path(sid_bool).read_bytes()
        msg = refuses(['--project', str(ws_bool.root), 'status',
                       '--session', sid_bool, '--json'])
        assert 'invalid lead session retirement record' in msg, bad_cleared
        msg = ws_bool.retire_refuses(sid_bool, 'owner-clear bool fixture')
        assert 'invalid lead session retirement record' in msg, bad_cleared
        # A refused record is never rewritten and the owner is kept.
        assert ws_bool.control_state_path(sid_bool).read_bytes() == corrupt_bytes
        assert ws_bool.owner_path().exists()
    # Interrupted (False) record: valid and truthful, and an identical retry
    # reconciles exactly the still-present owner, as saved.
    inject_retirement(ws_bool, sid_bool, False, 'owner-clear bool fixture')
    st_bool = call(['--project', str(ws_bool.root), 'status', '--session',
                    sid_bool, '--json'])[0]
    assert st_bool['retired'] is True and st_bool['historical'] is False
    assert st_bool['retirement']['owner_cleared'] is False
    ret_bool = ws_bool.retire(sid_bool, 'owner-clear bool fixture')
    assert ret_bool['already_retired'] is True
    assert ret_bool['retirement']['owner_cleared'] is True
    assert not ws_bool.owner_path().exists()
    # Legacy (True) record with the owner still present: stays readable and an
    # identical retry clears exactly the old owner, as saved.
    ws_leg = RetirementWorkspace(base)
    sid_leg = ws_leg.start()['session_id']
    ws_leg.stop()
    inject_retirement(ws_leg, sid_leg, True, 'owner-clear bool fixture')
    st_leg = call(['--project', str(ws_leg.root), 'status', '--session',
                   sid_leg, '--json'])[0]
    assert st_leg['retired'] is True and st_leg['historical'] is False
    assert st_leg['retirement']['owner_cleared'] is True
    ret_leg = ws_leg.retire(sid_leg, 'owner-clear bool fixture')
    assert ret_leg['already_retired'] is True
    assert ret_leg['retirement']['owner_cleared'] is True
    assert not ws_leg.owner_path().exists()
    print('ok owner_cleared is a precise bool: True and False stay valid '
          '(legacy and interrupted behave as saved), 0 and 1 refuse',
          flush=True)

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

    # 11. Exact owner-file unlink refusal BEFORE the file is removed: the
    #     retirement is recorded without claiming the clear, the original
    #     owner reservation and failure are kept, status stays truthful, and
    #     an identical retry after recovery clears exactly the old owner with
    #     zero provider calls.
    ws = RetirementWorkspace(base)
    sid = ws.start()['session_id']
    ws.stop()
    owner_path = ws.owner_path()
    owner_bytes = owner_path.read_bytes()
    spawns_before = len(ws.spawns())
    real_unlink = os.unlink

    def refusing_unlink(path, *args, **kwargs):
        if os.path.abspath(os.fspath(path)) == os.path.abspath(
                os.fspath(owner_path)):
            raise OSError(errno.EACCES, 'injected exact owner unlink refusal')
        return real_unlink(path, *args, **kwargs)

    os.unlink = refusing_unlink
    try:
        msg = ws.retire_refuses(sid, 'unlink fault window')
    finally:
        os.unlink = real_unlink
    assert 'failed to clear retired workspace owner record' in msg
    assert 'owner_cleared=false' in msg
    # Original owner file kept byte-identical, still exactly this session.
    assert owner_path.read_bytes() == owner_bytes
    assert json.loads(owner_path.read_text())['session_id'] == sid
    # Persisted retirement keeps reason/disposition/proof but claims no clear.
    ret_rec = json.loads(ws.control_state_path(sid).read_text())['retirement']
    assert ret_rec['reason'] == 'unlink fault window'
    assert ret_rec['disposition'] == 'retired_proved_inactive'
    assert ret_rec['owner_cleared'] is False
    assert ret_rec['proof']['owner_matched'] is True
    assert ret_rec['proof']['lease_free'] is True
    retired_at = ret_rec['retired_at']
    # Status is truthful: retired but NOT historical, owner_cleared=false.
    st = call(['--project', str(ws.root), 'status', '--session', sid,
               '--json'])[0]
    assert st['retired'] is True and st['historical'] is False
    assert st['retirement']['owner_cleared'] is False
    human = call(['--project', str(ws.root), 'status', '--session', sid])[1]
    assert 'owner clear incomplete' in human and 'owner_cleared=false' in human
    assert len(ws.spawns()) == spawns_before  # zero provider spawns
    # A differing reason still refuses; the owner record is untouched.
    assert 'different reason' in ws.retire_refuses(sid, 'other reason')
    assert owner_path.read_bytes() == owner_bytes
    # Identical retry after the fault is removed clears exactly the old owner.
    retry = ws.retire(sid, 'unlink fault window')
    assert retry['retired'] is True and retry['already_retired'] is True
    assert retry['idempotent_replay'] is True
    assert retry['owner_cleared'] is True and retry['historical'] is True
    assert retry['retirement']['owner_cleared'] is True
    assert retry['retirement']['retired_at'] == retired_at  # provenance kept
    assert retry['retirement']['reason'] == 'unlink fault window'
    assert not owner_path.exists()
    assert len(ws.spawns()) == spawns_before
    st2 = call(['--project', str(ws.root), 'status', '--session', sid,
                '--json'])[0]
    assert st2['retired'] is True and st2['historical'] is True
    assert st2['retirement']['owner_cleared'] is True
    human2 = call(['--project', str(ws.root), 'status', '--session', sid])[1]
    assert 'owner record cleared' in human2
    # A newer owner is left alone by a later identical retry of the old session.
    ws._sid = None
    new_sid = ws.start()['session_id']
    assert new_sid != sid
    again = ws.retire(sid, 'unlink fault window')
    assert again['already_retired'] is True
    assert json.loads(owner_path.read_text())['session_id'] == new_sid
    print('ok exact owner-unlink refusal keeps the owner reservation and a '
          'truthful owner_cleared=false; identical retry clears only the '
          'exact old owner', flush=True)

    # 12. Unlink refusal, then a NEWER owner starts: an identical retry of the
    #     old session reconciles only the exact old owner and leaves the newer
    #     owner record alone; the old retirement stays owner_cleared=false.
    ws = RetirementWorkspace(base)
    sid = ws.start()['session_id']
    ws.stop()
    owner_path = ws.owner_path()
    real_unlink = os.unlink

    def refusing_unlink2(path, *args, **kwargs):
        if os.path.abspath(os.fspath(path)) == os.path.abspath(
                os.fspath(owner_path)):
            raise OSError(errno.EACCES, 'injected exact owner unlink refusal')
        return real_unlink(path, *args, **kwargs)

    os.unlink = refusing_unlink2
    try:
        msg = ws.retire_refuses(sid, 'kept until newer owner')
    finally:
        os.unlink = real_unlink
    assert 'failed to clear retired workspace owner record' in msg
    assert json.loads(owner_path.read_text())['session_id'] == sid
    ret_rec = json.loads(ws.control_state_path(sid).read_text())['retirement']
    assert ret_rec['owner_cleared'] is False
    retired_at = ret_rec['retired_at']
    # A stopped owner may be replaced by an explicit new start.
    ws._sid = None
    new_sid = ws.start()['session_id']
    assert json.loads(owner_path.read_text())['session_id'] == new_sid
    # Identical retry of the old session: newer owner untouched, no claim.
    retry = ws.retire(sid, 'kept until newer owner')
    assert retry['already_retired'] is True
    assert retry['owner_cleared'] is False
    assert retry['retirement']['owner_cleared'] is False
    assert retry['retirement']['retired_at'] == retired_at
    assert retry['historical'] is True
    assert json.loads(owner_path.read_text())['session_id'] == new_sid
    st = call(['--project', str(ws.root), 'status', '--session', sid,
               '--json'])[0]
    assert st['retired'] is True and st['historical'] is True
    assert st['retirement']['owner_cleared'] is False
    human = call(['--project', str(ws.root), 'status', '--session', sid])[1]
    assert 'owner clear incomplete' in human
    print('ok retry after a newer owner started leaves the newer owner alone '
          'and keeps the old retirement truthfully owner_cleared=false',
          flush=True)

    # 13. Failure AFTER the unlink (directory sync): the owner file is visibly
    #     absent but durability is Unknown, so the record and every report
    #     keep owner_cleared=false and never claim durable clearance; an
    #     identical retry succeeds without claiming it either.
    ws = RetirementWorkspace(base)
    sid = ws.start()['session_id']
    ws.stop()
    owner_path = ws.owner_path()
    spawns_before = len(ws.spawns())
    real_fsync = os.fsync

    def dirsync_fault(fd):
        # Only the post-unlink directory sync faults: before the unlink the
        # owner file still exists, so earlier durable writes pass through.
        if (stat.S_ISDIR(os.fstat(fd).st_mode)
                and not os.path.lexists(owner_path)):
            raise OSError(errno.EIO,
                          'injected directory sync failure after unlink')
        return real_fsync(fd)

    os.fsync = dirsync_fault
    try:
        msg = ws.retire_refuses(sid, 'dirsync fault after unlink')
    finally:
        os.fsync = real_fsync
    assert 'failed to clear retired workspace owner record' in msg
    assert 'owner_cleared=false' in msg
    assert not owner_path.exists()  # visibly removed, durability Unknown
    ret_rec = json.loads(ws.control_state_path(sid).read_text())['retirement']
    assert ret_rec['owner_cleared'] is False
    assert ret_rec['reason'] == 'dirsync fault after unlink'
    st = call(['--project', str(ws.root), 'status', '--session', sid,
               '--json'])[0]
    assert st['retired'] is True and st['historical'] is True
    assert st['retirement']['owner_cleared'] is False
    human = call(['--project', str(ws.root), 'status', '--session', sid])[1]
    assert 'owner clear incomplete' in human
    assert len(ws.spawns()) == spawns_before
    # Identical retry: succeeds, reconciles nothing (owner record already
    # absent), and still does not claim durable owner clearance.
    retry = ws.retire(sid, 'dirsync fault after unlink')
    assert retry['retired'] is True and retry['already_retired'] is True
    assert retry['owner_cleared'] is False
    assert retry['retirement']['owner_cleared'] is False
    assert retry['historical'] is True
    assert not owner_path.exists()
    assert len(ws.spawns()) == spawns_before
    st2 = call(['--project', str(ws.root), 'status', '--session', sid,
                '--json'])[0]
    assert st2['retirement']['owner_cleared'] is False
    print('ok dirsync failure after unlink never claims durable owner '
          'clearance; status and retry keep owner_cleared=false', flush=True)

    # 10. Same-thread recover that OBSERVES a completed turn runs exactly the
    #     stale-wait cleanup after the observed completion: a persisted stale
    #     `waiting` flag (left by cleanup contention) is cleared, the
    #     reconciled result stays exit 0 without a warning, and recover sends
    #     zero new turns (no turn/start, no resend).
    ws = RetirementWorkspace(base)
    sid = ws.start()['session_id']
    ws.worker('register', 'w1')
    ws.worker('wait')
    ws.worker('terminal', 'w1')
    ws.run('r1', 'review w1 outcome\n')
    state_path = ws.control_state_path(sid)
    doc = json.loads(state_path.read_text())
    assert doc['waiting'] is False
    # Reproduce the exact stale persisted waiting flag left by contention.
    doc['waiting'] = True
    fd = os.open(state_path, os.O_WRONLY | os.O_TRUNC)
    with os.fdopen(fd, 'w') as stream:
        json.dump(doc, stream)
    os.chmod(state_path, 0o600)
    assert ws.status()['waiting'] is False  # truthful dynamic view
    # One proven turn stays unresolved locally ...
    ws.set_behavior('hold', interrupt='silent')
    held, held_code = ws.run_exit('r2', 'held turn never observed\n',
                                  '--turn-wait', '1', '--interrupt-drain', '1')
    assert held_code == 6 and held['delivery'] == 'unknown'
    provider_turn = held['interrupt']['provider_turn_id']
    # ... while the provider's own durable thread state reports it completed.
    fake = json.loads(ws.state_path.read_text())
    flipped = 0
    for thread in fake['threads'].values():
        for turn in thread['turns']:
            if turn['id'] == provider_turn and turn['status'] == 'inProgress':
                turn['status'] = 'completed'
                flipped += 1
    assert flipped == 1
    tmp = ws.state_path.with_name(ws.state_path.name + '.tmp')
    tmp.write_text(json.dumps(fake))
    os.replace(tmp, ws.state_path)
    before_starts = len(ws.turn_starts())
    rec, rec_text, rec_code = invoke(
        ['--project', str(ws.root), 'recover', '--session', sid,
         '--drain', '2', '--json'])
    assert rec_code == 0 and rec['outcome'] == 'reconciled'
    assert rec['turn_status'] == 'completed' and rec['missing_evidence'] == []
    assert rec['turn_starts'] == 0
    assert len(ws.turn_starts()) == before_starts  # zero new turns
    assert 'warning' not in rec  # lock free: cleanup succeeded silently
    assert 'reconciled' in rec_text and 'missing evidence' not in rec_text
    assert json.loads(state_path.read_text())['waiting'] is False
    assert ws.status()['waiting'] is False
    view = ws.status()
    assert view['state'] == 'terminal' and view['last_turn']['status'] == 'completed'
    print('ok same-thread recover of an observed completed turn clears the '
          'stale wait with zero new turns', flush=True)


def main():
    with tempfile.TemporaryDirectory(prefix='lead-retire-') as base:
        run_suite(base)
    print('all managed lead-session retirement checks passed')


if __name__ == '__main__':
    main()
