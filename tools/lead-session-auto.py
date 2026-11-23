#!/usr/bin/env python3
# Unio — Copyright (C) 2026 Daniel Mitev
# SPDX-License-Identifier: AGPL-3.0-only; additional terms in NOTICE.
"""Optional automatic lead-effort controller for the existing shared thread.

Experimental component of contract 0534-AUTOMATIC-LEAD-EFFORT. It is the
owner's own opt-in background observer on top of the 0.5.33 existing-session
attach connector (``tools/lead-session-attach.py``): ``unio lead-session auto
start|status|stop|manual|resume`` attaches ONE already-loaded native thread
of the CURRENT RUNNING shared Codex daemon — the SAME valuable conversation,
retaining its history, permissions, model and service tier — and drives the
REQUESTED effort low/xhigh automatically, without per-turn lead commands.

Recovered from the incomplete checkpoint ec8f36b (the identity-bound record
store, the append-only journal, the own-process-group observer lifecycle, the
guarded connection allowlist, the persisted-endpoint transport namespace,
native-manual-change precedence, STOP hold, dwell/dedup and the CLI shape),
with its activation premise REJECTED: the old demonstrated worker wake was
driven by generic Codex rollout tool output. This module NEVER reads rollout
files, envelopes or model text of any kind; no arbitrary model text can set
policy here.

Worker completion evidence is ONLY the exact registered native attempt
identity, reusing the validated 0.5.34 startup/wait binding layout as
READ-ONLY local observed state:
- ``coord/retries/<task>/state.json`` — the native attempt ledger
  (``latest: {worker: {id: <32-hex attempt id>, pending, failed}}``); the
  worker is resolved through the public ownership record
  ``coord/reports/<task>.own`` (plus its matching pid file
  ``coord/reports/<task>.pid``) or a single-worker ledger;
- ``coord/results/<worker>/<task>.attempts/<attempt_id>.json`` — the
  immutable per-attempt terminal receipt (``state`` succeeded/failed plus
  ``exit_code``). A valid receipt for the CURRENT latest attempt id is a
  matching terminal event; a receipt for a superseded attempt id is obsolete
  and ignored; a latest attempt without a receipt and without live ownership
  is interrupted — its outcome stays Unknown (a cap exit is never an
  invented completion) and keeps the automatic switches pending with an
  actionable status, never inferred from generic log text. An exit code
  (including 0) is reported as the attempt's exit only — never treated as
  accepted delivery.

What the observer is and is not:
- it is the owner's own opt-in controller process (one per attached thread);
  ``auto start`` requires an IDLE exact-session boundary and spawns it in its
  own process group, recording its PID with the kernel process start time;
  ``auto stop`` signals ONLY that process group. The shared daemon, the
  owner TUI and workers are NEVER started, stopped, restarted, resumed,
  forked, replayed or signalled;
- every poll cycle is one bounded read-explore-maybe-apply burst: its own
  ``codex app-server proxy`` child, ``initialize``, one metadata-only
  ``thread/read (includeTurns false)``, one metadata-only
  ``thread/turns/list (limit 1, desc, itemsView notLoaded)``, a cached
  read-only ``feature/list`` probe, the read-only local attempt-ledger scan
  above, and — only when the decision changed and the boundary is safe — ONE
  mutation through the EXISTING guarded setter. No turn/start, no
  thread/resume, thread/start or thread/fork, no empty polling turns, no
  rollout reads and no inference of any kind ever happens;
- the mutation is ALWAYS the 0.5.33 future-turns setter
  ``thread/settings/update (threadId, effort)`` with the new source name
  ``auto``, journaled intent-before-RPC through the unchanged 0.5.33 attempt
  journal (the capacity-bound refusal before any settings call is preserved
  untouched). At an IDLE boundary an acknowledged safe decision is applied
  concretely: LOW while waiting (positively recognized quiet wait after a
  known completed turn) and XHIGH for the next substantive turn (a matching
  exact-attempt terminal event wakes XHIGH before substantive continuation).
  While a turn runs the choice is only QUEUED as the attach record's pending
  choice — the running turn is never relabelled — and consumed at the next
  idle boundary. The original cap exit and evidence are preserved: uncertain
  or dangling attempts keep their receipts, are never blindly retried, and
  owner resume acknowledges authority only, never delivery.

Boundaries kept honest at all times:
- STOP (``coord/STOP``), off holds, budget/account admission and the owned
  lead lease are checked before every mutating burst; while STOP is active
  the observer stays alive but performs NO connection and NO mutation at all,
  and when STOP lifts mutations STAY paused until the explicit ``auto
  resume`` (STOP never auto-resumes);
- native manual changes (the owner's own TUI ``/model`` etc.) suspend
  automation the moment a fresh native reading disagrees with the
  acknowledged/observed anchors, and are never overwritten; ``auto manual
  [--effort low|xhigh]`` pins automation off (the concrete level goes through
  the 0.5.33 owner manual override path); ``auto resume`` is AUTHORITY ONLY;
- the concrete current REQUESTED low/xhigh is the primary display fact with
  its mode (automatic / suspended) and source; pending, native-observed and
  acknowledged fields are shown SEPARATELY and retained; the effective
  provider effort remains Unknown everywhere and is never claimed. This
  module never calls ``experimentalFeature/enablement/set`` or any
  process-wide/persistent configuration toggle: the ``step_model_switching``
  capability is only probed read-only and reported honestly.

State is strictly additive and separate: ``coord/lead-session-attach/
auto-<hash>.json`` (one controller record per thread, private, identity-bound
to its own stored thread id and workspace like the attach records) plus
``auto-attempts-<hash>.jsonl`` (append-only lifecycle/decision/resolution
receipts) and a bounded ``auto-<hash>-observer.log``. The 0.5.33 attach
records, their journal and every existing reader stay unchanged.
"""
import argparse
import calendar
import contextlib
import hashlib
import io
import json
import os
import re
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent

POLL_INTERVAL_DEFAULT = 15.0
POLL_INTERVAL_MIN = 0.05
POLL_INTERVAL_MAX = 600.0
QUIET_POLLS_DEFAULT = 3
QUIET_POLLS_MAX = 16
DWELL_DEFAULT = 2.0
DWELL_MAX = 600.0
RPC_TIMEOUT_DEFAULT = 8.0
COUNTER_BOUND = 10 ** 9
HISTORY_BOUND = 16
SEEN_BOUND = 64
WORKERS_BOUND = 16
TASKS_BOUND = 64
ATTEMPT_FILES_BOUND = 64
OBSERVER_LOG_BOUND = 64 * 1024
WAIT_STOP_SECONDS = 2.0
SPAWN_GRACE_SECONDS = 0.5
AUTO_STATE_BOUND = 65536
AJ_ENTRIES_BOUND = 256
AJ_BYTES_BOUND = 65536
ATTEMPT_ID = re.compile(r'[0-9a-f]{32}')
IDENT = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')
PID_LINE = re.compile(rb'[1-9][0-9]{0,8}\n?')
TS_FORMAT = '%Y-%m-%dT%H:%M:%SZ'

AUTO_CAUTION = ('request targets only: the requested effort for future '
                'turns of the same attached thread; the effective provider '
                'effort remains Unknown and no already captured inference '
                'is ever claimed to change; worker attempt exits are '
                'reported, never treated as accepted delivery')

ml = pe = lp = cx = at = None


def bind(managed_lead, lead_effort, lead_policy, owned_connection, attach):
    """Inject the already-loaded sibling modules (single instances)."""
    global ml, pe, lp, cx, at
    ml, pe, lp, cx, at = (managed_lead, lead_effort, lead_policy,
                          owned_connection, attach)


def _now():
    return time.strftime(TS_FORMAT, time.gmtime())


def _epoch(timestamp):
    return calendar.timegm(time.strptime(timestamp, TS_FORMAT))


def _bounded_or_empty(value, bound, name):
    if value == '':
        return value
    return at._bounded(value, bound, name)


def _ident(value, name):
    if not isinstance(value, str) or IDENT.fullmatch(value) is None:
        raise at.Refusal('invalid ' + name)
    return value


# -- the canonical policy -------------------------------------------------
#
# One deterministic decision function shared by the observer and the status
# view. Its ONLY inputs are bounded metadata facts (thread status, latest
# turn metadata, exact attempt-receipt events) and the local ledger state —
# never rollout bytes, envelopes, tool output or any model text.

TERMINAL_TURN_STATUSES = ('completed', 'failed', 'interrupted')


def clamp_ceiling(effort, ceiling):
    """Automatic signals never exceed the persisted attach ceiling."""
    if ceiling not in pe.INTERFACE_EFFORTS:
        raise at.Refusal('invalid attach ceiling in policy')
    if effort == 'xhigh':
        return ceiling
    return effort


def decide(context, facts, quiet_polls, ceiling):
    """One deterministic decision; mutates the observed context in place.

    Returns a decision dict {'effort','signal','reason'} or None (hold: no
    change). Rules, in order:
    - a NEW matching exact-attempt terminal event wakes XHIGH (for the next
      substantive turn, applied at the coming idle boundary);
    - a running substantive turn queues XHIGH (never relabels the running
      turn; the apply step only records the pending choice);
    - a queued pending choice is consumed at an idle boundary;
    - LOW only for a POSITIVELY recognized quiet wait: a known completed
      turn plus sustained quiet idle polls and no outstanding wake;
    - unknown/degraded evidence holds (the automatic switches stay pending
      with an actionable status) — never a guess from log text.
    """
    def xhigh(signal, reason):
        return {'effort': clamp_ceiling('xhigh', ceiling),
                'signal': signal, 'reason': reason}

    def low(signal, reason):
        return {'effort': 'low', 'signal': signal, 'reason': reason}

    if not facts['metadata_ok']:
        return None
    status = facts['status']
    turn = facts['turn']
    running = status == 'active' and (turn is None
                                      or turn['status'] == 'inProgress')
    if facts['new_wake']:
        context['quiet'] = 0
        context['wake'] = True
        return xhigh('attempt_terminal_wake',
                     'exact registered native attempt(s) %s reached an '
                     'immutable terminal receipt; XHIGH is selected before '
                     'the next substantive continuation (the attempt exit '
                     'is reported, never treated as accepted delivery)'
                     % ','.join(sorted(facts['new_wake'])[:4]))
    if running:
        if turn is not None and turn['id'] != context['turn_id']:
            context['turn_id'] = turn['id']
            context['turn_status'] = 'inProgress'
            context['wake'] = False   # the wake was delivered to this turn
            context['quiet'] = 0
        return xhigh('turn_in_progress',
                     'a substantive turn is running: XHIGH is queued for the '
                     'continuation boundary and the running turn is never '
                     'relabelled')
    if status != 'idle':
        return None
    if turn is not None and turn['id'] != context['turn_id']:
        # A different turn appeared between polls: adopt it, reset the
        # counters and hold (its evidence was never observed, so it is
        # never classified as routine).
        context['turn_id'] = turn['id']
        context['turn_status'] = turn['status']
        context['wake'] = False
        context['quiet'] = 0
        return None
    if turn is not None and turn['status'] in TERMINAL_TURN_STATUSES \
            and turn['status'] != context['turn_status']:
        context['turn_status'] = turn['status']
        context['quiet'] = 0
        return None   # just observed terminal: start the quiet count
    if facts['pending_effort'] is not None and not context['wake']:
        return {'effort': clamp_ceiling(facts['pending_effort'], ceiling),
                'signal': 'pending_consumed',
                'reason': 'the queued pending choice is consumed at this '
                          'idle boundary'}
    if context['wake']:
        return None   # hold XHIGH while the woken results await the turn
    if context['turn_status'] == 'completed':
        context['quiet'] += 1
        if context['quiet'] >= quiet_polls:
            return low('quiet_wait',
                       'idle and quiet for %d consecutive polls after a '
                       'known completed turn: positively recognized '
                       'routine waiting boundary; concrete requested LOW'
                       % quiet_polls)
    return None


