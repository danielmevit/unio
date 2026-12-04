#!/usr/bin/env python3
# Unio — Copyright (C) 2026 damt.xyz and contributors
# SPDX-License-Identifier: Apache-2.0; see LICENSE and NOTICE.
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
- ``coord/reports/.owners/<worker>/<task>.own`` — the authoritative
  scoped ownership record (``schema_version: 1``, ``boot_id``, ``worker``,
  ``task``, ``shell_pid``/``shell_start``/``shell_sid``, optional
  ``provider_pid``/``provider_sid``/``provider_start``) written for BOTH
  foreground and background runs (plus optional public background
  ``coord/reports/<task>.own`` and ``coord/reports/<task>.pid``, always
  read nonblockingly as regular private files);
- ``coord/retries/<task>/state.json`` — the native attempt ledger
  (``latest: {worker: {id: <32-hex attempt id>, pending, failed}}``),
  checked for each scoped active or watched attempt (never truncated by
  scanning hundreds of old task directories);
- ``coord/results/<worker>/<task>.attempts/<attempt_id>.json`` — the
  immutable per-attempt terminal receipt (``state`` succeeded/failed plus
  ``exit_code``). A valid receipt for a watched or current exact attempt
  id wakes XHIGH once per generation; a receipt for a superseded attempt id
  is obsolete and ignored; an active attempt without a receipt and without
  verified live ownership (wrong boot, dead process, nonregular PID file,
  stale or ambiguous evidence) is Unknown and never triggers LOW waiting
  or XHIGH wake — never inferred from generic log text. An exit code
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
  read-only ``experimentalFeature/list`` probe, the read-only local attempt-ledger scan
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
OWNER_LIMIT = 4096
OWNER_DIRS_BOUND = 4096
ACTIVE_OWNERS_BOUND = 64
REPORTS_ENTRIES_BOUND = 20000
WATCHED_BOUND = 32
OBSERVER_LOG_BOUND = 64 * 1024
WAIT_STOP_SECONDS = 2.0
SPAWN_GRACE_SECONDS = 0.5
AUTO_STATE_BOUND = 65536
AJ_ENTRIES_BOUND = 256
AJ_BYTES_BOUND = 65536
ATTEMPT_ID = re.compile(r'[0-9a-f]{32}')
BOOT_ID = re.compile(
    r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
IDENT = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')
PID_LINE = re.compile(rb'[1-9][0-9]{0,8}\n?')
OWNER_KEYS = frozenset((
    'schema_version', 'boot_id', 'worker', 'task', 'shell_pid', 'shell_start',
    'shell_sid', 'provider_pid', 'provider_sid', 'provider_start'))
DEAD_STATES = ('Z', 'X', 'x')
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
    - a NEW matching exact-attempt terminal receipt wakes XHIGH for the
      next substantive turn (clamped to the ceiling). The wake is
      latched: it survives routine active turns, turns missed between
      polls, apply deferrals, nonacknowledged native results and stale
      pending choices, and retires ONLY after the wake target is
      concretely acknowledged through a FRESH matching idle native
      reading AND a subsequent turn boundary is observed; a stale
      acknowledged pair never arms or retires the latch;
    - a running substantive turn is never relabelled, and a routine
      active or unseen turn never queues or emits XHIGH on its own: mere
      activity only resets the quiet count;
    - a queued pending choice is consumed at an idle boundary (a pending
      field is intent only; it is never consumed while a latched wake is
      outstanding, so a stale pending LOW can never erase the XHIGH);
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
    wake_ack_before_observation = context['wake_ack']
    if context['wake'] and not context['wake_ack'] \
            and facts['status'] == 'idle' \
            and facts['native_fresh'] == clamp_ceiling('xhigh', ceiling) \
            and facts['native_requested'] == clamp_ceiling('xhigh', ceiling) \
            and facts['native_ack'] == 'acknowledged' \
            and context.get('wake_at', '') != '':
        # A matching idle native reading and acknowledged requested setting
        # confirm application; timestamps do not invalidate that evidence.
        # An empty legacy wake age remains a conservative anchor. The
        # queued choice or setter outcome alone is intent, never application.
        context['wake_ack'] = True

    def adopt_boundary(turn_status):
        # A turn boundary: adopt the metadata and reset the quiet count.
        # A wake armed on this observation cannot retire at this boundary.
        context['turn_status'] = turn_status
        context['quiet'] = 0
        if (context['wake'] and context['wake_ack']
                and wake_ack_before_observation):
            context['wake'] = False
            context['wake_ack'] = False
            context['wake_at'] = ''

    if facts['new_wake']:
        context['quiet'] = 0
        context['wake'] = True
        context['wake_ack'] = False   # a fresh receipt re-arms the latch
        context['wake_at'] = _now()   # the acknowledgement must postdate it
        return xhigh('attempt_terminal_wake',
                     'exact registered native attempt(s) %s reached an '
                     'immutable terminal receipt; XHIGH is selected before '
                     'the next substantive continuation (the attempt exit '
                     'is reported, never treated as accepted delivery)'
                     % ','.join(sorted(facts['new_wake'])[:4]))
    if running:
        # Mere activity is never evidence that substantive work is due: a
        # routine active turn never emits or queues XHIGH, and the running
        # turn is never relabelled (the latched wake is preserved).
        if turn is not None and turn['id'] != context['turn_id']:
            context['turn_id'] = turn['id']
            adopt_boundary('inProgress')
        return None
    if status != 'idle':
        return None
    if turn is not None and turn['id'] != context['turn_id']:
        # A different turn appeared between polls: adopt it and hold (its
        # evidence was never observed, so it is never classified as
        # routine); a wake missed between polls is not consumed.
        context['turn_id'] = turn['id']
        adopt_boundary(turn['status'])
        return None
    if turn is not None and turn['status'] in TERMINAL_TURN_STATUSES \
            and turn['status'] != context['turn_status']:
        # A just-observed terminal boundary: start the quiet count; an
        # acknowledged wake retires here at the earliest.
        adopt_boundary(turn['status'])
        return None
    if facts['pending_effort'] is not None and not context['wake']:
        return {'effort': clamp_ceiling(facts['pending_effort'], ceiling),
                'signal': 'pending_consumed',
                'reason': 'the queued pending choice is consumed at this '
                          'idle boundary (intent only; it never retires a '
                          'latched wake)'}
    if context['wake']:
        return None   # hold XHIGH until the acknowledged native application
                      # retires the latched wake at a later turn boundary
    if not facts.get('waiting_verified'):
        context['quiet'] = 0
        return None
    if context['turn_status'] == 'completed':
        context['quiet'] += 1
        if context['quiet'] >= quiet_polls:
            return low('quiet_wait',
                       'idle and quiet for %d consecutive polls after a '
                       'known completed turn with a verified currently '
                       'waiting attempt linked to this attached owner and '
                       'workspace: selecting LOW for the next idle apply'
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
                          'wake_ack', 'wake_at', 'seen_receipts',
                          'obsolete', 'watched'))