# -- auto record store (additive, separate, identity-bound) ---------------

AUTO_SCHEMA_VERSION = 1
AUTO_RECORD_KEYS = frozenset((
    'schema_version', 'thread_id', 'workspace', 'route', 'ceiling',
    'enabled', 'suspended', 'suspended_at', 'suspended_reason',
    'observer_pid', 'observer_started', 'observer_seen_at',
    'last_poll_at', 'last_apply_at', 'last_cycle_error', 'poll_interval',
    'quiet_polls', 'dwell', 'rpc_timeout', 'resolutions', 'reanchor',
    'stop_held', 'feature', 'context', 'current', 'workers', 'history',
    'created_at', 'updated_at', 'stopped_at'))
AUTO_SUSPENDED = ('', 'owner', 'native', 'stop', 'journal_full')
FEATURE_KEYS = frozenset(('state', 'stage', 'observed_at'))
FEATURE_STATES = ('unknown', 'disabled', 'enabled')
CONTEXT_KEYS = frozenset(('turn_id', 'turn_status', 'quiet', 'wake',
                          'seen_receipts', 'obsolete'))
CONTEXT_STATUSES = ('', 'inProgress', 'completed', 'failed', 'interrupted')
DECISION_KEYS = frozenset(('effort', 'signal', 'reason', 'at'))
HISTORY_ITEM_KEYS = frozenset(('at', 'effort', 'signal', 'ack'))
HISTORY_ACKS = ('acknowledged', 'unavailable', 'uncertain', 'queued',
                'held', 'skipped')
WORKER_KEYS = frozenset(('task', 'worker', 'attempt_id', 'state',
                         'exit_code', 'at'))
WORKER_STATES = ('running', 'terminal', 'unknown', 'ambiguous', 'malformed')


def _auto_name(thread_id):
    digest = hashlib.sha256(thread_id.encode('utf-8')).hexdigest()
    return 'auto-' + digest[:32]


def _auto_path(root, thread_id):
    return at._attach_dir_path(root) / (_auto_name(thread_id) + '.json')


def _observer_log_path(root, thread_id):
    return at._attach_dir_path(root) / (_auto_name(thread_id)
                                         + '-observer.log')


def _validate_auto_record(doc):
    def refuse():
        raise at.Refusal('invalid automatic lead effort record')

    if not isinstance(doc, dict) or doc.get('schema_version') != \
            AUTO_SCHEMA_VERSION or set(doc) != AUTO_RECORD_KEYS:
        refuse()
    at._bounded(doc.get('thread_id'), cx.ID_BOUND, 'thread id')
    for key, bound in (('workspace', 1024), ('route', 256),
                       ('suspended_at', 32), ('suspended_reason', 256),
                       ('observer_started', 64), ('observer_seen_at', 32),
                       ('last_poll_at', 32), ('last_apply_at', 32),
                       ('last_cycle_error', 256), ('created_at', 32),
                       ('updated_at', 32), ('stopped_at', 32)):
        try:
            _bounded_or_empty(doc.get(key), bound, key)
        except at.Refusal:
            refuse()
    if doc['route'] != at.ROUTE_DEFAULT:
        refuse()
    if doc['ceiling'] not in pe.INTERFACE_EFFORTS:
        refuse()
    if type(doc.get('enabled')) is not bool:
        refuse()
    if doc.get('suspended') not in AUTO_SUSPENDED:
        refuse()
    if doc['enabled'] and doc['stopped_at'] != '':
        refuse()
    for key in ('observer_pid', 'resolutions'):
        if type(doc.get(key)) is not int or not 0 <= doc[key] <= COUNTER_BOUND:
            refuse()
    interval = doc.get('poll_interval')
    if type(interval) is not float or not POLL_INTERVAL_MIN <= interval \
            <= POLL_INTERVAL_MAX:
        refuse()
    if type(doc.get('quiet_polls')) is not int \
            or not 1 <= doc['quiet_polls'] <= QUIET_POLLS_MAX:
        refuse()
    dwell = doc.get('dwell')
    if type(dwell) is not float or not 0.0 <= dwell <= DWELL_MAX:
        refuse()
    rpc_timeout = doc.get('rpc_timeout')
    if type(rpc_timeout) is not float or not 0.5 <= rpc_timeout <= 60.0:
        refuse()
    if type(doc.get('reanchor')) is not bool \
            or type(doc.get('stop_held')) is not bool:
        refuse()
    feature = doc.get('feature')
    if not isinstance(feature, dict) or set(feature) != FEATURE_KEYS:
        refuse()
    if feature['state'] not in FEATURE_STATES:
        refuse()
    if feature['stage'] is not None:
        try:
            at._bounded(feature['stage'], 64, 'feature stage')
        except at.Refusal:
            refuse()
    if feature['observed_at'] != '':
        try:
            at._bounded(feature['observed_at'], 32, 'timestamp')
        except at.Refusal:
            refuse()
    context = doc.get('context')
    if not isinstance(context, dict) or set(context) != CONTEXT_KEYS:
        refuse()
    if context['turn_status'] not in CONTEXT_STATUSES:
        refuse()
    try:
        _bounded_or_empty(context['turn_id'], cx.ID_BOUND, 'turn id')
    except at.Refusal:
        refuse()
    for key in ('quiet', 'obsolete'):
        if type(context.get(key)) is not int \
                or not 0 <= context[key] <= COUNTER_BOUND:
            refuse()
    if type(context.get('wake')) is not bool:
        refuse()
    seen = context.get('seen_receipts')
    if not isinstance(seen, list) or len(seen) > SEEN_BOUND:
        refuse()
    for item in seen:
        if not isinstance(item, str) or ATTEMPT_ID.fullmatch(item) is None:
            refuse()
    current = doc.get('current')
    if current is not None:
        if not isinstance(current, dict) or set(current) != DECISION_KEYS:
            refuse()
        if current['effort'] not in pe.INTERFACE_EFFORTS:
            refuse()
        for key, bound in (('signal', 64), ('reason', 256), ('at', 32)):
            try:
                at._bounded(current[key], bound, key)
            except at.Refusal:
                refuse()
    workers = doc.get('workers')
    if not isinstance(workers, list) or len(workers) > WORKERS_BOUND:
        refuse()
    for item in workers:
        if not isinstance(item, dict) or set(item) != WORKER_KEYS:
            refuse()
        _ident(item['task'], 'task')
        _ident(item['worker'], 'worker')
        if not isinstance(item['attempt_id'], str) \
                or ATTEMPT_ID.fullmatch(item['attempt_id']) is None:
            refuse()
        if item['state'] not in WORKER_STATES:
            refuse()
        if item['exit_code'] is not None and (type(item['exit_code'])
                                              is not int
                                              or not 0 <= item['exit_code']
                                              <= 255):
            refuse()
        try:
            at._bounded(item['at'], 32, 'timestamp')
        except at.Refusal:
            refuse()
    history = doc.get('history')
    if not isinstance(history, list) or len(history) > HISTORY_BOUND:
        refuse()
    for item in history:
        if not isinstance(item, dict) or set(item) != HISTORY_ITEM_KEYS:
            refuse()
        if item['effort'] not in pe.INTERFACE_EFFORTS:
            refuse()
        if item['ack'] not in HISTORY_ACKS:
            refuse()
        try:
            at._bounded(item['signal'], 64, 'signal')
            at._bounded(item['at'], 32, 'timestamp')
        except at.Refusal:
            refuse()
    return doc


def _refuse_foreign_auto(doc, root, thread_id):
    if doc['thread_id'] != thread_id:
        raise at.Refusal('the automatic effort record stores thread %s '
                         'while thread %s was requested: the record does '
                         'not bind to this request; no settings call is '
                         'made and the record is never repaired'
                         % (doc['thread_id'], thread_id))
    if doc['workspace'] != str(root):
        raise at.Refusal('the automatic effort record was recorded for '
                         'another workspace (%s) than this one (%s); it '
                         'does not bind to this request and is never '
                         'repaired' % (doc['workspace'], root))


def load_auto_record(root, thread_id):
    path = _auto_path(root, thread_id)
    if not path.exists():
        return None
    data = ml._read_owned_file(path, AUTO_STATE_BOUND)
    try:
        doc = json.loads(data)
    except (ValueError, UnicodeError, RecursionError):
        raise at.Refusal('invalid automatic lead effort record')
    _validate_auto_record(doc)
    _refuse_foreign_auto(doc, root, thread_id)
    return doc


def save_auto_record(root, doc):
    _validate_auto_record(doc)
    doc['updated_at'] = _now()
    data = json.dumps(doc, ensure_ascii=False).encode('utf-8')
    if len(data) > AUTO_STATE_BOUND:
        raise at.Refusal('automatic lead effort record bound exceeded')
    at._attach_dir(root)   # mutating path: private 0700 store, fail closed
    ml._atomic_write(_auto_path(root, doc['thread_id']), data)


@contextlib.contextmanager
def _auto_guard(root):
    """Short auto-record transaction lock; never held across RPCs."""
    fd = ml._acquire_lock(at._attach_dir(root) / 'auto.lock')
    try:
        yield
    finally:
        os.close(fd)


# -- auto journal (append-only lifecycle/decision receipts) ----------------

AJ_VERSION = 1
AJ_LIFECYCLE_KEYS = frozenset(('v', 'kind', 'at', 'thread_id', 'event',
                               'detail'))
AJ_DECISION_KEYS = frozenset(('v', 'kind', 'at', 'thread_id', 'effort',
                              'signal', 'applied'))
AJ_RESOLUTION_KEYS = frozenset(('v', 'kind', 'at', 'thread_id',
                                'acknowledged'))
AJ_DETAIL_BOUND = 256


def _aj_name(thread_id):
    digest = hashlib.sha256(thread_id.encode('utf-8')).hexdigest()
    return 'auto-attempts-' + digest[:32] + '.jsonl'


def _aj_path(root, thread_id):
    return at._attach_dir_path(root) / _aj_name(thread_id)


def _validate_aj_entry(entry):
    def refuse():
        raise at.Refusal('invalid automatic effort journal entry')

    if not isinstance(entry, dict) or entry.get('v') != AJ_VERSION:
        refuse()
    keys = set(entry)
    if keys == AJ_LIFECYCLE_KEYS:
        if entry['kind'] != 'lifecycle':
            refuse()
        if entry['event'] not in ('started', 'stopped', 'suspended',
                                  'resumed'):
            refuse()
        detail = entry['detail']
        if not isinstance(detail, str) or '\x00' in detail \
                or len(detail.encode('utf-8', 'replace')) > AJ_DETAIL_BOUND:
            refuse()
    elif keys == AJ_DECISION_KEYS:
        if entry['kind'] != 'decision':
            refuse()
        if entry['effort'] not in pe.INTERFACE_EFFORTS:
            refuse()
        if not isinstance(entry['signal'], str) or '\x00' in entry['signal'] \
                or len(entry['signal']) > 64:
            refuse()
        if type(entry['applied']) is not bool:
            refuse()
    elif keys == AJ_RESOLUTION_KEYS:
        if entry['kind'] != 'owner-resolution':
            refuse()
        try:
            at._bounded(entry['acknowledged'], AJ_DETAIL_BOUND,
                        'owner acknowledgement')
        except at.Refusal:
            refuse()
    else:
        refuse()
    try:
        at._bounded(entry['at'], 32, 'timestamp')
        at._bounded(entry['thread_id'], cx.ID_BOUND, 'thread id')
    except at.Refusal:
        refuse()
    return entry


def aj_entries(root, thread_id):
    """Every auto journal entry of one thread; fail closed on unsafe state."""
    path = _aj_path(root, thread_id)
    if not path.exists():
        return []
    data = ml._read_owned_file(path, AJ_BYTES_BOUND)
    entries = []
    for line in data.splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise at.Refusal('invalid automatic effort journal (unreadable '
                             'entry)') from exc
        _validate_aj_entry(entry)
        if entry['thread_id'] != thread_id:
            raise at.Refusal('foreign automatic effort journal entry: the '
                             'entry belongs to thread %s while thread %s '
                             'was requested; the journal is never repaired'
                             % (entry['thread_id'], thread_id))
        entries.append(entry)
    if len(entries) > AJ_ENTRIES_BOUND:
        raise at.Refusal('automatic effort journal bound exceeded')
    return entries


def _aj_check_room(root, thread_id, entry):
    """Verify the auto journal has durable room without creating or mutating."""
    _validate_aj_entry(entry)
    path = _aj_path(root, thread_id)
    ml.safe_path(path)
    entries = aj_entries(root, thread_id)
    if len(entries) >= AJ_ENTRIES_BOUND:
        raise at.Refusal('the automatic effort journal is full; no entry is '
                         'recorded and old receipts are never truncated')
    line = (json.dumps(entry, ensure_ascii=False) + '\n').encode('utf-8')
    if path.exists() and path.stat().st_size + len(line) > AJ_BYTES_BOUND:
        raise at.Refusal('the automatic effort journal is full (bytes); no '
                         'entry is recorded and old receipts are never '
                         'truncated')
    return path, line


def aj_append(root, thread_id, entry):
    """Append ONE durable receipt line; refuse without ever truncating."""
    _validate_aj_entry(entry)
    at._attach_dir(root)
    path, line = _aj_check_room(root, thread_id, entry)
    fd = None
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND
                     | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1
                or st.st_uid != os.getuid() or st.st_mode & 0o077):
            raise OSError('unsafe automatic effort journal')
        view = memoryview(line)
        while view:
            written = os.write(fd, view)
            if not written:
                raise OSError('short journal write')
            view = view[written:]
        os.fsync(fd)
    except OSError as exc:
        raise at.Refusal('the automatic effort journal cannot be written '
                         '(%s); nothing is truncated or deleted' % exc) from exc
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass


def journal_dangling(root, thread_id):
    """The newest 0.5.33 attach-journal intent without a completion receipt.

    The original cap exit and evidence are preserved here: an attempt
    interrupted around the mutating RPC stays visibly unresolved (Unknown)
    and blocks further updates until the owner resolves it explicitly.
    """
    return at._journal_dangling(root, thread_id)


# -- exact native attempt evidence (0.5.34 wait binding, read-only) --------

def _read_json_file(path, bound):
    """Bounded strict read of one local evidence file; None when absent.

    ``_read_owned_file`` reports a vanished file as a generic unsafe-file
    refusal, so absence is re-checked before trusting that refusal: a
    missing ledger/receipt is the honest "no evidence yet" answer, while a
    present but unsafe or oversize file still refuses.
    """
    path = ml.safe_path(path)
    if not path.exists():
        return None
    try:
        data = ml._read_owned_file(path, bound)
    except ml.Refusal as exc:
        if not path.exists():
            return None
        raise at.Refusal('local attempt evidence unreadable (%s): %s'
                         % (path.name, exc)) from exc
    except OSError as exc:
        raise at.Refusal('local attempt evidence unreadable (%s): %s'
                         % (path.name, exc)) from exc
    try:
        return json.loads(data)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise at.Refusal('local attempt evidence malformed (%s)'
                         % path.name) from exc


def _attempt_record(latest, worker):
    attempt = latest.get(worker)
    if (not isinstance(attempt, dict) or set(attempt) != {'id', 'pending',
                                                           'failed'}
            or not isinstance(attempt['id'], str)
            or ATTEMPT_ID.fullmatch(attempt['id']) is None
            or type(attempt['pending']) is not bool
            or type(attempt['failed']) is not bool):
        return None
    return attempt


def _receipt(root, worker, task, attempt_id):
    """The immutable per-attempt terminal receipt, or None/'unproved'."""
    path = ml.safe_path(root / 'coord' / 'results' / worker
                        / (task + '.attempts') / (attempt_id + '.json'))
    doc = _read_json_file(path, AUTO_STATE_BOUND)
    if doc is None:
        return None
    if not isinstance(doc, dict):
        return 'unproved'
    if (type(doc.get('schema_version')) is not int
            or doc['schema_version'] != 1 or doc.get('worker') != worker
            or doc.get('task') != task or doc.get('attempt_id') != attempt_id
            or doc.get('state') not in ('succeeded', 'failed')
            or type(doc.get('exit_code')) is not int
            or not 0 <= doc['exit_code'] <= 255):
        return 'unproved'
    return doc


def _proc_stat(pid):
    """(state, start ticks, session id) from /proc, or None."""
    try:
        with open('/proc/%d/stat' % pid, 'rb') as stream:
            raw = stream.read(4096)
    except OSError:
        return None
    close = raw.rfind(b')')
    if close < 0:
        return None
    rest = raw[close + 2:].split()
    if len(rest) < 20:
        return None
    try:
        return (rest[0].decode('ascii', 'replace'), int(rest[19]),
                int(rest[3]))
    except ValueError:
        return None


def _attempt_live(root, task, own):
    """Stable local identity of a pending attempt's shell: alive, same pid,
    start ticks, session and uid — the 0.5.34 startup binding, read-only."""
    pid_path = ml.safe_path(root / 'coord' / 'reports' / (task + '.pid'))
    try:
        with open(pid_path, 'rb') as stream:
            raw = stream.read(32)
    except OSError:
        return False
    if PID_LINE.fullmatch(raw) is None or int(raw) != own['shell_pid']:
        return False
    info = _proc_stat(own['shell_pid'])
    if info is None or info[0] in ('Z', 'X'):
        return False
    if info[1] != own['shell_start'] or info[2] != own['shell_sid']:
        return False
    try:
        return os.stat('/proc/%d' % own['shell_pid']).st_uid == os.getuid()
    except OSError:
        return False


def _ownership(root, task):
    doc = _read_json_file(ml.safe_path(root / 'coord' / 'reports'
                                         / (task + '.own')),
                          AUTO_STATE_BOUND)
    if doc is None:
        return None
    if (not isinstance(doc, dict) or doc.get('task') != task
            or not isinstance(doc.get('worker'), str)
            or IDENT.fullmatch(doc['worker']) is None
            or type(doc.get('shell_pid')) is not int or doc['shell_pid'] <= 0
            or type(doc.get('shell_start')) is not int
            or type(doc.get('shell_sid')) is not int):
        raise at.Refusal('the ownership record for task %s is malformed; '
                         'the attempt evidence is not trusted' % task)
    return doc


def scan_attempts(root):
    """Read-only scan of the local native attempt ledgers and receipts.

    Returns {'events': [...], 'workers': [...], 'obsolete': int} where
    events are matching terminal events (valid receipt for the CURRENT
    latest attempt id), workers is the per-task observed state (running /
    terminal / unknown / ambiguous / malformed) and obsolete counts valid
    receipts of superseded attempt ids (always ignored). Nothing is written
    or signalled; malformed evidence is reported, never repaired.
    """
    result = {'events': [], 'workers': [], 'obsolete': 0}
    retries = ml.safe_path(root / 'coord' / 'retries')
    try:
        tasks = sorted(os.listdir(retries))
    except OSError:
        return result
    for task in tasks[:TASKS_BOUND]:
        if IDENT.fullmatch(task) is None:
            continue
        state = _read_json_file(ml.safe_path(retries / task / 'state.json'),
                                AUTO_STATE_BOUND)
        if state is None:
            continue
        if (not isinstance(state, dict) or state.get('schema_version') != 1
                or state.get('task') != task
                or not isinstance(state.get('latest'), dict)):
            result['workers'].append({'task': task, 'worker': '',
                                      'attempt_id': '',
                                      'state': 'malformed',
                                      'exit_code': None, 'at': _now()})
            continue
        latest = state['latest']
        own = _ownership(root, task)
        if own is not None:
            worker = own['worker']
        elif len(latest) == 1:
            worker = next(iter(latest))
        else:
            result['workers'].append({'task': task, 'worker': '',
                                      'attempt_id': '',
                                      'state': 'ambiguous',
                                      'exit_code': None, 'at': _now()})
            continue
        attempt = _attempt_record(latest, worker)
        if attempt is None:
            result['workers'].append({'task': task, 'worker': worker,
                                      'attempt_id': '',
                                      'state': 'malformed',
                                      'exit_code': None, 'at': _now()})
            continue
        receipt = _receipt(root, worker, task, attempt['id'])
        if isinstance(receipt, dict):
            result['events'].append({'task': task, 'worker': worker,
                                     'attempt_id': attempt['id'],
                                     'state': receipt['state'],
                                     'exit_code': receipt['exit_code']})
            result['workers'].append({'task': task, 'worker': worker,
                                      'attempt_id': attempt['id'],
                                      'state': 'terminal',
                                      'exit_code': receipt['exit_code'],
                                      'at': _now()})
        elif attempt['pending'] and own is not None \
                and _attempt_live(root, task, own):
            result['workers'].append({'task': task, 'worker': worker,
                                      'attempt_id': attempt['id'],
                                      'state': 'running',
                                      'exit_code': None, 'at': _now()})
        else:
            # Interrupted (e.g. a cap exit) or ended without the immutable
            # receipt: the outcome is Unknown; no wake, no inference from
            # generic log text.
            result['workers'].append({'task': task, 'worker': worker,
                                      'attempt_id': attempt['id'],
                                      'state': 'unknown',
                                      'exit_code': None, 'at': _now()})
        # Obsolete receipts of superseded attempt ids are counted, ignored.
        attempts_dir = ml.safe_path(root / 'coord' / 'results' / worker
                                    / (task + '.attempts'))
        try:
            names = sorted(os.listdir(attempts_dir))
        except OSError:
            names = []
        for name in names[:ATTEMPT_FILES_BOUND]:
            if not name.endswith('.json'):
                continue
            attempt_id = name[:-5]
            if attempt_id == attempt['id'] \
                    or ATTEMPT_ID.fullmatch(attempt_id) is None:
                continue
            old = _receipt(root, worker, task, attempt_id)
            if isinstance(old, dict):
                result['obsolete'] += 1
    if len(result['workers']) > WORKERS_BOUND:
        result['workers'] = result['workers'][:WORKERS_BOUND]
    return result