LEGACY_CONTEXT_KEYS = CONTEXT_KEYS - frozenset(('watched', 'wake_ack',
                                                'wake_at'))
PRE_WAKE_ACK_CONTEXT_KEYS = CONTEXT_KEYS - frozenset(('wake_ack',
                                                      'wake_at'))
PRE_WAKE_AT_CONTEXT_KEYS = CONTEXT_KEYS - frozenset(('wake_at',))
WATCHED_KEYS = frozenset(('task', 'worker', 'attempt_id', 'state', 'woken'))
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
    if isinstance(context, dict) and set(context) == LEGACY_CONTEXT_KEYS:
        context['watched'] = []
    if isinstance(context, dict) and set(context) == PRE_WAKE_ACK_CONTEXT_KEYS:
        context['wake_ack'] = False
    if isinstance(context, dict) and set(context) == PRE_WAKE_AT_CONTEXT_KEYS:
        context['wake_at'] = ''
    if not isinstance(context, dict) or set(context) != CONTEXT_KEYS:
        refuse()
    if context['turn_status'] not in CONTEXT_STATUSES:
        refuse()
    try:
        _bounded_or_empty(context['turn_id'], cx.ID_BOUND, 'turn id')
    except at.Refusal:
        refuse()
    try:
        _bounded_or_empty(context['wake_at'], 32, 'wake timestamp')
    except at.Refusal:
        refuse()
    for key in ('quiet', 'obsolete'):
        if type(context.get(key)) is not int \
                or not 0 <= context[key] <= COUNTER_BOUND:
            refuse()
    if type(context.get('wake')) is not bool:
        refuse()
    if type(context.get('wake_ack')) is not bool:
        refuse()
    seen = context.get('seen_receipts')
    if not isinstance(seen, list) or len(seen) > SEEN_BOUND:
        refuse()
    for item in seen:
        if not isinstance(item, str) or ATTEMPT_ID.fullmatch(item) is None:
            refuse()
    watched = context.get('watched')
    if not isinstance(watched, list) or len(watched) > WATCHED_BOUND:
        refuse()
    for item in watched:
        if not isinstance(item, dict) or set(item) != WATCHED_KEYS:
            refuse()
        try:
            _ident(item['task'], 'task')
            _ident(item['worker'], 'worker')
        except at.Refusal:
            refuse()
        if not isinstance(item['attempt_id'], str) \
                or ATTEMPT_ID.fullmatch(item['attempt_id']) is None:
            refuse()
        if item['state'] not in WORKER_STATES:
            refuse()
        if type(item.get('woken')) is not bool:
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
        if item['state'] not in WORKER_STATES:
            refuse()
        _ident(item['task'], 'task')
        if item['worker'] != '' or item['state'] in ('running', 'terminal'):
            _ident(item['worker'], 'worker')
        if (not isinstance(item['attempt_id'], str)
                or ((item['attempt_id'] != ''
                     or item['state'] in ('running', 'terminal'))
                    and ATTEMPT_ID.fullmatch(item['attempt_id']) is None)):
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