# -- PID identity ---------------------------------------------------------

def _proc_start_time(pid):
    info = _proc_stat(pid)
    if info is None:
        return None
    return str(info[1])


def observer_alive(record):
    """The recorded observer process is alive with the SAME kernel start
    time (a recycled pid never counts as the same observer)."""
    pid = record.get('observer_pid') or 0
    started = record.get('observer_started') or ''
    if pid <= 0 or not started:
        return False
    info = _proc_stat(pid)
    if info is None or info[0] in ('Z', 'X'):
        return False
    if str(info[1]) != started:
        return False
    try:
        return os.stat('/proc/%d' % pid).st_uid == os.getuid()
    except OSError:
        return False


def _killpg(pid, sig):
    try:
        os.killpg(pid, sig)
        return True
    except (ProcessLookupError, PermissionError, OSError):
        return False


def stop_observer_process(record, wait=WAIT_STOP_SECONDS):
    """Signal ONLY the observer's own process group; never raises."""
    pid = record.get('observer_pid') or 0
    started = record.get('observer_started') or ''
    if pid <= 0:
        return 'no observer process recorded'
    if not observer_alive(record):
        return 'observer pid %d is not alive (start %r)' % (pid, started)
    if not _killpg(pid, signal.SIGTERM):
        return 'observer pid %d could not be signalled' % pid
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if not observer_alive(record):
            return ('observer pid %d stopped (SIGTERM to its own process '
                    'group only)' % pid)
        time.sleep(0.02)
    _killpg(pid, signal.SIGKILL)
    return ('observer pid %d killed after the grace window (SIGKILL to its '
            'own process group only)' % pid)


def _observer_log(root, thread_id, line):
    """One bounded lifecycle line into the private observer log."""
    path = _observer_log_path(root, thread_id)
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    if size > OBSERVER_LOG_BOUND:
        return
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND
                     | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    except OSError:
        return
    try:
        os.write(fd, (line + '\n').encode('utf-8')[:2048])
    except OSError:
        pass
    finally:
        os.close(fd)


# -- the guarded observer connection --------------------------------------

OBSERVER_ALLOW = frozenset((
    'initialize', 'notify', 'close', 'exited', 'loaded_thread_ids',
    'read_loaded_thread', 'read_latest_turn', 'feature_probe',
    'read_model_efforts', 'update_thread_effort'))


class GuardedConnection:
    """A connection wrapper permitting ONLY observer operations.

    Defense in depth: even a future refactor can never make this observer
    call a turn-starting, thread-creating, resuming or rollout-reading
    operation; every allowed name is a metadata read or the single
    future-turns settings update.
    """

    def __init__(self, conn):
        object.__setattr__(self, '_conn', conn)

    def __getattr__(self, name):
        if name not in OBSERVER_ALLOW:
            raise at.Refusal('observer connection operation not allowed: '
                             + name)
        return getattr(self.__dict__['_conn'], name)


def _transport_namespace(attach_record, rpc_timeout=RPC_TIMEOUT_DEFAULT):
    """A blank transport namespace so at._connect keeps the PERSISTED
    endpoint selection of the attach record (no implicit PATH default, no
    endpoint switching by automation)."""
    import types
    scope = types.SimpleNamespace()
    scope.codex_binary = None
    scope.sock = None
    scope.rpc_timeout = float(rpc_timeout)
    return scope


def _anchor_values(attach_record):
    """The native manual-change anchors (0.5.33 phase semantics)."""
    anchors = set()
    effort = attach_record['effort']
    if effort['requested'] is not None and effort['ack'] == 'acknowledged':
        anchors.add(effort['requested'])
    if attach_record['native']['effort'] is not None:
        anchors.add(attach_record['native']['effort'])
    return anchors


def probe_feature(conn, thread_id):
    """READ-ONLY authoritative step_model_switching capability probe.

    Consults the server scope and the thread scope of ``feature/list``.
    Nothing is toggled: the process-wide runtime map
    (``experimentalFeature/enablement/set``) is never called; the state is
    honestly ``unknown`` when the probe is unavailable rather than guessed.
    """
    def read(scoped_id):
        try:
            return conn.feature_probe(scoped_id)
        except (at.Refusal, at.ProviderRejected):
            return {'state': 'unknown', 'stage': None, 'observed_at': _now()}

    server = read(None)
    thread = read(thread_id)
    if server['state'] == 'enabled' and thread['state'] == 'enabled':
        state, stage = 'enabled', thread['stage']
    elif 'disabled' in (server['state'], thread['state']):
        state = 'disabled'
        stage = thread['stage'] or server['stage']
    else:
        state, stage = 'unknown', None
    return {'state': state, 'stage': stage, 'observed_at': _now()}


# -- record helpers --------------------------------------------------------

def _fresh_context():
    return {'turn_id': '', 'turn_status': '', 'quiet': 0, 'wake': False,
            'seen_receipts': [], 'obsolete': 0}


def _fresh_auto_record(root, thread_id, ceiling, poll_interval, quiet_polls,
                       dwell, rpc_timeout):
    now = _now()
    return {
        'schema_version': AUTO_SCHEMA_VERSION, 'thread_id': thread_id,
        'workspace': str(root), 'route': at.ROUTE_DEFAULT, 'ceiling': ceiling,
        'enabled': False, 'suspended': '', 'suspended_at': '',
        'suspended_reason': '', 'observer_pid': 0, 'observer_started': '',
        'observer_seen_at': '', 'last_poll_at': '', 'last_apply_at': '',
        'last_cycle_error': '', 'poll_interval': float(poll_interval),
        'quiet_polls': int(quiet_polls), 'dwell': float(dwell),
        'rpc_timeout': float(rpc_timeout), 'resolutions': 0, 'reanchor': False,
        'stop_held': False,
        'feature': {'state': 'unknown', 'stage': None, 'observed_at': ''},
        'context': _fresh_context(), 'current': None, 'workers': [],
        'history': [], 'created_at': now, 'updated_at': now, 'stopped_at': '',
    }


def find_auto_record(root, thread_id=None):
    """The one controller record (optionally by exact thread id)."""
    if thread_id is not None:
        at._bounded(thread_id, cx.ID_BOUND, 'thread id')
        return load_auto_record(root, thread_id)
    directory = at._attach_dir_read(root)
    if directory is None:
        return None
    records = []
    try:
        names = sorted(os.listdir(directory))
    except OSError as exc:
        raise at.Refusal('attach state directory unavailable') from exc
    for name in names:
        if not name.startswith('auto-') or not name.endswith('.json'):
            continue
        if len(name.split('.')) > 2:
            continue
        path = directory / name
        if os.path.islink(path):
            raise at.Refusal('refusing unsafe automatic effort record '
                             '(symlink): ' + name)
        data = ml._read_owned_file(path, AUTO_STATE_BOUND)
        try:
            doc = json.loads(data)
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise at.Refusal('invalid automatic effort record: '
                             + name) from exc
        _validate_auto_record(doc)
        if _auto_name(doc['thread_id']) + '.json' != name:
            raise at.Refusal('misnamed automatic effort record: %s stores '
                             'thread %s; it is never repaired'
                             % (name, doc['thread_id']))
        if doc['workspace'] != str(root):
            raise at.Refusal('the automatic effort record %s was recorded '
                             'for another workspace (%s); it is never '
                             'repaired' % (name, doc['workspace']))
        records.append(doc)
        if len(records) > 8:
            raise at.Refusal('automatic effort record bound exceeded')
    if not records:
        return None
    if len(records) > 1:
        raise at.Refusal('multiple automatic effort controller records '
                         'exist; pass the exact --thread-id to select one')
    return records[0]


TRANSIENT_STATE_ERRORS = (
    'session state busy',
    'session lock failed',
    'unsafe state file',
    'state read failed',
    'durable state write failed',
    'state temp cleanup failed',
)


def _is_transient_state_refusal(exc):
    if not isinstance(exc, ml.Refusal):
        return False
    msg = str(exc)
    return any(token in msg for token in TRANSIENT_STATE_ERRORS)


def _format_cycle_error(exc):
    if _is_transient_state_refusal(exc):
        return at._bounded_utf8(
            'temporary state/lock refusal (retryable; controller remains '
            'active): ' + str(exc), 256)
    if isinstance(exc, lp.Refusal):
        return at._bounded_utf8(
            'temporary admission refusal (retryable; no mutating call): '
            + str(exc), 256)
    if isinstance(exc, at.ProviderRejected):
        return at._bounded_utf8(
            'unsupported transport or daemon rejection: ' + str(exc), 256)
    return at._bounded_utf8(str(exc), 256)


def _classify_condition(root, record, attach_record, alive):
    if not record['enabled']:
        return {'kind': 'disabled', 'retryable': False,
                'summary': 'automatic controller disabled'}
    if not alive:
        return {'kind': 'observer_dead', 'retryable': False,
                'summary': 'recorded observer process is not alive; '
                           'automatic effort is not running'}
    if lp.is_project_stop_active(root) or record['suspended'] == 'stop':
        return {'kind': 'stop', 'retryable': False,
                'summary': record['suspended_reason'] or 'project STOP active'}
    if record['suspended']:
        return {'kind': 'suspended', 'retryable': False,
                'summary': (record['suspended_reason']
                            or ('suspended (%s)' % record['suspended']))}
    last_err = record.get('last_cycle_error') or ''
    if ('temporary state/lock refusal' in last_err
            or 'temporary admission refusal' in last_err
            or 'admission refused' in last_err):
        return {'kind': 'temporary_refusal', 'retryable': True,
                'summary': last_err}
    if ((attach_record and attach_record['effort']['ack'] == 'uncertain'
         and attach_record['effort']['owner_acknowledged'] is None)
            or 'uncertain acknowledgement' in last_err
            or 'no completion receipt' in last_err):
        return {'kind': 'uncertain_outcome', 'retryable': False,
                'summary': (last_err or 'previous effort update '
                            'acknowledgement is uncertain')}
    if ((attach_record and attach_record['effort']['ack'] == 'unavailable')
            or any(token in last_err for token in (
                'unsupported transport', 'websocket', 'not reachable',
                'closed mid-RPC', 'does not advertise',
                'does not expose its native model', 'attach rpc timeout',
                'attach proxy'))):
        return {'kind': 'unsupported_transport', 'retryable': False,
                'summary': (last_err or 'transport or daemon effort update '
                            'unavailable')}
    if 'exact attempt evidence unavailable' in last_err:
        return {'kind': 'worker_unknown', 'retryable': True,
                'summary': last_err}
    if last_err:
        return {'kind': 'error', 'retryable': False, 'summary': last_err}
    return {'kind': 'ok', 'retryable': False,
            'summary': 'observing attached thread'}


def _suspend(root, record, kind, reason):
    record['suspended'] = kind
    record['suspended_at'] = _now()
    record['suspended_reason'] = at._bounded_utf8(reason, 256)
    try:
        aj_append(root, record['thread_id'], {
            'v': AJ_VERSION, 'kind': 'lifecycle', 'at': _now(),
            'thread_id': record['thread_id'], 'event': 'suspended',
            'detail': reason[:AJ_DETAIL_BOUND]})
    except (at.Refusal, ml.Refusal):
        record['suspended'] = 'journal_full'
        record['suspended_reason'] = ('the automatic effort journal cannot '
                                      'record: ' + reason[:128])


# -- one observer cycle ----------------------------------------------------

def _maybe_decide(record, facts):
    """Run the canonical policy; dedup identical decisions (no extra calls)."""
    decision = decide(record['context'], facts, record['quiet_polls'],
                      record['ceiling'])
    if decision is None:
        return None
    now = _now()
    current = record['current']
    if current is not None and current['effort'] == decision['effort'] \
            and current['signal'] == decision['signal']:
        return None
    record['current'] = dict(decision, at=now)
    record['history'].append({'at': now, 'effort': decision['effort'],
                              'signal': decision['signal'], 'ack': 'held'})
    record['history'] = record['history'][-HISTORY_BOUND:]
    return decision


def _settled(attach_record, effort):
    """A settled (requested, ack) pair is never re-sent (no extra calls).

    acknowledged and unavailable are terminal for that exact target; an
    uncertain acknowledgement without the owner resolution blocks any blind
    retry of the SAME target (a different target is a new attempt).
    """
    target = attach_record['effort']
    if target['requested'] != effort:
        return False
    if target['ack'] in ('acknowledged', 'unavailable'):
        return True
    if target['ack'] == 'uncertain' and target['owner_acknowledged'] is None:
        return 'blocked'
    return False


def _apply_due(root, record, attach_record, status):
    """True when the current decision still needs a (re)apply attempt.

    Computed WITHOUT any RPC from the settled target state, so a decision
    whose apply was deferred (dwell, admission window) is retried on later
    polls instead of vanishing behind the decision dedup, while settled
    pairs never re-send.
    """
    current = record['current']
    if current is None:
        return False
    effort = current['effort']
    if status == 'active':
        pending = attach_record['pending']
        return pending is None or pending['effort'] != effort
    settled = _settled(attach_record, effort)
    if settled == 'blocked':
        record['last_cycle_error'] = (
            'the previous update of %s has an uncertain acknowledgement '
            'that the owner has not resolved; no blind retry: verify in '
            'the TUI, then run unio lead-session auto resume' % effort)
        return False
    if settled is True:
        return False
    dangling = journal_dangling(root, record['thread_id'])
    if dangling is not None:
        record['last_cycle_error'] = (
            'settings attempt %d has no completion receipt; its outcome '
            'stays Unknown and blocks further updates until the owner '
            'resolves it with unio lead-session auto resume'
            % dangling['attempt'])
        return False
    return True


def _apply_decision(root, record, attach_record, conn, thread_id, decision,
                    status):
    """Apply one decision: queue while a turn runs, guarded setter at idle.

    Returns the history ack word. While the thread is active the choice is
    ONLY recorded as the attach record's pending choice (the running turn is
    never relabelled and no settings RPC happens); at an idle boundary the
    existing 0.5.33 guarded setter applies the concrete requested level with
    source 'auto' (intent journaled before the RPC; the capacity-bound
    refusal before any call is preserved).
    """
    effort = decision['effort']
    reason = 'auto: ' + decision['signal']
    # The caller holds the admission lease, which serializes every mutating
    # burst; re-load the attach record under its guard anyway so a stale
    # observer copy can never overwrite a concurrent owner pin or AUTO flag.
    with at._record_guard(root):
        fresh = at._load_record(root, thread_id)
        if fresh is None or fresh['detached'] or fresh['owner_pin'] is not None \
                or fresh['auto'] is not True:
            record['last_cycle_error'] = ('the attach record changed (owner '
                                          'pin or AUTO off) before the '
                                          'apply; skipped')
            return 'skipped'
        attach_record = fresh
    if status == 'active':
        if attach_record['pending'] is None or \
                attach_record['pending']['effort'] != effort:
            attach_record['pending'] = {'effort': effort, 'reason': reason,
                                        'updated_at': _now()}
            with at._record_guard(root):
                at._save_record(root, attach_record)
        return 'queued'
    settled = _settled(attach_record, effort)
    if settled is True:
        return 'skipped'
    if settled == 'blocked':
        record['last_cycle_error'] = (
            'the previous update of %s has an uncertain acknowledgement '
            'that the owner has not resolved; no blind retry: verify in '
            'the TUI, then run unio lead-session auto resume' % effort)
        return 'skipped'
    dangling = journal_dangling(root, thread_id)
    if dangling is not None:
        record['last_cycle_error'] = (
            'settings attempt %d has no completion receipt; its outcome '
            'stays Unknown and blocks further updates until the owner '
            'resolves it with unio lead-session auto resume'
            % dangling['attempt'])
        return 'skipped'
    # Advertisement honesty, exactly like the 0.5.33 phase path: no level
    # substitution; the thread's own model must advertise the level.
    reading = conn.read_loaded_thread(thread_id)
    model = reading['model']
    if not isinstance(model, str) or not model:
        record['last_cycle_error'] = ('the thread does not expose its '
                                      'native model; cannot verify that %s '
                                      'is advertised' % effort)
        return 'skipped'
    advertised = conn.read_model_efforts(model)
    if effort not in advertised:
        record['last_cycle_error'] = (
            'the native model does not advertise %s; no substitution '
            '(advertised: %s)' % (effort, ', '.join(advertised)))
        return 'skipped'
    ack, _code = at._apply_effort(root, conn, attach_record, thread_id,
                                  effort, 'auto', reason)
    at._observe_record_after_apply(conn, attach_record, thread_id)
    with at._record_guard(root):
        at._save_record(root, attach_record)
    record['last_apply_at'] = _now()
    return ack