def _strict_json_loads(data):
    """Parse UTF-8 JSON strictly, rejecting duplicate keys and non-finite numbers."""
    def _pairs(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError('duplicate key: ' + str(key))
            obj[key] = value
        return obj

    def _bad_const(_value):
        raise ValueError('nonfinite JSON constant')

    text = data.decode('utf-8') if isinstance(data, (bytes, bytearray)) else data
    return json.loads(text, object_pairs_hook=_pairs, parse_constant=_bad_const)


def _read_regular_bytes(path, bound, require_private=True, require_owner=True):
    """Nonblocking bounded read of one regular singly-linked file."""
    try:
        safe = ml.safe_path(path)
    except ml.Refusal as exc:
        return ('unsafe', str(exc))
    try:
        fd = os.open(safe, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                     | os.O_CLOEXEC)
    except FileNotFoundError:
        return ('missing', None)
    except OSError as exc:
        return ('unreadable', str(exc))
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return ('nonregular', 'not a regular file')
        if st.st_nlink != 1:
            return ('unsafe', 'hardlinked file')
        if require_owner and st.st_uid != os.getuid():
            return ('unsafe', 'foreign owner')
        if require_private and (st.st_mode & 0o077):
            return ('unsafe', 'permissions not private')
        if st.st_size > bound:
            return ('over_bound', 'file exceeds size bound')
        chunks = []
        total = 0
        while total <= bound:
            chunk = os.read(fd, bound + 1 - total)
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        if total > bound:
            return ('over_bound', 'file exceeds size bound')
        return ('ok', b''.join(chunks))
    except OSError as exc:
        return ('unreadable', str(exc))
    finally:
        os.close(fd)


def _read_json_file(path, bound, require_private=True, require_owner=True):
    """Bounded strict JSON read of one local evidence file.

    Returns (status, value) where status is 'ok', 'missing', 'malformed',
    'nonregular', 'unsafe', 'unreadable', or 'over_bound'.
    """
    status, data = _read_regular_bytes(path, bound,
                                       require_private=require_private,
                                       require_owner=require_owner)
    if status != 'ok':
        return (status, data)
    try:
        return ('ok', _strict_json_loads(data))
    except (ValueError, UnicodeError, RecursionError) as exc:
        return ('malformed', str(exc))


def _pid_ok(value):
    return type(value) is int and 1 < value <= 999999999


def _tick_ok(value):
    return type(value) is int and 0 <= value <= 2 ** 63


def _current_boot():
    status, data = _read_regular_bytes(
        Path('/proc/sys/kernel/random/boot_id'), 128,
        require_private=False, require_owner=False)
    if status != 'ok':
        return None
    try:
        text = data.decode('ascii').strip()
    except UnicodeError:
        return None
    return text if BOOT_ID.fullmatch(text) else None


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
    path = root / 'coord' / 'results' / worker / (task + '.attempts') \
        / (attempt_id + '.json')
    status, doc = _read_json_file(path, AUTO_STATE_BOUND, require_private=True)
    if status == 'missing':
        return None
    if status != 'ok' or not isinstance(doc, dict):
        return 'unproved'
    if (type(doc.get('schema_version')) is not int
            or doc['schema_version'] != 1 or doc.get('worker') != worker
            or doc.get('task') != task or doc.get('attempt_id') != attempt_id
            or doc.get('state') not in ('succeeded', 'failed')
            or type(doc.get('exit_code')) is not int
            or not 0 <= doc['exit_code'] <= 255):
        return 'unproved'
    return doc


def _proc_stat_detail(pid):
    """('ok', (state, start_ticks, sid, uid)) | ('absent', None) | ('unproved', None)."""
    if not _pid_ok(pid):
        return ('absent', None)
    try:
        fd = os.open('/proc/%d/stat' % pid,
                     os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except (FileNotFoundError, ProcessLookupError):
        return ('absent', None)
    except OSError:
        return ('unproved', None)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return ('unproved', None)
        raw = os.read(fd, 4096)
    except OSError:
        return ('unproved', None)
    finally:
        os.close(fd)
    close = raw.rfind(b')')
    if close < 0:
        return ('unproved', None)
    rest = raw[close + 2:].split()
    if len(rest) < 20:
        return ('unproved', None)
    try:
        return ('ok', (rest[0].decode('ascii', 'replace'), int(rest[19]),
                       int(rest[3]), st.st_uid))
    except ValueError:
        return ('unproved', None)


def _proc_stat(pid):
    """(state, start ticks, session id) from /proc, or None."""
    status, info = _proc_stat_detail(pid)
    if status != 'ok':
        return None
    return info[:3]


def _proc_identity(pid, start, sid):
    """'live', 'absent', 'reused', or 'unproved' for one recorded process."""
    if pid is None:
        return 'absent'
    status, info = _proc_stat_detail(pid)
    if status == 'absent':
        return 'absent'
    if status != 'ok':
        return 'unproved'
    state, proc_start, proc_sid, uid = info
    if proc_start != start:
        return 'reused'
    if state in DEAD_STATES:
        return 'absent'
    if uid != os.getuid() or proc_sid != sid:
        return 'reused'
    return 'live'


def _load_owner_record(path, expected_worker=None, expected_task=None):
    """Read and strictly validate one 0.5.34 ownership record."""
    status, doc = _read_json_file(path, OWNER_LIMIT, require_private=True)
    if status != 'ok':
        return (status, doc)
    if (not isinstance(doc, dict) or set(doc) != OWNER_KEYS
            or type(doc.get('schema_version')) is not int
            or doc['schema_version'] != 1):
        return ('malformed', 'ownership schema invalid')
    if not isinstance(doc.get('boot_id'), str) \
            or BOOT_ID.fullmatch(doc['boot_id']) is None:
        return ('malformed', 'ownership boot_id invalid')
    if (not isinstance(doc.get('worker'), str)
            or IDENT.fullmatch(doc['worker']) is None
            or not isinstance(doc.get('task'), str)
            or IDENT.fullmatch(doc['task']) is None):
        return ('malformed', 'ownership worker/task invalid')
    if expected_worker is not None and doc['worker'] != expected_worker:
        return ('malformed', 'ownership worker mismatch')
    if expected_task is not None and doc['task'] != expected_task:
        return ('malformed', 'ownership task mismatch')
    if not _pid_ok(doc.get('shell_pid')) or not _pid_ok(doc.get('shell_sid')) \
            or not _tick_ok(doc.get('shell_start')):
        return ('malformed', 'ownership shell identity invalid')
    provider = (doc.get('provider_pid'), doc.get('provider_sid'),
                doc.get('provider_start'))
    if provider != (None, None, None):
        if not (_pid_ok(provider[0]) and provider[0] == provider[1]
                and _tick_ok(provider[2])
                and provider[1] != doc['shell_sid']):
            return ('malformed', 'ownership provider identity invalid')
    return ('ok', doc)


def _same_owner(a, b):
    return all(a[k] == b[k] for k in (
        'boot_id', 'worker', 'task', 'shell_pid', 'shell_start', 'shell_sid'))


def _load_retry_state(root, task):
    path = root / 'coord' / 'retries' / task / 'state.json'
    status, doc = _read_json_file(path, AUTO_STATE_BOUND,
                                  require_private=False)
    if status != 'ok':
        return (status, doc)
    if (not isinstance(doc, dict) or type(doc.get('schema_version')) is not int
            or doc['schema_version'] != 1 or doc.get('task') != task
            or not isinstance(doc.get('latest'), dict)):
        return ('malformed', 'retry ledger malformed')
    return ('ok', doc)


def _result_doc_terminal(root, worker, task, attempt_id):
    """True if the canonical result doc for this exact attempt already ended."""
    path = root / 'coord' / 'results' / worker / (task + '.json')
    status, doc = _read_json_file(path, AUTO_STATE_BOUND,
                                  require_private=False)
    if status != 'ok' or not isinstance(doc, dict):
        return False
    if doc.get('attempt_id') != attempt_id:
        return False
    proc = doc.get('process')
    return isinstance(proc, dict) and proc.get('state') in ('succeeded',
                                                            'failed')


def _verify_live_ownership(root, worker, task, scoped_own, boot):
    """Verify boot_id, public/pid consistency (nonblocking), and /proc identity.

    Returns (state, reason) where state is 'live', 'unknown', 'ambiguous', or
    'malformed'. Foreground runs have only scoped ownership; background runs
    also have matching public .own and .pid files. Any nonregular PID file
    is rejected without blocking and exposed as malformed/Unknown.
    """
    if boot is None:
        return ('unknown', 'kernel boot id is unavailable')
    if scoped_own['boot_id'] != boot:
        return ('unknown', 'ownership boot_id does not match current boot')
    pub_own_path = root / 'coord' / 'reports' / (task + '.own')
    pub_status, pub_val = _load_owner_record(pub_own_path, expected_task=task)
    if pub_status not in ('missing', 'ok'):
        return ('malformed' if pub_status in ('malformed', 'nonregular',
                                              'unsafe', 'over_bound')
                else 'unknown',
                'public ownership for %s is %s' % (task, pub_status))
    pid_path = root / 'coord' / 'reports' / (task + '.pid')
    pid_status, pid_val = _read_regular_bytes(pid_path, 32,
                                              require_private=True)
    if pub_status == 'ok':
        if pub_val['worker'] == worker:
            if not _same_owner(pub_val, scoped_own):
                return ('ambiguous',
                        'public and scoped ownership conflict for %s/%s'
                        % (worker, task))
            if pid_status != 'ok':
                return ('malformed' if pid_status in ('nonregular', 'unsafe',
                                                      'over_bound')
                        else 'unknown',
                        'background pid file for %s is %s' % (task, pid_status))
            if PID_LINE.fullmatch(pid_val) is None:
                return ('malformed', 'background pid file for %s malformed' % task)
            if int(pid_val) != scoped_own['shell_pid']:
                return ('unknown', 'background pid mismatch for %s' % task)
    else:
        if pid_status != 'missing':
            if pid_status != 'ok':
                return ('malformed' if pid_status in ('nonregular', 'unsafe',
                                                      'over_bound')
                        else 'unknown',
                        'pid file for %s is %s' % (task, pid_status))
            if PID_LINE.fullmatch(pid_val) is None:
                return ('malformed', 'pid file for %s malformed' % task)
            if int(pid_val) != scoped_own['shell_pid']:
                return ('unknown',
                        'pid file for %s has no matching public owner' % task)
    shell = _proc_identity(scoped_own['shell_pid'], scoped_own['shell_start'],
                           scoped_own['shell_sid'])
    provider = (
        _proc_identity(scoped_own['provider_pid'],
                       scoped_own['provider_start'],
                       scoped_own['provider_sid'])
        if scoped_own['provider_pid'] is not None else 'absent')
    if 'live' in (shell, provider):
        return ('live', None)
    if 'unproved' in (shell, provider):
        return ('unknown', 'owner process identity unproved for %s/%s'
                % (worker, task))
    return ('unknown', 'owner process not live (%s/%s)' % (worker, task))


def _count_obsolete_receipts(root, worker, task, current_id):
    try:
        attempts_dir = ml.safe_path(root / 'coord' / 'results' / worker
                                    / (task + '.attempts'))
    except ml.Refusal:
        return 0
    try:
        names = sorted(os.listdir(attempts_dir))
    except OSError:
        return 0
    obsolete = 0
    for name in names[:ATTEMPT_FILES_BOUND]:
        if not name.endswith('.json'):
            continue
        attempt_id = name[:-5]
        if attempt_id == current_id or ATTEMPT_ID.fullmatch(attempt_id) is None:
            continue
        old = _receipt(root, worker, task, attempt_id)
        if isinstance(old, dict):
            obsolete += 1
    return obsolete


def _discover_active_controls(root):
    """Discover active ownership/pid files without scanning old retry dirs.

    Returns (active_pairs, public_owns, public_pids, over_bound, issues).
    """
    active_pairs = {}
    public_owns = {}
    public_pids = {}
    over_bound = False
    issues = []

    reports_dir = root / 'coord' / 'reports'
    try:
        reports_safe = ml.safe_path(reports_dir)
    except ml.Refusal:
        return active_pairs, public_owns, public_pids, True, [
            'reports directory path is unsafe (symlink)']
    if reports_safe.exists():
        try:
            if not stat.S_ISDIR(os.lstat(reports_safe).st_mode):
                return active_pairs, public_owns, public_pids, True, [
                    'reports path is not a directory']
            with os.scandir(reports_safe) as entries:
                for count, entry in enumerate(entries):
                    if count >= REPORTS_ENTRIES_BOUND:
                        over_bound = True
                        issues.append('reports directory exceeds scan bound')
                        break
                    name = entry.name
                    if name.endswith('.own'):
                        task = name[:-4]
                        if IDENT.fullmatch(task) is not None:
                            public_owns[task] = reports_safe / name
                            if len(public_owns) > ACTIVE_OWNERS_BOUND:
                                over_bound = True
                                issues.append('active public ownership files '
                                              'exceed bound')
                                break
                    elif name.endswith('.pid'):
                        task = name[:-4]
                        if IDENT.fullmatch(task) is not None:
                            public_pids[task] = reports_safe / name
                            if len(public_pids) > ACTIVE_OWNERS_BOUND:
                                over_bound = True
                                issues.append('active pid files exceed bound')
                                break
        except OSError as exc:
            over_bound = True
            issues.append('reports directory unreadable: %s' % exc)

    owners_root = reports_dir / '.owners'
    try:
        owners_safe = ml.safe_path(owners_root)
    except ml.Refusal:
        over_bound = True
        issues.append('scoped ownership directory path is unsafe (symlink)')
        return active_pairs, public_owns, public_pids, over_bound, issues
    if owners_safe.exists():
        try:
            if not stat.S_ISDIR(os.lstat(owners_safe).st_mode):
                over_bound = True
                issues.append('scoped ownership path is not a directory')
                return active_pairs, public_owns, public_pids, over_bound, issues
            with os.scandir(owners_safe) as w_entries:
                for w_count, w_entry in enumerate(w_entries):
                    if w_count >= OWNER_DIRS_BOUND:
                        over_bound = True
                        issues.append('scoped ownership worker directories '
                                      'exceed bound')
                        break
                    worker = w_entry.name
                    if worker.startswith('.') or IDENT.fullmatch(worker) is None:
                        continue
                    try:
                        if w_entry.is_symlink():
                            over_bound = True
                            issues.append('scoped ownership worker path %s is '
                                          'a symlink' % worker)
                            continue
                        if not w_entry.is_dir(follow_symlinks=False):
                            continue
                    except OSError:
                        over_bound = True
                        issues.append('scoped ownership worker dir %s '
                                      'unreadable' % worker)
                        continue
                    w_dir = owners_safe / worker
                    try:
                        with os.scandir(w_dir) as t_entries:
                            for t_entry in t_entries:
                                name = t_entry.name
                                if not name.endswith('.own'):
                                    continue
                                task = name[:-4]
                                if IDENT.fullmatch(task) is None:
                                    continue
                                active_pairs[(worker, task)] = w_dir / name
                                if len(active_pairs) > ACTIVE_OWNERS_BOUND:
                                    over_bound = True
                                    issues.append('active scoped ownership '
                                                  'files exceed bound')
                                    return (active_pairs, public_owns,
                                            public_pids, over_bound, issues)
                    except OSError as exc:
                        over_bound = True
                        issues.append('scoped ownership dir %s unreadable: %s'
                                      % (worker, exc))
        except OSError as exc:
            over_bound = True
            issues.append('scoped ownership directory unreadable: %s' % exc)

    return active_pairs, public_owns, public_pids, over_bound, issues


def scan_attempts(root, watched=(), seen_receipts=()):
    """Read-only scan of scoped ownership, watched generations and receipts.

    Discovers active runs from ``coord/reports/.owners/<worker>/<task>.own``
    (both foreground and background) plus public ``coord/reports/<task>.own``/
    ``.pid`` and previously watched active attempts — independent of the many
    old task directories in ``coord/retries/``. Returns::

        {'events': [...], 'workers': [...], 'obsolete': int,
         'watched': [...], 'active_ids': set(...), 'waiting_verified': bool,
         'over_bound': bool, 'issues': [...]}

    Nothing is written or signalled; stale, unresolved, ambiguous, malformed
    or over-bound evidence exposes Unknown and never enables LOW waiting.
    """
    result = {
        'events': [], 'workers': [], 'obsolete': 0, 'watched': [],
        'active_ids': set(), 'waiting_verified': False, 'over_bound': False,
        'issues': [],
    }
    boot = _current_boot()
    if boot is None:
        result['issues'].append('kernel boot_id unavailable')
    (active_pairs, public_owns, public_pids,
     over_bound, disc_issues) = _discover_active_controls(root)
    result['over_bound'] = over_bound
    result['issues'].extend(disc_issues)

    seen_set = set(seen_receipts or ())
    watched_map = {}
    for w in watched or ():
        watched_map[(w['worker'], w['task'], w['attempt_id'])] = dict(w)

    next_watched = {}
    emitted_events = set()
    handled_pairs = set()
    covered_tasks = set()

    def add_worker(task, worker, attempt_id, state, exit_code=None):
        result['workers'].append({
            'task': task, 'worker': worker, 'attempt_id': attempt_id,
            'state': state, 'exit_code': exit_code, 'at': _now()})

    def add_watched(task, worker, attempt_id, state, woken):
        key = (worker, task, attempt_id)
        existing = watched_map.get(key)
        woken_val = bool(woken or (existing and existing.get('woken'))
                         or attempt_id in seen_set)
        next_watched[key] = {
            'task': task, 'worker': worker, 'attempt_id': attempt_id,
            'state': state, 'woken': woken_val}

    # 1. Inspect previously watched generations that no longer have a live
    #    scoped .own (or where the ledger moved on / receipt arrived).
    for key in sorted(watched_map):
        w = watched_map[key]
        worker, task, w_id = w['worker'], w['task'], w['attempt_id']
        covered_tasks.add(task)
        receipt = _receipt(root, worker, task, w_id)
        if receipt == 'unproved':
            add_worker(task, worker, w_id, 'malformed')
            result['issues'].append('malformed receipt for %s/%s'
                                    % (task, w_id[:8]))
            add_watched(task, worker, w_id, 'malformed', w.get('woken', False))
            handled_pairs.add((worker, task))
            continue
        if isinstance(receipt, dict):
            if w_id not in seen_set and not w.get('woken'):
                emitted_events.add(key)
                result['events'].append({
                    'task': task, 'worker': worker, 'attempt_id': w_id,
                    'state': receipt['state'],
                    'exit_code': receipt['exit_code']})
            add_worker(task, worker, w_id, 'terminal', receipt['exit_code'])
            # Keep in watched ONLY while scoped .own still points to this
            # exact attempt_id; once .own unlinks (or task reuses), retire.
            still_owns_same = False
            if (worker, task) in active_pairs:
                st_status, st_doc = _load_retry_state(root, task)
                if st_status == 'ok':
                    att = _attempt_record(st_doc['latest'], worker)
                    if att is not None and att['id'] == w_id:
                        still_owns_same = True
                        result['active_ids'].add(key)
                        handled_pairs.add((worker, task))
                        result['obsolete'] += _count_obsolete_receipts(
                            root, worker, task, w_id)
            if still_owns_same:
                add_watched(task, worker, w_id, 'terminal', True)
            elif w_id not in seen_set and not w.get('woken'):
                # Held until observe_cycle consumes wake into seen_receipts.
                add_watched(task, worker, w_id, 'terminal', False)
            continue

        # No receipt yet for watched w_id.
        st_status, st_doc = _load_retry_state(root, task)
        cur_att = (_attempt_record(st_doc['latest'], worker)
                   if st_status == 'ok' else None)
        if cur_att is not None and cur_att['id'] != w_id:
            # Reused task superseded w_id without writing w_id's receipt.
            add_worker(task, worker, w_id, 'unknown')
            result['issues'].append(
                'missing receipt for superseded attempt %s/%s'
                % (task, w_id[:8]))
            continue
        if (worker, task) in active_pairs:
            # Handled below via active scoped ownership evaluation.
            continue
        # Scoped ownership disappeared without an immutable terminal receipt.
        add_worker(task, worker, w_id, 'unknown')
        result['issues'].append(
            'attempt %s/%s ended without immutable terminal receipt'
            % (task, w_id[:8]))
        add_watched(task, worker, w_id, 'unknown', False)
        result['obsolete'] += _count_obsolete_receipts(
            root, worker, task, w_id)

    def preserve_watched_pair(worker, task):
        for w_key, w_item in watched_map.items():
            if w_key[0] == worker and w_key[1] == task and w_key not in next_watched:
                w_id = w_item['attempt_id']
                rec = _receipt(root, worker, task, w_id)
                if isinstance(rec, dict):
                    if w_id not in seen_set and not w_item.get('woken'):
                        emitted_events.add(w_key)
                        result['events'].append({
                            'task': task, 'worker': worker,
                            'attempt_id': w_id, 'state': rec['state'],
                            'exit_code': rec['exit_code']})
                    add_worker(task, worker, w_id, 'terminal',
                               rec['exit_code'])
                    if w_id not in seen_set and not w_item.get('woken'):
                        add_watched(task, worker, w_id, 'terminal', False)
                else:
                    add_worker(task, worker, w_id, 'unknown')
                    result['issues'].append(
                        'attempt %s/%s ownership/ledger transient or missing'
                        % (task, w_id[:8]))
                    add_watched(task, worker, w_id, 'unknown', False)

    # 2. Inspect currently present scoped ownership records.
    for (worker, task), scoped_path in sorted(active_pairs.items()):
        covered_tasks.add(task)
        if (worker, task) in handled_pairs:
            continue
        sc_status, sc_own = _load_owner_record(
            scoped_path, expected_worker=worker, expected_task=task)
        if sc_status == 'missing':
            preserve_watched_pair(worker, task)
            continue
        if sc_status != 'ok':
            state = ('malformed' if sc_status in (
                'malformed', 'nonregular', 'unsafe', 'over_bound')
                else 'unknown')
            add_worker(task, worker, '', state)
            result['issues'].append('scoped ownership for %s/%s %s'
                                    % (worker, task, sc_status))
            preserve_watched_pair(worker, task)
            continue
        st_status, st_doc = _load_retry_state(root, task)
        if st_status != 'ok':
            state = 'malformed' if st_status == 'malformed' else 'unknown'
            add_worker(task, worker, '', state)
            result['issues'].append('retry ledger for %s is %s'
                                    % (task, st_status))
            preserve_watched_pair(worker, task)
            continue
        latest = st_doc['latest']
        if worker not in latest:
            add_worker(task, worker, '', 'unknown')
            result['issues'].append('worker %s missing from retry ledger %s'
                                    % (worker, task))
            preserve_watched_pair(worker, task)
            continue
        attempt = _attempt_record(latest, worker)
        if attempt is None or (attempt['pending'] and attempt['failed']):
            add_worker(task, worker, '', 'malformed')
            result['issues'].append('malformed attempt record for %s/%s'
                                    % (worker, task))
            preserve_watched_pair(worker, task)
            continue
        aid = attempt['id']
        key = (worker, task, aid)
        result['active_ids'].add(key)
        result['obsolete'] += _count_obsolete_receipts(root, worker, task, aid)
        receipt = _receipt(root, worker, task, aid)
        if receipt == 'unproved':
            add_worker(task, worker, aid, 'malformed')
            result['issues'].append('malformed receipt for %s/%s'
                                    % (task, aid[:8]))
            if key in watched_map:
                add_watched(task, worker, aid, 'malformed',
                            watched_map[key].get('woken', False))
            continue
        if isinstance(receipt, dict):
            if key not in emitted_events and aid not in seen_set \
                    and not (watched_map.get(key) or {}).get('woken'):
                emitted_events.add(key)
                result['events'].append({
                    'task': task, 'worker': worker, 'attempt_id': aid,
                    'state': receipt['state'],
                    'exit_code': receipt['exit_code']})
            add_worker(task, worker, aid, 'terminal', receipt['exit_code'])
            add_watched(task, worker, aid, 'terminal',
                        aid in seen_set)
            continue
        if not attempt['pending']:
            add_worker(task, worker, aid, 'unknown')
            result['issues'].append(
                'attempt %s/%s not pending and missing terminal receipt'
                % (task, aid[:8]))
            if key in watched_map:
                add_watched(task, worker, aid, 'unknown', False)
            continue
        live_state, live_reason = _verify_live_ownership(
            root, worker, task, sc_own, boot)
        if live_state != 'live':
            add_worker(task, worker, aid, live_state)
            if live_reason:
                result['issues'].append(live_reason)
            if key in watched_map:
                add_watched(task, worker, aid, live_state, False)
            continue
        # Same-generation re-sample check: ledger must still name this exact
        # pending attempt after reading ownership, pid and /proc.
        st2_status, st2_doc = _load_retry_state(root, task)
        att2 = (_attempt_record(st2_doc['latest'], worker)
                if st2_status == 'ok' and worker in st2_doc['latest']
                else None)
        if att2 is None or att2['id'] != aid or not att2['pending']:
            add_worker(task, worker, aid, 'unknown')
            result['issues'].append(
                'attempt generation changed while binding %s/%s'
                % (worker, task))
            preserve_watched_pair(worker, task)
            continue
        if _result_doc_terminal(root, worker, task, aid):
            add_worker(task, worker, aid, 'unknown')
            result['issues'].append(
                'result recorded terminal without immutable receipt for %s/%s'
                % (task, aid[:8]))
            continue
        add_worker(task, worker, aid, 'running')
        add_watched(task, worker, aid, 'running', False)

    # 3. Inspect any orphaned public .own or .pid files not covered above.
    for task, pub_path in sorted(public_owns.items()):
        pub_status, pub_val = _load_owner_record(pub_path, expected_task=task)
        if pub_status != 'ok':
            if task not in covered_tasks:
                covered_tasks.add(task)
                state = ('malformed' if pub_status in (
                    'malformed', 'nonregular', 'unsafe', 'over_bound')
                    else 'unknown')
                add_worker(task, '', '', state)
                result['issues'].append('public ownership for %s is %s'
                                        % (task, pub_status))
            continue
        worker = pub_val['worker']
        if (worker, task) not in active_pairs:
            covered_tasks.add(task)
            add_worker(task, worker, '', 'unknown')
            result['issues'].append(
                'public ownership for %s/%s lacks scoped ownership'
                % (worker, task))

    for task, pid_path in sorted(public_pids.items()):
        if task in covered_tasks:
            continue
        pid_status, pid_val = _read_regular_bytes(pid_path, 32,
                                                  require_private=True)
        if pid_status == 'missing':
            continue
        state = ('malformed' if pid_status in (
            'nonregular', 'unsafe', 'over_bound')
            or (pid_status == 'ok' and PID_LINE.fullmatch(pid_val) is None)
            else 'unknown')
        add_worker(task, '', '', state)
        result['issues'].append('pid file for %s without live owner (%s)'
                                % (task, pid_status))

    watched_list = [next_watched[k] for k in sorted(next_watched)]
    if len(watched_list) > WATCHED_BOUND:
        result['over_bound'] = True
        result['issues'].append('watched active attempts exceed bound (%d)'
                                % WATCHED_BOUND)
        watched_list = watched_list[:WATCHED_BOUND]
    result['watched'] = watched_list

    if len(result['workers']) > WORKERS_BOUND:
        result['over_bound'] = True
        result['issues'].append('observed workers exceed bound (%d)'
                                % WORKERS_BOUND)
        result['workers'] = result['workers'][:WORKERS_BOUND]

    has_running = any(w['state'] == 'running' for w in result['workers'])
    has_unverified = any(w['state'] in ('unknown', 'ambiguous', 'malformed')
                         for w in result['workers'])
    result['waiting_verified'] = (
        has_running and not result['over_bound'] and not has_unverified)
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

    Consults the server scope and the thread scope of ``experimentalFeature/list``.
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
            'wake_ack': False, 'wake_at': '', 'seen_receipts': [],
            'obsolete': 0, 'watched': []}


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
    if ('exact attempt evidence unavailable' in last_err
            or 'native attempt evidence Unknown' in last_err):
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


def _auto_ack_blocked(attach_record):
    """An unresolved ambiguous AUTOMATIC acknowledgement blocks every
    future automatic settings write of ANY level until the explicit
    owner resolution (`auto resume` / `attach auto`); the ambiguous
    attempt keeps its receipt and is never silently completed."""
    target = attach_record['effort']
    return (target['source'] == 'auto'
            and target['ack'] == 'uncertain'
            and target['owner_acknowledged'] is None)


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
    if _auto_ack_blocked(attach_record):
        record['last_cycle_error'] = (
            'the previous AUTOMATIC update of %s has an unresolved '
            'ambiguous acknowledgement that the owner has not resolved: '
            'no blind retry and no automatic settings write of ANY level '
            'happens until unio lead-session auto resume'
            % attach_record['effort']['requested'])
        return False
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
    if _auto_ack_blocked(attach_record):
        record['last_cycle_error'] = (
            'the previous AUTOMATIC update of %s has an unresolved '
            'ambiguous acknowledgement that the owner has not resolved: '
            'no blind retry and no automatic settings write of ANY level '
            'happens until unio lead-session auto resume'
            % attach_record['effort']['requested'])
        return 'skipped'
    # Pre-write AUTO evidence: the exact requested thread identity read
    # fresh and IDLE with a physically verified workspace cwd (samefile/
    # canonical identity, find_root main-layout authority). A foreign,
    # unresolved, symlink-escaped or nested unrelated Git cwd refuses
    # with ZERO settings calls.
    try:
        reading = conn.read_loaded_thread(thread_id)
    except (at.Refusal, at.ProviderRejected) as exc:
        record['last_cycle_error'] = at._bounded_utf8(
            'the fresh pre-write thread reading failed (%s); no automatic '
            'settings call was made' % exc, 256)
        return 'skipped'
    if reading['status_type'] != 'idle':
        record['last_cycle_error'] = (
            'the thread is no longer idle at the automatic apply boundary '
            '(status %s); the choice stays pending and the running turn is '
            'never relabelled' % reading['status_type'])
        return 'skipped'
    prewrite_cwd = reading.get('cwd')
    member_error = (at._cwd_membership(root, prewrite_cwd)
                    if prewrite_cwd is not None
                    else 'the fresh pre-write reading omitted the thread cwd')
    if member_error is not None:
        record['last_cycle_error'] = at._bounded_utf8(
            member_error + '; no automatic settings call was made', 256)
        return 'skipped'
    observed_effort = reading['reasoning_effort']
    anchors = _anchor_values(attach_record)
    if (anchors and observed_effort is not None
            and observed_effort not in anchors):
        attach_record['auto'] = False
        at._observe(attach_record, reading)
        with at._record_guard(root):
            at._save_record(root, attach_record)
        reason = ('the fresh pre-write native reasoning effort is outside '
                  'the automatic anchors; automatic control was suspended')
        _suspend(root, record, 'native', reason)
        return 'skipped'
    # Advertisement honesty, exactly like the 0.5.33 phase path: no level
    # substitution; the thread's own model must advertise the level.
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
                                  effort, 'auto', reason,
                                  prewrite_cwd=prewrite_cwd)
    at._observe_record_after_apply(conn, attach_record, thread_id)
    if ack == 'acknowledged' \
            and decision['signal'] == 'attempt_terminal_wake' \
            and record['context']['wake'] is True \
            and attach_record['native']['effort'] == effort:
        try:
            latest = conn.read_latest_turn(thread_id)
        except at.Refusal:
            latest = None
        if isinstance(latest, dict):
            turn_id = latest.get('id')
            turn_status = latest.get('status')
            if type(turn_id) is str and turn_id \
                    and type(turn_status) is str \
                    and turn_status in TERMINAL_TURN_STATUSES:
                record['context']['turn_id'] = turn_id
                record['context']['turn_status'] = turn_status
                record['context']['quiet'] = 0
                record['context']['wake_ack'] = True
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
        if anchors and fresh is not None and fresh not in anchors:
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
        if fresh is None and not record['last_cycle_error']:
            record['last_cycle_error'] = (
                'native reasoning effort is omitted or unavailable; '
                'observation stays uncertain')
        read_cwd = reading.get('cwd')
        if read_cwd is not None:
            member_error = at._cwd_membership(root, read_cwd)
            if member_error is not None:
                record['last_cycle_error'] = at._bounded_utf8(
                    member_error + '; skipping every automatic mutation',
                    256)
                return record
        if record['feature']['state'] == 'unknown':
            feature = probe_feature(conn, thread_id)
            record['feature'] = {'state': feature['state'],
                                 'stage': feature['stage'],
                                 'observed_at': feature['observed_at']}
        attached_ok = (
            attach_record is not None
            and not attach_record['detached']
            and attach_record['thread_id'] == thread_id
            and attach_record['workspace'] == str(root)
            and record['workspace'] == str(root)
        )
        scan = scan_attempts(
            root,
            watched=record['context'].get('watched', ()),
            seen_receipts=record['context'].get('seen_receipts', ()),
        )
        record['workers'] = scan['workers']
        record['context']['obsolete'] = scan['obsolete']
        record['context']['watched'] = scan['watched']
        unknowns = [w for w in scan['workers'] if w['state'] == 'unknown']
        unproved = [w for w in scan['workers']
                    if w['state'] in ('malformed', 'ambiguous')]
        if unknowns and not record['last_cycle_error']:
            record['last_cycle_error'] = at._bounded_utf8(
                'exact attempt evidence unavailable for %s: the outcome is '
                'Unknown (interrupted or unrecorded exit) and the automatic '
                'switches stay pending; no inference from generic log text'
                % ', '.join('%s/%s' % (w['task'], (w['attempt_id'] or '?')[:8])
                            for w in unknowns[:3]),
                256)
        elif (unproved or scan['over_bound'] or scan['issues']) \
                and not record['last_cycle_error']:
            detail = '; '.join(scan['issues'][:3]) or 'unproved evidence'
            record['last_cycle_error'] = at._bounded_utf8(
                'native attempt evidence Unknown (%s): automatic switches '
                'stay pending' % detail, 256)
        seen_list = list(record['context']['seen_receipts'])
        seen = set(seen_list)
        new_wake = []
        for event in scan['events']:
            aid = event['attempt_id']
            if aid not in seen and aid not in new_wake:
                new_wake.append(aid)
        pending = attach_record['pending']
        facts = {
            'metadata_ok': reading['status_type'] in ('idle', 'active'),
            'status': reading['status_type'],
            'turn': latest,
            'new_wake': new_wake,
            'waiting_verified': attached_ok and scan['waiting_verified'],
            'pending_effort': (pending['effort']
                               if pending and pending.get('reason') !=
                               'auto: quiet_wait' else None),
            'native_requested': attach_record['effort']['requested'],
            'native_ack': attach_record['effort']['ack'],
            'native_fresh': fresh,
            'native_ack_at': attach_record['effort']['updated_at'],
        }
        _maybe_decide(record, facts)
        if new_wake and facts['metadata_ok']:
            # The wake was consumed by the policy: append in FIFO chronological
            # order (never lexicographic eviction) and retire watched entries
            # whose scoped ownership is already gone.
            for aid in new_wake:
                if aid not in seen:
                    seen_list.append(aid)
                    seen.add(aid)
            record['context']['seen_receipts'] = seen_list[-SEEN_BOUND:]
            wake_set = set(new_wake)
            active_ids = scan['active_ids']
            updated_watched = []
            for item in record['context']['watched']:
                if item['attempt_id'] in wake_set:
                    item = dict(item, woken=True)
                if item['woken'] and (
                        item['worker'], item['task'],
                        item['attempt_id']) not in active_ids:
                    continue
                updated_watched.append(item)
            record['context']['watched'] = updated_watched[:WATCHED_BOUND]
        current = record['current']
        applied = None
        quiet_wait_eligible = (
            reading['status_type'] == 'idle'
            and facts['metadata_ok'] is True
            and facts['waiting_verified'] is True
            and record['context']['turn_status'] == 'completed'
            and record['context']['quiet'] >= record['quiet_polls']
            and record['context']['wake'] is False)
        if current is not None \
                and (current.get('signal') != 'quiet_wait'
                     or quiet_wait_eligible) \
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
        scan = scan_attempts(
            root,
            watched=record['context'].get('watched', ()),
            seen_receipts=record['context'].get('seen_receipts', ()),
        )
        record['workers'] = scan['workers']
        record['context']['obsolete'] = scan['obsolete']
        record['context']['watched'] = scan['watched']
        if scan['issues'] and not record['last_cycle_error']:
            record['last_cycle_error'] = at._bounded_utf8(
                'native attempt evidence Unknown (%s)'
                % '; '.join(scan['issues'][:3]), 256)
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