def observe_cycle(root, record):
    """One bounded poll cycle; returns the updated record (not saved)."""
    thread_id = record['thread_id']
    record['last_cycle_error'] = ''
    attach_record = at._load_record(root, thread_id)
    if attach_record is None or attach_record['detached']:
        raise at.Refusal('the attach record for thread %s is missing or '
                         'detached; the observer goes down without '
                         'touching the thread' % thread_id)
    if lp.is_project_stop_active(root):
        if record['suspended'] != 'stop':
            _suspend(root, record, 'stop',
                     'project STOP active: no connection and no mutation '
                     'happens while STOP holds')
        record['stop_held'] = True
        record['last_cycle_error'] = ('project STOP is active: this cycle '
                                      'made no connection and no call')
        return record
    if record['suspended'] == 'stop':
        # STOP lifted: mutations stay paused until the explicit resume.
        if 'never auto-resumed' not in record['suspended_reason']:
            record['suspended_reason'] = (
                'STOP lifted; automation paused by STOP and never '
                'auto-resumed: run unio lead-session auto resume '
                '(explicit authority) to continue')
        record['stop_held'] = False
        return record
    if attach_record['owner_pin'] is not None:
        if record['suspended'] != 'owner':
            _suspend(root, record, 'owner',
                     'owner manual pin %s is active: automation stays '
                     'suspended until unio lead-session auto resume or '
                     'attach auto' % attach_record['owner_pin']['effort'])
        return _read_only_cycle(root, record, attach_record)
    if attach_record['auto'] is not True:
        if record['suspended'] != 'native':
            _suspend(root, record, 'native',
                     'the attach record AUTO flag is off (a native manual '
                     'change or owner manual was recorded): automation '
                     'stays suspended until the owner resumes explicitly')
        return _read_only_cycle(root, record, attach_record)
    if record['suspended']:
        return _read_only_cycle(root, record, attach_record)
    conn = GuardedConnection(at._connect(
        _transport_namespace(attach_record,
                             rpc_timeout=record['rpc_timeout']),
        attach_record))
    try:
        conn.initialize()
        reading = conn.read_loaded_thread(thread_id)
        latest = conn.read_latest_turn(thread_id)
        if record['reanchor']:
            # Explicit owner resume authority: re-anchor the observed native
            # value to the fresh reading (authority, never a retroactive
            # delivery claim). The save merges onto a FRESH record under the
            # guard so a concurrent owner pin is never overwritten.
            with at._record_guard(root):
                fresh_record = at._load_record(root, thread_id)
                if fresh_record is not None and not fresh_record['detached'] \
                        and fresh_record['owner_pin'] is None:
                    at._observe(fresh_record, reading)
                    at._save_record(root, fresh_record)
                    attach_record = fresh_record
            record['reanchor'] = False
        # Native manual precedence EVERY cycle: a fresh native reading
        # outside the anchors suspends automation and is never overwritten.
        anchors = _anchor_values(attach_record)
        fresh = reading['reasoning_effort']
        if anchors and (fresh is None or fresh not in anchors):
            with at._record_guard(root):
                fresh_record = at._load_record(root, thread_id)
                if fresh_record is not None and not fresh_record['detached']:
                    if fresh_record['owner_pin'] is None \
                            and fresh_record['auto']:
                        fresh_record['auto'] = False
                    fresh_record['native'] = {'effort': fresh,
                                              'updated_at': _now()}
                    at._save_record(root, fresh_record)
                    attach_record = fresh_record
            _suspend(root, record, 'native',
                     'native manual change detected (native requested '
                     'effort is now %r); automation never overwrites it'
                     % (fresh,))
            return record
        if record['feature']['state'] == 'unknown':
            feature = probe_feature(conn, thread_id)
            record['feature'] = {'state': feature['state'],
                                 'stage': feature['stage'],
                                 'observed_at': feature['observed_at']}
        scan = scan_attempts(root)
        record['workers'] = scan['workers']
        record['context']['obsolete'] = scan['obsolete']
        unknowns = [w for w in scan['workers'] if w['state'] == 'unknown']
        if unknowns and not record['last_cycle_error']:
            record['last_cycle_error'] = (
                'exact attempt evidence unavailable for %s: the outcome is '
                'Unknown (interrupted or unrecorded exit) and the automatic '
                'switches stay pending; no inference from generic log text'
                % ', '.join('%s/%s' % (w['task'], w['attempt_id'][:8])
                            for w in unknowns[:3]))
        seen = set(record['context']['seen_receipts'])
        new_wake = sorted({event['attempt_id'] for event in scan['events']}
                          - seen)
        facts = {
            'metadata_ok': reading['status_type'] in ('idle', 'active'),
            'status': reading['status_type'],
            'turn': latest,
            'new_wake': new_wake,
            'pending_effort': (attach_record['pending']['effort']
                               if attach_record['pending'] else None),
        }
        _maybe_decide(record, facts)
        if new_wake:
            # The wake was consumed by the policy: never re-woken by the same
            # exact attempt receipt.
            record['context']['seen_receipts'] = sorted(
                seen | set(new_wake))[-SEEN_BOUND:]
        current = record['current']
        applied = None
        if current is not None \
                and _apply_due(root, record, attach_record,
                              reading['status_type']):
            if record['last_apply_at'] and \
                    _epoch(record['last_apply_at']) + record['dwell'] \
                    > time.time():
                _observer_log(root, thread_id,
                              '%s apply deferred: dwell' % _now())
            else:
                decision_entry = {
                    'v': AJ_VERSION, 'kind': 'decision', 'at': _now(),
                    'thread_id': thread_id, 'effort': current['effort'],
                    'signal': current['signal'], 'applied': True}
                try:
                    _aj_check_room(root, thread_id, decision_entry)
                except (at.Refusal, ml.Refusal) as exc:
                    _suspend(root, record, 'journal_full',
                             'the automatic effort journal cannot record '
                             'this decision: no settings call is made; %s'
                             % exc)
                    record['last_poll_at'] = _now()
                    record['observer_seen_at'] = _now()
                    return record
                try:
                    policy_doc, lead_group, lease = lp.admit_lead(
                        root, expected_agent='codex', budget_label=None)
                    try:
                        applied = _apply_decision(root, record,
                                                  attach_record, conn,
                                                  thread_id, current,
                                                  reading['status_type'])
                    finally:
                        lease.release()
                except lp.Refusal as exc:
                    if lp.is_project_stop_active(root):
                        _suspend(root, record, 'stop',
                                 'project STOP active: no connection and no '
                                 'mutation happens while STOP holds')
                        record['stop_held'] = True
                        record['last_cycle_error'] = (
                            'project STOP is active: this cycle made no '
                            'further call')
                        return record
                    record['last_cycle_error'] = _format_cycle_error(exc)
                    applied = 'skipped'
                if record['history'] \
                        and record['history'][-1]['signal'] == \
                        current['signal'] \
                        and record['history'][-1]['effort'] == \
                        current['effort']:
                    record['history'][-1]['ack'] = applied or 'skipped'
                if applied in ('acknowledged', 'queued', 'unavailable',
                               'uncertain'):
                    try:
                        aj_append(root, thread_id, {
                            'v': AJ_VERSION, 'kind': 'decision', 'at': _now(),
                            'thread_id': thread_id, 'effort': current['effort'],
                            'signal': current['signal'],
                            'applied': applied in ('acknowledged', 'queued')})
                    except (at.Refusal, ml.Refusal) as exc:
                        _suspend(root, record, 'journal_full',
                                 'the automatic effort journal cannot record '
                                 'this decision: no further settings call is '
                                 'made; %s' % exc)
        elif reading['status_type'] == 'idle' and attach_record['pending']:
            # A consumed pending choice that is already the acknowledged
            # requested level: clear the queue (record-only, no RPC) on a
            # FRESH record copy under the guard.
            with at._record_guard(root):
                fresh_record = at._load_record(root, thread_id)
                if fresh_record is not None and not fresh_record['detached'] \
                        and fresh_record['pending'] \
                        and fresh_record['effort']['requested'] == \
                        fresh_record['pending']['effort'] \
                        and fresh_record['effort']['ack'] == 'acknowledged':
                    fresh_record['pending'] = None
                    at._save_record(root, fresh_record)
        record['last_poll_at'] = _now()
        record['observer_seen_at'] = _now()
    finally:
        conn.close()
    return record


def _read_only_cycle(root, record, attach_record):
    """Suspended cadence: metadata observation only, NEVER a mutation."""
    thread_id = record['thread_id']
    conn = GuardedConnection(at._connect(
        _transport_namespace(attach_record,
                             rpc_timeout=record['rpc_timeout']),
        attach_record))
    try:
        conn.initialize()
        reading = conn.read_loaded_thread(thread_id)
        latest = conn.read_latest_turn(thread_id)
        scan = scan_attempts(root)
        record['workers'] = scan['workers']
        record['context']['obsolete'] = scan['obsolete']
        if reading['status_type'] in ('idle', 'active') and latest:
            record['context']['turn_id'] = latest['id']
            record['context']['turn_status'] = latest['status']
        record['last_poll_at'] = _now()
        record['observer_seen_at'] = _now()
    except (at.Refusal, ml.Refusal) as exc:
        record['last_cycle_error'] = _format_cycle_error(exc)
    finally:
        conn.close()
    return record


# -- record merge (owner fields win over the observer's evidence) -----------

OWNER_FIELDS = ('enabled', 'suspended', 'suspended_at', 'suspended_reason',
                'resolutions', 'reanchor', 'dwell', 'quiet_polls',
                'poll_interval', 'rpc_timeout', 'observer_pid',
                'observer_started', 'stopped_at')


def _merge_record(disk, ours, start):
    """Owner authority wins only for fields the OWNER actually changed on
    disk since this cycle started; the observer's own evidence (including
    its stop/native suspensions) is otherwise kept."""
    merged = dict(ours)
    for key in OWNER_FIELDS:
        if disk[key] != start.get(key):
            merged[key] = disk[key]
    if not merged['enabled']:
        merged['observer_pid'] = 0
        merged['observer_started'] = ''
    return merged


# -- CLI controls -----------------------------------------------------------

def _emit(args, payload, human, exit_code=0):
    if getattr(args, 'json', False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(human)
    return exit_code


def _validate_settings(args):
    poll = float(args.poll_interval)
    if not POLL_INTERVAL_MIN <= poll <= POLL_INTERVAL_MAX:
        raise at.Refusal('--poll-interval must be %.2f..%.1f seconds'
                         % (POLL_INTERVAL_MIN, POLL_INTERVAL_MAX))
    quiet = int(args.quiet_polls)
    if not 1 <= quiet <= QUIET_POLLS_MAX:
        raise at.Refusal('--quiet-polls must be 1..%d' % QUIET_POLLS_MAX)
    dwell = float(args.dwell)
    if not 0.0 <= dwell <= DWELL_MAX:
        raise at.Refusal('--dwell must be 0..%.1f seconds' % DWELL_MAX)
    rpc_timeout = float(args.rpc_timeout or RPC_TIMEOUT_DEFAULT)
    if not 0.5 <= rpc_timeout <= 60.0:
        raise at.Refusal('--rpc-timeout must be 0.5..60 seconds')
    return poll, quiet, dwell, rpc_timeout


def _resolve_thread(root, args, attach_record):
    thread_id = getattr(args, 'thread_id', None)
    if thread_id is not None:
        at._bounded(thread_id, cx.ID_BOUND, 'thread id')
        if attach_record is not None \
                and attach_record['thread_id'] != thread_id:
            raise at.Refusal('another thread is already attached in this '
                             'workspace (%s); the automatic controller '
                             'manages the same attached thread only'
                             % attach_record['thread_id'])
        return thread_id
    if attach_record is None:
        raise at.Refusal('no active attach record in this workspace and '
                         'no --thread-id given; pass the exact --thread-id '
                         'of the already-loaded native thread')
    return attach_record['thread_id']


def cmd_start(root, args):
    """Start the opt-in automatic controller for ONE attached thread.

    The owner opt-in happens at an IDLE exact-session boundary of the SAME
    already-existing native thread: the attach record is reused when it
    exists, otherwise it is created here with ZERO settings calls (the
    thread must be loaded and idle; this command never resumes, starts,
    forks or creates a thread). Admission, duplicate ownership and the
    capability probe run BEFORE the observer child is spawned. The observer
    runs in its own process group; only it (and its short-lived proxy
    children) is ever signalled.
    """
    poll, quiet, dwell, rpc_timeout = _validate_settings(args)
    ceiling = args.ceiling or pe.DEFAULT_CEILING
    if ceiling not in pe.INTERFACE_EFFORTS:
        raise at.Refusal('ceiling must be low or xhigh in this first '
                         'adaptive interface: ' + str(ceiling))
    policy_doc, lead_group, lease = lp.admit_lead(
        root, expected_agent='codex', budget_label=None)
    try:
        at._refuse_active_managed_owner(root)
        attach_record = at._find_record(root, None)
        thread_id = _resolve_thread(root, args, attach_record)
        existing = find_auto_record(root, None)
        if existing is not None and existing['thread_id'] != thread_id:
            raise at.Refusal('the automatic controller is already recorded '
                             'for thread %s in this workspace; stop it with '
                             'unio lead-session auto stop first'
                             % existing['thread_id'])
        record = load_auto_record(root, thread_id)
        if record is not None and record['enabled'] and observer_alive(record):
            raise at.Refusal('the automatic controller for thread %s '
                             'is already running (observer pid %d); '
                             'stop it first with unio lead-session '
                             'auto stop' % (thread_id,
                                            record['observer_pid']))
        _aj_check_room(root, thread_id, {
            'v': AJ_VERSION, 'kind': 'lifecycle', 'at': _now(),
            'thread_id': thread_id, 'event': 'started',
            'detail': 'observer pid 999999999 (own process group; never the '
                      'shared daemon)'})
        if attach_record is None:
            # Observation attach at an IDLE boundary only; ZERO settings
            # calls; never relaxes into another thread.
            conn = at._connect(args)
            try:
                conn.initialize()
                loaded = conn.loaded_thread_ids()
                if thread_id not in loaded:
                    raise at.Refusal('the exact requested thread is not '
                                     'loaded in the shared daemon; the '
                                     'automatic controller never resumes or '
                                     'creates a thread')
                reading = conn.read_loaded_thread(thread_id)
                if reading['status_type'] == 'active':
                    raise at.Refusal('the thread has a running turn; the '
                                     'automatic controller is enabled at an '
                                     'idle exact-session boundary only; no '
                                     'turn was touched; retry when the TUI '
                                     'shows the thread idle')
                if reading['status_type'] != 'idle':
                    raise at.Refusal('the thread status is %s; the '
                                     'automatic controller requires an idle '
                                     'loaded thread'
                                     % reading['status_type'])
                now = _now()
                attach_record = {
                    'schema_version': at.SCHEMA_VERSION,
                    'thread_id': thread_id, 'workspace': str(root),
                    'route': at.ROUTE_DEFAULT,
                    'codex_binary': args.codex_binary or 'codex',
                    'sock': args.sock or '', 'ceiling': ceiling, 'auto': True,
                    'effort': {'requested': None, 'source': None,
                               'ack': None, 'owner_acknowledged': None,
                               'updated_at': ''},
                    'native': {'effort': reading['reasoning_effort'],
                               'updated_at': now},
                    'pending': None, 'owner_pin': None, 'created_at': now,
                    'updated_at': now, 'detached': False,
                    'detached_at': None,
                }
                at._save_record(root, attach_record)
                feature = probe_feature(conn, thread_id)
            finally:
                conn.close()
        else:
            ceiling = attach_record['ceiling']   # the persisted ceiling wins
            conn = at._connect(args, attach_record)
            try:
                conn.initialize()
                loaded = conn.loaded_thread_ids()
                if thread_id not in loaded:
                    raise at.Refusal('the attached thread is no longer '
                                     'loaded in the shared daemon; control '
                                     'refused without a fallback')
                reading = conn.read_loaded_thread(thread_id)
                if reading['status_type'] == 'active':
                    raise at.Refusal('the thread has a running turn; the '
                                     'automatic controller is enabled at an '
                                     'idle exact-session boundary only; no '
                                     'turn was touched')
                if reading['status_type'] != 'idle':
                    raise at.Refusal('the attached thread status is %s; '
                                     'the controller requires an idle thread'
                                     % reading['status_type'])
                feature = probe_feature(conn, thread_id)
            finally:
                conn.close()
        record = load_auto_record(root, thread_id)
        if record is None:
            record = _fresh_auto_record(root, thread_id, ceiling, poll,
                                        quiet, dwell, rpc_timeout)
        else:
            record['ceiling'] = ceiling
            record['poll_interval'] = poll
            record['quiet_polls'] = quiet
            record['dwell'] = dwell
            record['rpc_timeout'] = rpc_timeout
        if observer_alive(record):
            raise at.Refusal('the automatic controller for thread %s '
                             'is already running (observer pid %d); '
                             'stop it first with unio lead-session '
                             'auto stop' % (thread_id,
                                            record['observer_pid']))
        record['stopped_at'] = ''
        record['suspended'] = ''
        record['suspended_at'] = ''
        record['suspended_reason'] = ''
        record['enabled'] = True
        record['feature'] = {'state': feature['state'],
                             'stage': feature['stage'],
                             'observed_at': feature['observed_at']}
        record['observer_pid'] = 0
        record['observer_started'] = ''
        with _auto_guard(root):
            save_auto_record(root, record)
            observer = None
            try:
                observer = subprocess.Popen(
                    [sys.executable, '-B',
                     str(Path(__file__).resolve()), '--observe',
                     '--project', str(root), '--thread-id', thread_id,
                     '--poll-interval', repr(poll),
                     '--quiet-polls', str(quiet), '--dwell', repr(dwell),
                     '--rpc-timeout', repr(rpc_timeout)],
                    cwd=str(root), stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True, close_fds=True)
                time.sleep(SPAWN_GRACE_SECONDS)
                if observer.poll() is not None:
                    raise at.Refusal(
                        'the observer child exited immediately '
                        '(code %r); no controller was started; '
                        'check the attach record and thread state'
                        % observer.returncode)
                started = _proc_start_time(observer.pid)
                deadline = time.monotonic() + 1.0
                while started is None and time.monotonic() < deadline:
                    if observer.poll() is not None:
                        break
                    time.sleep(0.02)
                    started = _proc_start_time(observer.pid)
                if not started or observer.poll() is not None:
                    raise at.Refusal(
                        'the observer child failed launch acknowledgement; '
                        'no controller was started')
                record['observer_pid'] = observer.pid
                record['observer_started'] = started
                if not observer_alive(record):
                    raise at.Refusal(
                        'the observer child did not remain alive after '
                        'launch; no controller was started')
                save_auto_record(root, record)
                aj_append(root, thread_id, {
                    'v': AJ_VERSION, 'kind': 'lifecycle', 'at': _now(),
                    'thread_id': thread_id, 'event': 'started',
                    'detail': 'observer pid %d (own process group; never the '
                              'shared daemon)' % observer.pid})
            except BaseException:
                if observer is not None:
                    if observer.poll() is None:
                        _killpg(observer.pid, signal.SIGTERM)
                        deadline = time.monotonic() + WAIT_STOP_SECONDS
                        while (observer.poll() is None
                               and time.monotonic() < deadline):
                            time.sleep(0.02)
                        if observer.poll() is None:
                            _killpg(observer.pid, signal.SIGKILL)
                    try:
                        observer.wait(timeout=1.0)
                    except (OSError, subprocess.SubprocessError):
                        pass
                record['enabled'] = False
                record['observer_pid'] = 0
                record['observer_started'] = ''
                record['stopped_at'] = _now()
                try:
                    save_auto_record(root, record)
                except (at.Refusal, ml.Refusal):
                    pass
                raise
    finally:
        lease.release()
    payload = _status_payload(root, record, attach_record)
    human = ('auto start: controller started for thread %s at an idle '
             'boundary (observer pid %d, poll %.2fs, quiet-polls %d, '
             'ceiling %s; zero settings calls at start; effective Unknown)'
             % (thread_id, record['observer_pid'], poll, quiet, ceiling))
    return _emit(args, payload, human)


def _mode_label(record, alive=None):
    if not record['enabled']:
        return 'disabled'
    if alive is None:
        alive = observer_alive(record)
    if not alive:
        if record['suspended']:
            return 'observer dead (%s)' % record['suspended']
        return 'observer dead'
    if record['suspended']:
        return 'suspended (%s)' % record['suspended']
    return 'automatic'


def _status_payload(root, record, attach_record=None):
    if attach_record is None:
        try:
            attach_record = at._find_record(root, record['thread_id'])
        except at.Refusal:
            attach_record = None
    requested = None
    pending = None
    native = None
    auto_flag = None
    pin = None
    if attach_record is not None:
        requested = at._requested_view(attach_record)
        pending = dict(attach_record['pending']) \
            if attach_record['pending'] else None
        native = dict(attach_record['native'])
        auto_flag = attach_record['auto']
        pin = dict(attach_record['owner_pin']) \
            if attach_record['owner_pin'] else None
    current = record['current']
    alive = observer_alive(record)
    mode = _mode_label(record, alive=alive)
    condition = _classify_condition(root, record, attach_record, alive)
    return {
        'thread_id': record['thread_id'],
        'auto': {'enabled': bool(record['enabled'] and alive), 'mode': mode,
                 'suspended': record['suspended'] or None,
                 'suspended_reason': record['suspended_reason'] or None,
                 'observer': {'pid': record['observer_pid'],
                              'alive': alive,
                              'seen_at': record['observer_seen_at'] or None}},
        'mode': mode,
        'condition': condition,
        'requested': requested,
        'pending': pending,
        'native_observed': native,
        'attach_auto_flag': auto_flag,
        'owner_pin': pin,
        'current': dict(current) if current else None,
        'workers': [dict(item) for item in record['workers']],
        'feature': dict(record['feature']),
        'ceiling': record['ceiling'],
        'stop_active': lp.is_project_stop_active(root),
        'last_cycle_error': record['last_cycle_error'] or None,
        'resolutions': record['resolutions'],
        'effective': 'Unknown',
        'caution': AUTO_CAUTION,
    }


def _resolve_existing(root, args):
    record = find_auto_record(root, getattr(args, 'thread_id', None))
    if record is None:
        raise at.Refusal('no automatic effort controller record in this '
                         'workspace; start it with unio lead-session auto '
                         'start first')
    return record


def cmd_status(root, args):
    """Local-only controller view: zero proxy connections, zero daemon calls."""
    record = find_auto_record(root, getattr(args, 'thread_id', None))
    if record is None:
        payload = {
            'thread_id': getattr(args, 'thread_id', None),
            'auto': {'enabled': False, 'mode': 'disabled', 'suspended': None,
                     'observer': {'pid': 0, 'alive': False,
                                  'seen_at': None}},
            'mode': 'disabled',
            'condition': {'kind': 'disabled', 'retryable': False,
                          'summary': 'no automatic effort controller record'},
            'requested': None, 'pending': None, 'native_observed': None,
            'current': None, 'workers': [],
            'stop_active': lp.is_project_stop_active(root),
            'note': ('no automatic effort controller record in this '
                     'workspace; read-only inspect first, then auto start'),
            'effective': 'Unknown', 'caution': AUTO_CAUTION,
        }
        return _emit(args, payload,
                     'auto status: no automatic controller record (zero '
                     'calls; effective Unknown)')
    payload = _status_payload(root, record)
    current = record['current']
    requested = payload['requested'] or {}
    human = ('auto status: mode %s; requested %s (source %s, ack %s); '
             'pending %s; current %s; observer pid %d alive %s; effective '
             'Unknown'
             % (payload['mode'],
                requested.get('effort') or 'none',
                requested.get('source') or 'none',
                requested.get('ack') or 'none',
                payload['pending']['effort'] if payload['pending'] else 'none',
                ('%s (%s)' % (current['effort'], current['signal'])
                 if current else 'none'),
                record['observer_pid'], observer_alive(record)))
    return _emit(args, payload, human)


def cmd_stop(root, args):
    """Stop ONLY this controller's own observer process group."""
    record = _resolve_existing(root, args)
    thread_id = record['thread_id']
    outcome = stop_observer_process(record)
    with _auto_guard(root):
        fresh = load_auto_record(root, thread_id)
        if fresh is None:
            fresh = record
        fresh['enabled'] = False
        fresh['stopped_at'] = _now()
        fresh['observer_pid'] = 0
        fresh['observer_started'] = ''
        save_auto_record(root, fresh)
        try:
            aj_append(root, thread_id, {
                'v': AJ_VERSION, 'kind': 'lifecycle', 'at': _now(),
                'thread_id': thread_id, 'event': 'stopped',
                'detail': outcome[:AJ_DETAIL_BOUND]})
        except (at.Refusal, ml.Refusal):
            pass
    payload = _status_payload(root, fresh)
    payload['stop_outcome'] = outcome
    payload['note'] = ('the observer and its own proxy children stopped; '
                       'the shared daemon, the owner TUI, workers and the '
                       'attach record were never touched; the attached '
                       'session stays usable')
    human = ('auto stop: %s; the shared daemon and the owner TUI were '
             'never touched; the attach record stays active and usable'
             % outcome)
    return _emit(args, payload, human)


def cmd_manual(root, args):
    """Explicit owner manual override: suspend automatic mutations.

    Without --effort this is the automation suspend. With --effort it reuses
    the 0.5.33 owner manual override exactly (one bounded future-thread
    settings update, advertisement-checked, ceiling reported) and pins
    automatic selection off.
    """
    record = _resolve_existing(root, args)
    thread_id = record['thread_id']
    reason = at._bounded_reason(getattr(args, 'reason', None))
    if getattr(args, 'effort', None) is not None:
        acceptance = at.cmd_manual(root, args)
        with _auto_guard(root):
            fresh = load_auto_record(root, thread_id)
            if fresh is None:
                raise at.Refusal('the automatic effort record disappeared')
            fresh['suspended'] = 'owner'
            fresh['suspended_at'] = _now()
            fresh['suspended_reason'] = at._bounded_reason(
                reason or ('owner manual override %s' % args.effort))
            save_auto_record(root, fresh)
            try:
                aj_append(root, thread_id, {
                    'v': AJ_VERSION, 'kind': 'lifecycle', 'at': _now(),
                    'thread_id': thread_id, 'event': 'suspended',
                    'detail': 'owner manual override %s' % args.effort})
            except (at.Refusal, ml.Refusal):
                pass
        return acceptance
    with _auto_guard(root):
        fresh = load_auto_record(root, thread_id)
        if fresh is None:
            raise at.Refusal('the automatic effort record disappeared')
        fresh['suspended'] = 'owner'
        fresh['suspended_at'] = _now()
        fresh['suspended_reason'] = at._bounded_reason(
            reason or 'explicit owner suspend of automatic mutations')
        save_auto_record(root, fresh)
        try:
            aj_append(root, thread_id, {
                'v': AJ_VERSION, 'kind': 'lifecycle', 'at': _now(),
                'thread_id': thread_id, 'event': 'suspended',
                'detail': 'owner suspended automatic mutations'})
        except (at.Refusal, ml.Refusal):
            pass
    payload = _status_payload(root, fresh)
    payload['note'] = ('automatic mutations suspended by the owner; '
                       'observation continues read-only; resume with '
                       'unio lead-session auto resume (authority; never a '
                       'retroactive delivery claim)')
    human = ('auto manual: automatic mutations suspended (owner '
             'authority); the observer keeps observing read-only; '
             'effective Unknown')
    return _emit(args, payload, human)


def cmd_resume(root, args):
    """Explicit owner resume: AUTHORITY ONLY, never retroactive delivery.

    Re-enables the attach record AUTO flag (the 0.5.33 owner resolution),
    lifts the automation suspension and records a resolution so previously
    unknown attempts may be attempted again as NEW attempts. Earlier
    uncertain/unknown acknowledgements keep their receipts and records
    untouched. A re-anchor to the fresh native value happens at the next
    observer cycle.
    """
    record = _resolve_existing(root, args)
    thread_id = record['thread_id']
    if lp.is_project_stop_active(root):
        raise at.Refusal('project STOP is active: resume is authority only '
                         'while mutations stay gated; rerun auto resume '
                         'after STOP lifts')
    # The embedded attach-level emit is suppressed: resume reports its own
    # distinct payload instead of stacking two JSON documents.
    swallowed = io.StringIO()
    with contextlib.redirect_stdout(swallowed):
        at.cmd_auto(root, args)
    with _auto_guard(root):
        fresh = load_auto_record(root, thread_id)
        if fresh is None:
            raise at.Refusal('the automatic effort record disappeared')
        fresh['suspended'] = ''
        fresh['suspended_at'] = ''
        fresh['suspended_reason'] = ''
        fresh['resolutions'] = min(fresh['resolutions'] + 1, COUNTER_BOUND)
        fresh['reanchor'] = True
        if fresh['enabled'] and not observer_alive(fresh):
            fresh['enabled'] = False
            fresh['stopped_at'] = _now()
        save_auto_record(root, fresh)
        try:
            aj_append(root, thread_id, {
                'v': AJ_VERSION, 'kind': 'owner-resolution', 'at': _now(),
                'thread_id': thread_id,
                'acknowledged': 'owner acknowledged authority to continue; '
                                'delivery stays Unknown'})
            aj_append(root, thread_id, {
                'v': AJ_VERSION, 'kind': 'lifecycle', 'at': _now(),
                'thread_id': thread_id, 'event': 'resumed',
                'detail': 'automation resumed by owner authority'})
        except (at.Refusal, ml.Refusal):
            pass
    payload = _status_payload(root, fresh)
    payload['note'] = ('owner authority acknowledged: unresolved attempts '
                       'stay Unknown on their receipts and the same target '
                       'may be attempted again as a NEW attempt; a '
                       'same-value external manual intent may be '
                       'unobservable by these anchors - disclosed, not '
                       'proven')
    human = ('auto resume: automation resumed by owner authority (the '
             'native anchor is re-observed next cycle); delivery of any '
             'earlier Unknown attempt was never claimed')
    return _emit(args, payload, human)


def run(root, args):
    """Dispatch one ``unio lead-session auto`` control."""
    if args.control == 'start':
        return cmd_start(root, args)
    if args.control == 'status':
        return cmd_status(root, args)
    if args.control == 'stop':
        return cmd_stop(root, args)
    if args.control == 'manual':
        return cmd_manual(root, args)
    if args.control == 'resume':
        return cmd_resume(root, args)
    raise at.Refusal('unknown auto control: ' + str(args.control))


# -- the observer process ---------------------------------------------------

def _load_siblings():
    def load(name, filename):
        import importlib.util
        spec = importlib.util.spec_from_file_location(name,
                                                      HERE / filename)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    global ml, pe, lp, cx, at
    if at is not None:
        return
    ml = load('unio_managed_lead', 'managed-lead.py')
    pe = load('unio_lead_effort', 'lead-effort.py')
    cx = load('unio_lead_session_codex', 'lead-session-codex.py')
    lp = load('unio_lead_session_policy', 'lead-session-policy.py')
    at = load('unio_lead_session_attach', 'lead-session-attach.py')
    at.bind(ml, pe, lp, cx)
    bind(ml, pe, lp, cx, at)


_STOP = {'flag': False}


def _on_term(signum, frame):
    _STOP['flag'] = True


def _sleep_interruptible(seconds):
    deadline = time.monotonic() + seconds
    while not _STOP['flag'] and time.monotonic() < deadline:
        time.sleep(min(0.1, max(0.01, seconds / 4.0)))


def observer_main(argv=None):
    """The bounded observer loop (its own process, own process group).

    Each cycle is one observe_cycle poll; the record merge keeps owner
    authority (resume/manual/stop settings) winning over the observer's
    evidence. On disable/detach the observer exits by itself; it never
    signals anything else.
    """
    parser = argparse.ArgumentParser(
        prog='unio lead-session auto (observer)')
    parser.add_argument('--observe', action='store_true')
    parser.add_argument('--project', required=True)
    parser.add_argument('--thread-id', required=True)
    parser.add_argument('--poll-interval', type=float,
                        default=POLL_INTERVAL_DEFAULT)
    parser.add_argument('--quiet-polls', type=int,
                        default=QUIET_POLLS_DEFAULT)
    parser.add_argument('--dwell', type=float, default=DWELL_DEFAULT)
    parser.add_argument('--rpc-timeout', type=float,
                        default=RPC_TIMEOUT_DEFAULT)
    args = parser.parse_args(argv)
    _load_siblings()
    root = ml.safe_path(Path(args.project))
    thread_id = args.thread_id
    signal.signal(signal.SIGTERM, _on_term)
    signal.signal(signal.SIGINT, _on_term)
    last_poll_interval = float(args.poll_interval)
    while not _STOP['flag']:
        try:
            record = load_auto_record(root, thread_id)
        except ml.Refusal as exc:
            if _is_transient_state_refusal(exc):
                _observer_log(root, thread_id,
                              '%s temporary state refusal reading record: %s'
                              % (_now(), exc))
                _sleep_interruptible(last_poll_interval)
                continue
            _observer_log(root, thread_id,
                          '%s state refusal reading record: %s'
                          % (_now(), exc))
            return 1
        except at.Refusal as exc:
            _observer_log(root, thread_id,
                          '%s invalid auto record: %s' % (_now(), exc))
            return 1
        if record is not None:
            last_poll_interval = record['poll_interval']
        start = dict(record) if record is not None else {}
        if record is None or not record['enabled']:
            if record is not None:
                try:
                    with _auto_guard(root):
                        fresh = load_auto_record(root, thread_id)
                        if fresh is not None and fresh['enabled']:
                            fresh['enabled'] = False
                            fresh['observer_pid'] = 0
                            fresh['observer_started'] = ''
                            fresh['stopped_at'] = _now()
                            save_auto_record(root, fresh)
                except (at.Refusal, ml.Refusal):
                    pass
            _observer_log(root, thread_id, '%s observer disabled outside'
                          % _now())
            return 0
        try:
            observed = observe_cycle(root, record)
        except (at.Refusal, ml.Refusal, lp.Refusal) as exc:
            observed = record
            observed['last_cycle_error'] = _format_cycle_error(exc)
            observed['observer_seen_at'] = _now()
            if isinstance(exc, at.Refusal) and 'attach record' in str(exc):
                _observer_log(root, thread_id, '%s observer exit: %s'
                              % (_now(), exc))
                try:
                    with _auto_guard(root):
                        fresh = load_auto_record(root, thread_id)
                        if fresh is not None and fresh['enabled']:
                            fresh['enabled'] = False
                            fresh['observer_pid'] = 0
                            fresh['observer_started'] = ''
                            fresh['stopped_at'] = _now()
                            fresh['suspended_reason'] = at._bounded_utf8(
                                str(exc), 256)
                            save_auto_record(root, fresh)
                            try:
                                aj_append(root, thread_id, {
                                    'v': AJ_VERSION, 'kind': 'lifecycle',
                                    'at': _now(), 'thread_id': thread_id,
                                    'event': 'stopped',
                                    'detail': 'attach detached: observer '
                                              'exited by itself'})
                            except (at.Refusal, ml.Refusal):
                                pass
                except (at.Refusal, ml.Refusal) as guard_exc:
                    _observer_log(root, thread_id,
                                  '%s detach cleanup deferred: %s'
                                  % (_now(), guard_exc))
                    if _is_transient_state_refusal(guard_exc):
                        _sleep_interruptible(last_poll_interval)
                        continue
                return 0
        try:
            with _auto_guard(root):
                disk = load_auto_record(root, thread_id)
                if disk is not None:
                    save_auto_record(root, _merge_record(disk, observed,
                                                         start))
                else:
                    save_auto_record(root, observed)
        except (at.Refusal, ml.Refusal) as exc:
            _observer_log(root, thread_id, '%s record save failed: %s'
                          % (_now(), exc))
            if _is_transient_state_refusal(exc):
                _sleep_interruptible(observed['poll_interval'])
                continue
            return 1
        _sleep_interruptible(observed['poll_interval'])
    _observer_log(root, thread_id, '%s observer stopped by signal' % _now())
    return 0


if __name__ == '__main__':
    sys.exit(observer_main())
