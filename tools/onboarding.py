#!/usr/bin/env python3
# Unio — Copyright (C) 2026 damt.xyz and contributors
# SPDX-License-Identifier: Apache-2.0; see LICENSE and NOTICE.
"""Read-only quick-onboarding planner: the `unio onboard` helper.

Implements the observed plan/copy corrections of docs/development/
contracts/QUICK-ONBOARDING-V3.md over the QUICK-ONBOARDING-V2.md lead
disposition and QUICK-ONBOARDING-V1.md question flow, guided by
docs/QUICK-ONBOARDING.md. It asks four basic questions in owner
order (tools/subscriptions, lead choice, goal, preferred pace), or
accepts a bounded strict answers JSON file for noninteractive use, and
prints a current-versus-proposed workflow plan with exact native
commands and a copyable starter prompt.

This helper is strictly read-only and observational:

- it never writes, applies, grants, registers, launches or configures
  anything (no settings, grants, tier, registration, auth or provider
  calls; provider_calls is always 0);
- it detects configured tools only through the existing agents.conf
  metadata (agent names) and the existing project work-policy state; it
  never probes a configured agent, model, binary, auth or quota. An
  existing but unreadable project agents.conf is reported as an error
  and never silently ignored in favor of global metadata;
- an unreadable or malformed existing work-policy never becomes an
  invented default setter sequence: the plan turns into a read-only
  diagnostic with unresolved state and no setting-changing commands
  until the owner reconciles it. An absent policy is different: it
  means honest new-project defaults;
- budgets come only from the real existing account mapping or explicit
  declared shared groups, never from subscription/AI-lab counts;
- unresolved lead, model, reviewer, project-policy and capacity facts
  stay Unknown; no model, allowance or lab is invented;
- goal text is opaque data: it is never interpolated into, evaluated as
  or appended to a shell command;
- the plan does not claim authorization, readiness or acceptance, and
  applying it is a future explicit feature.

Standard library only; Python 3.11+.
"""
import datetime
import json
import os
import shlex
import stat
import sys

SCHEMA_VERSION = 1
ALLOWED_POLICY_KEYS = frozenset((
    'schema_version', 'mode', 'tier', 'lead_agent', 'accounts', 'updated_at'
))
KIND = 'onboarding-plan'
NOTE = ('plan only; nothing was applied, written or launched; provider '
        'calls 0; this does not claim authorization, readiness or acceptance')

MAX_ANSWERS_BYTES = 65536
MAX_CONF_BYTES = 1048576
MAX_POLICY_BYTES = 65536
MAX_TOOLS = 16
MAX_GROUPS = 16
MAX_NAME = 64
MAX_GOAL = 4096
MAX_ATTEMPTS = 5

# Public paces are Fast/Balanced/Thorough (owner direction, FAST-MODE-NAME
# contract). Stored schema-1 machine modes stay yolo/medium/safe; this
# mapping is local to this new helper and changes no existing helper.
PACE_TO_MODE = {'fast': 'yolo', 'balanced': 'medium', 'thorough': 'safe'}
MODE_TO_PACE = {'yolo': 'fast', 'medium': 'balanced', 'safe': 'thorough'}
PACE_INPUTS = {'fast': 'fast', 'yolo': 'fast', 'balanced': 'balanced',
               'medium': 'balanced', 'thorough': 'thorough', 'safe': 'thorough'}
PACE_DESCRIPTIONS = {
    'fast': ('Build quickly — Fast: test the essentials and accept more '
             'follow-up fixes; good for prototypes/early experiments.'),
    'balanced': ('Keep a balance — Balanced: steady progress, check '
                 'important interactions and review meaningful changes.'),
    'thorough': ('Check thoroughly — Thorough: smaller steps, broader '
                 'tests and careful risk review; good for sensitive '
                 'changes.'),
}
TIERS = ('low', 'medium', 'high')
TIER_LIMITS = {'low': 1, 'medium': 2, 'high': 4}
TIER_BLURB = {
    'low': '1 independent workflow per shared provider/account budget, '
           'including the lead',
    'medium': '2 independent workflows per shared budget, including the lead',
    'high': '4 independent workflows per shared budget, including the lead',
}
# Known free worker-only routes can never be proposed or chosen as lead.
WORKER_ONLY_ROUTES = ('copilot', 'perplexity', 'pplx')
# AUTO LOW/XHIGH effort control exists only on the managed Codex backend
# and only when the actual codex route command is configured.
AUTO_BACKEND_LEAD = 'codex'
LEAD_PREFERENCE = ('codex', 'claude', 'antigravity', 'grok', 'opencode', 'vibe')

ANSWER_KEYS = ('schema_version', 'tools', 'lead', 'goal', 'pace',
               'shared_groups', 'tier', 'lead_plus_worker')


def fail(message):
    print('unio onboard: ' + message, file=sys.stderr)
    sys.exit(2)


def out(message):
    print(message)


def is_label(value):
    """True when value is a safe bounded Unio label (agent/group name)."""
    if not isinstance(value, str) or not value or value in ('.', '..'):
        return False
    if '..' in value or value.startswith('-') or len(value) > MAX_NAME:
        return False
    return not any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c in '/\\'
                   for c in value)


def is_plain_text(value):
    """True for bounded printable text (no control characters)."""
    return (isinstance(value, str) and value
            and not any(ord(c) < 32 or ord(c) == 127 for c in value))


def is_worker_only(name):
    lowered = name.lower()
    return (name.lower().startswith(WORKER_ONLY_ROUTES)
            or lowered.endswith('-free') or '-free-' in lowered
            or lowered.startswith('free-') or lowered.startswith('zen-'))


def find_project_root():
    """Read-only walk-up for a coord/ + wt/ layout; no Git or write access."""
    try:
        node = os.path.realpath(os.getcwd())
    except OSError:
        return None
    while True:
        if os.path.isdir(os.path.join(node, 'coord')) and \
                os.path.isdir(os.path.join(node, 'wt')):
            return node
        parent = os.path.dirname(node)
        if parent == node:
            return None
        node = parent


def read_bounded(path, limit, nofollow=False, require_single_link=False):
    """Bounded read of a regular file; returns bytes or raises OSError."""
    flags = os.O_RDONLY | os.O_NONBLOCK
    if nofollow:
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise OSError('not a regular file: ' + path)
        if require_single_link and st.st_nlink != 1:
            raise OSError('hardlinked file refused: ' + path)
        if st.st_size > limit:
            raise OSError('file exceeds bound: ' + path)
        chunks = []
        total = 0
        while True:
            piece = os.read(fd, 8192)
            if not piece:
                break
            total += len(piece)
            if total > limit:
                raise OSError('file exceeds bound: ' + path)
            chunks.append(piece)
        return b''.join(chunks)
    finally:
        os.close(fd)


def conf_dir():
    return os.environ.get('UNIO_CONF_DIR') or os.path.join(
        os.path.expanduser('~'), '.config', 'unio')


def read_agents_metadata(root):
    """Existing agents.conf metadata only: ordered unique agent names.

    Never reads a command's meaning, never executes anything and never
    probes binaries, auth or quota. Project coord/agents.conf takes
    precedence, matching the runtime's configuration selection. An
    existing but unreadable project agents.conf is reported as an error;
    it never silently falls back to global metadata as if the project
    override were absent. A missing project file is different: the
    global metadata is used.
    """
    candidates = []
    if root:
        candidates.append(os.path.join(root, 'coord', 'agents.conf'))
    candidates.append(os.path.join(conf_dir(), 'agents.conf'))
    for path in candidates:
        if not os.path.exists(path):
            continue
        try:
            raw = read_bounded(path, MAX_CONF_BYTES)
        except OSError as exc:
            return {'names': [], 'source': path,
                    'error': 'unreadable agents.conf: %s' % exc}
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            return {'names': [], 'source': path,
                    'error': 'agents.conf is not valid UTF-8'}
        names = []
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            name = line.split('=', 1)[0].strip()
            if is_label(name) and name not in names:
                names.append(name)
        return {'names': names, 'source': path, 'error': None}
    return {'names': [], 'source': None,
            'error': 'no agents.conf found (no configured tool metadata)'}


def _valid_updated_at(value):
    if type(value) is not str:
        return False
    try:
        val = value.replace('Z', '+00:00') if value.endswith('Z') else value
        parsed = datetime.datetime.fromisoformat(val)
    except ValueError:
        return False
    return parsed.tzinfo is not None


def read_current_policy(root):
    """Read the existing project work-policy state read-only, honestly.

    Missing state means project defaults; unreadable, malformed or unsafe
    state is reported as an error aligned with the native read boundary
    and never guessed or repaired here.
    """
    if not root:
        return {'present': False, 'doc': None, 'error': None}
    coord_dir = os.path.join(root, 'coord')
    path = os.path.join(coord_dir, 'work-policy.json')
    if os.path.islink(root) or os.path.islink(coord_dir) or os.path.islink(path):
        return {'present': True, 'doc': None,
                'error': 'unsafe work-policy.json path (symlink refused)'}
    if not os.path.lexists(path):
        return {'present': False, 'doc': None, 'error': None}
    try:
        raw = read_bounded(path, MAX_POLICY_BYTES, nofollow=True,
                           require_single_link=True)
        text = raw.decode('utf-8')
        doc = json.loads(text, object_pairs_hook=_unique_object,
                         parse_constant=_reject_constant)
    except (OSError, UnicodeError, ValueError) as exc:
        return {'present': True, 'doc': None,
                'error': 'unreadable work-policy.json: %s' % exc}
    if not isinstance(doc, dict):
        return {'present': True, 'doc': None,
                'error': 'work-policy.json does not match schema 1'}
    unknown = set(doc) - ALLOWED_POLICY_KEYS
    if unknown:
        return {'present': True, 'doc': None,
                'error': 'work-policy.json has unknown keys: '
                + ', '.join(sorted(unknown))}
    if type(doc.get('schema_version')) is not int or \
            doc.get('schema_version') != SCHEMA_VERSION:
        return {'present': True, 'doc': None,
                'error': 'work-policy.json does not match schema 1'}
    for req in ('mode', 'tier', 'lead_agent', 'accounts'):
        if req not in doc:
            return {'present': True, 'doc': None,
                    'error': 'work-policy.json is missing key: ' + req}
    if type(doc['mode']) is not str or doc['mode'] not in MODE_TO_PACE or \
            type(doc['tier']) is not str or doc['tier'] not in TIERS:
        return {'present': True, 'doc': None,
                'error': 'work-policy.json does not match schema 1'}
    lead = doc['lead_agent']
    accounts = doc['accounts']
    if lead is not None and (type(lead) is not str or not is_label(lead)):
        return {'present': True, 'doc': None,
                'error': 'work-policy.json has an invalid lead_agent'}
    if type(accounts) is not dict or not all(
            type(k) is str and type(v) is str and is_label(k) and is_label(v)
            for k, v in accounts.items()):
        return {'present': True, 'doc': None,
                'error': 'work-policy.json has invalid account mappings'}
    if 'updated_at' in doc and not _valid_updated_at(doc['updated_at']):
        return {'present': True, 'doc': None,
                'error': 'work-policy.json has an invalid updated_at'}
    return {'present': True, 'doc': {'mode': doc['mode'], 'tier': doc['tier'],
                                     'lead_agent': lead,
                                     'accounts': dict(accounts)},
            'error': None}


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('duplicate key: ' + str(key))
        obj[key] = value
    return obj


def _reject_constant(name):
    raise ValueError('unsupported constant: ' + name)


def load_answers(path):
    """Strict bounded answers JSON: duplicates, types, bounds, control chars."""
    try:
        raw = read_bounded(path, MAX_ANSWERS_BYTES)
    except OSError as exc:
        fail('cannot read answers file: %s' % exc)
    try:
        text = raw.decode('utf-8')
        doc = json.loads(text, object_pairs_hook=_unique_object,
                        parse_constant=_reject_constant)
    except UnicodeError:
        fail('answers file is not valid UTF-8')
    except ValueError as exc:
        fail('invalid answers JSON: %s' % exc)
    return doc


def normalize_answers(doc):
    """Validate and normalize answers into one canonical shape."""
    if not isinstance(doc, dict):
        fail('answers must be a JSON object')
    unknown = sorted(set(doc) - set(ANSWER_KEYS))
    if unknown:
        fail('unknown answers keys: ' + ', '.join(unknown))
    if doc.get('schema_version') != SCHEMA_VERSION or \
            type(doc.get('schema_version')) is not int:
        fail('answers schema_version must be 1')
    norm = {'tools': None, 'lead': None, 'goal': None, 'pace': None,
            'shared_groups': None, 'tier': None, 'lead_plus_worker': None}

    tools = doc.get('tools')
    if tools is not None:
        if not isinstance(tools, list) or not tools or len(tools) > MAX_TOOLS:
            fail('tools must be a nonempty list of at most %d names'
                 % MAX_TOOLS)
        seen = []
        for name in tools:
            if not is_label(name):
                fail('invalid tool name: %r' % (name,))
            if name in seen:
                fail('duplicate tool name: ' + name)
            seen.append(name)
        norm['tools'] = seen

    lead = doc.get('lead')
    if lead is not None:
        if lead == 'recommend':
            norm['lead'] = 'recommend'
        elif is_label(lead):
            norm['lead'] = lead
        else:
            fail('invalid lead name: %r' % (lead,))

    goal = doc.get('goal')
    if goal is not None:
        if not is_plain_text(goal) or len(goal) > MAX_GOAL:
            fail('goal must be nonempty printable text of at most %d '
                 'characters' % MAX_GOAL)
        norm['goal'] = goal

    pace = doc.get('pace')
    if pace is not None:
        if not isinstance(pace, str) or pace not in PACE_INPUTS:
            fail('pace must be one of fast/balanced/thorough '
                 '(legacy yolo/medium/safe accepted)')
        norm['pace'] = PACE_INPUTS[pace]

    groups = doc.get('shared_groups')
    if groups is not None:
        if not isinstance(groups, dict) or not groups or \
                len(groups) > MAX_GROUPS:
            fail('shared_groups must be a nonempty object of at most %d '
                 'mappings' % MAX_GROUPS)
        clean = {}
        for agent, group in groups.items():
            if not is_label(agent) or not is_label(group):
                fail('invalid shared_groups mapping: %r -> %r'
                     % (agent, group))
            clean[agent] = group
        norm['shared_groups'] = clean

    tier = doc.get('tier')
    if tier is not None:
        if tier not in TIERS:
            fail('tier must be one of low/medium/high')
        norm['tier'] = tier

    preference = doc.get('lead_plus_worker')
    if preference is not None:
        if type(preference) is not bool:
            fail('lead_plus_worker must be true or false')
        norm['lead_plus_worker'] = preference
    return norm


def recommend_lead(tools):
    """Deterministic lead recommendation after the goal is known."""
    eligible = [name for name in tools if not is_worker_only(name)]
    for candidate in LEAD_PREFERENCE:
        if candidate in eligible:
            return candidate
    return sorted(eligible)[0] if eligible else None


def build_plan(answers, context):
    """One validated plan builder shared by interactive and answers paths."""
    detected = context['agents']['names']
    current = context['current']
    inside = context['root'] is not None
    current_doc = current['doc'] if current['present'] and current['doc'] \
        else None
    # An unreadable/malformed existing policy never becomes an invented
    # default setter sequence: the plan stays a read-only diagnostic.
    policy_error = bool(current['present'] and current['error'])

    tools = answers['tools']
    if tools is None:
        tools = list(detected) if detected else []
    tools_configured = [name for name in tools if name in detected]
    tools_unconfigured = [name for name in tools if name not in detected]

    # Preserve existing choices when unspecified; new projects default to
    # Balanced/conservative one workflow per budget including the lead.
    # An unresolved current policy proposes nothing it cannot honestly
    # read; explicit owner answers still count as owner intent.
    if answers['pace'] is not None:
        pace = answers['pace']
        pace_source = 'answers'
    elif policy_error:
        pace = None
        pace_source = 'unresolved'
    elif current_doc is not None:
        pace = MODE_TO_PACE[current_doc['mode']]
        pace_source = 'existing'
    else:
        pace = 'balanced'
        pace_source = 'default'
    stored_mode = PACE_TO_MODE[pace] if pace is not None else None

    if answers['tier'] is not None:
        tier = answers['tier']
        tier_source = 'answers'
    elif policy_error:
        tier = None
        tier_source = 'unresolved'
    elif current_doc is not None:
        tier = current_doc['tier']
        tier_source = 'existing'
    else:
        tier = 'low'
        tier_source = 'default'

    # Lead: explicit choice, preserved existing choice, or a deterministic
    # recommendation deferred until the goal is known. Free worker-only
    # routes can never be lead. An explicit lead must be one of the
    # selected tools (configured or explicitly declared for the future —
    # naming a future tool needs no network or auth); an existing lead
    # outside a newly selected tool list is surfaced honestly as an
    # unresolved conflict, never silently kept in an impossible plan.
    lead = None
    lead_source = 'Unknown'
    lead_conflict = None
    if answers['lead'] is not None and answers['lead'] != 'recommend':
        if is_worker_only(answers['lead']):
            fail('free worker-only route cannot be lead: ' + answers['lead'])
        if answers['lead'] not in tools:
            fail('explicit lead must be one of the selected tools: '
                 + (', '.join(tools) if tools else '(none selected)')
                 + '; add it to the tools answer or choose another lead')
        lead = answers['lead']
        lead_source = 'answers'
    elif answers['lead'] == 'recommend':
        lead = recommend_lead(tools)
        lead_source = 'recommended' if lead is not None else 'Unknown'
    elif current_doc is not None and current_doc['lead_agent']:
        if is_worker_only(current_doc['lead_agent']):
            lead = None
            lead_source = 'Unknown'
        elif tools and current_doc['lead_agent'] not in tools:
            lead = None
            lead_source = 'Unknown'
            lead_conflict = (
                'existing lead ' + current_doc['lead_agent']
                + ' is not among the selected tools ('
                + ', '.join(tools) + '); add it to the tools answer or '
                'choose a lead from them')
        else:
            lead = current_doc['lead_agent']
            lead_source = 'existing'
    else:
        lead = recommend_lead(tools)
        lead_source = 'recommended' if lead is not None else 'Unknown'

    # Budgets: real existing account mapping plus explicit declared shared
    # groups only. Never derived from subscription or AI-lab counts.
    # An already registered lead cannot be remapped without first clearing
    # its reservation; preserve the reservation and surface the conflict.
    accounts = dict(current_doc['accounts']) if current_doc else {}
    registered_lead = current_doc['lead_agent'] if current_doc else None
    groups = {}
    account_conflicts = []
    for name in tools:
        if answers['shared_groups'] and name in answers['shared_groups']:
            proposed_group = answers['shared_groups'][name]
            if registered_lead == name and \
                    accounts.get(name, name) != proposed_group:
                groups[name] = accounts.get(name)
                account_conflicts.append(
                    (name, accounts.get(name), proposed_group))
            else:
                groups[name] = proposed_group
        elif name in accounts:
            groups[name] = accounts[name]
        else:
            groups[name] = None
    known = sorted({g for g in groups.values() if g is not None})
    unknown_group = [name for name, g in sorted(groups.items())
                     if g is None]
    if not tools:
        single_budget = None
    else:
        single_budget = (len(known) <= 1 and len(tools) == 1) or \
            (len(known) == 1 and not unknown_group)
    workflows = TIER_LIMITS[tier] if tier is not None else None
    if single_budget is None or workflows is None:
        sequential = None
    else:
        sequential = single_budget and workflows == 1

    # Managed-Codex eligibility is separate from capability: an
    # agents.conf line named codex proves neither an installed managed
    # command nor advertised model efforts, protocol compatibility or
    # ownership. No configured agent is ever run to discover this.
    auto_eligible = lead == AUTO_BACKEND_LEAD
    auto_configured = AUTO_BACKEND_LEAD in detected
    if auto_eligible:
        auto_note = ('AUTO LOW/XHIGH: eligible only on the managed Codex '
                     'backend; '
                     + ('a codex route command is present in agents '
                        'metadata, which proves neither an installed '
                        'managed command nor advertised model efforts, '
                        'protocol compatibility or ownership'
                        if auto_configured else
                        'no codex route command is present in agents '
                        'metadata')
                     + '; capability stays Unknown and no configured '
                     'agent is run to discover it. AUTO uses explicit '
                     'work kinds plus manually recorded terminal '
                     'wakeups; there is no automatic planning detector, '
                     'hands-free scheduler or unmanaged TUI adoption, '
                     'and a pasted prompt never launches a nested '
                     'managed lead')
    elif lead is None:
        auto_note = ('AUTO LOW/XHIGH: unresolved lead; managed-Codex '
                     'eligibility and capability stay Unknown')
    else:
        auto_note = ('AUTO LOW/XHIGH: unsupported fixed backend for this '
                     'lead — distinct from unverified Codex capability; '
                     'effective effort stays fixed/Unknown')

    # Commands use the canonical public paces of this baseline; the
    # stored schema-1 values stay compatibility data, not the proposed
    # command. Account mappings must precede lead registration because
    # `unio account` refuses to remap an already registered lead. An
    # already registered lead with a conflicting proposed mapping keeps
    # its reservation and emits no failing or unregister command. A
    # diagnostic plan proposes no setting-changing commands at all until
    # the existing policy is reconciled.
    commands = []
    if not policy_error:
        if not inside and tools:
            commands.append(['unio', 'init'] + list(tools))
        if pace is not None and (current_doc is None
                                 or current_doc['mode'] != stored_mode):
            commands.append(['unio', 'mode', pace])
        if tier is not None and (current_doc is None
                                 or current_doc['tier'] != tier):
            commands.append(['unio', 'tier', tier])
        if answers['shared_groups']:
            for agent in sorted(answers['shared_groups']):
                proposed_group = answers['shared_groups'][agent]
                if registered_lead == agent and \
                        accounts.get(agent, agent) != proposed_group:
                    continue
                if current_doc is None or \
                        current_doc['accounts'].get(agent) != proposed_group:
                    commands.append(['unio', 'account', agent,
                                     proposed_group])
        if lead is not None and (current_doc is None
                                 or current_doc['lead_agent'] != lead):
            commands.append(['unio', 'lead', lead])

    unknowns = [
        'capacity/allowance per route: Unknown (no quota probe)',
        'authentication/login state per route: Unknown (no auth probe)',
        'effective model/effort per route: Unknown (not verified by CLI '
        'version or helper presence)',
        'reviewer availability: Unknown',
        'project review policy: not machine-resolved; stricter '
        'requirements may apply',
    ]
    if not tools:
        unknowns.insert(0, 'budget and sequential handoff: Unknown '
                        '(no configured or declared routes)')
        unknowns.insert(0, 'tools/routes: Unknown (none declared or '
                        'configured)')
    if lead is None:
        unknowns.insert(0, 'lead: Unknown (no eligible non-worker-only '
                        'route)')
    if lead_conflict:
        unknowns.insert(0, 'lead: ' + lead_conflict)
    for agent, cur_group, prop_group in account_conflicts:
        cur_desc = cur_group if cur_group is not None else (
            'unmapped (implicit ' + agent + ')')
        unknowns.insert(0, 'account mapping conflict for registered lead '
                        + agent + ': proposed group ' + prop_group
                        + ' differs from current ' + cur_desc
                        + '; reservation preserved (no automatic unregister '
                        'or failing account command emitted)')
    if policy_error:
        unknowns.insert(0, 'current work-policy: unresolved (unreadable '
                            'or malformed) — no setting-changing commands '
                            'are proposed until it is reconciled')
    if lead is not None and not tools:
        unknowns.append('lead ' + lead + ' is not among declared or '
                        'configured routes (none selected)')
    for name in unknown_group:
        unknowns.append(
            'budget group for ' + name + ': Unknown — declare shared_groups '
            'or map it with unio account')
    if tools_unconfigured:
        unknowns.append('not present in agents metadata (no agents.conf '
                        'line): ' + ', '.join(tools_unconfigured))

    notes = [
        'review plan follows the applicable owner/project policy, not the '
        'pace; proposed coverage is one independent external reviewer plus '
        'the lead',
        'reasoning effort, work pace, coordination slots and independent AI '
        'labs are separate; a shared budget does not establish a single '
        'AI lab',
        'mode command uses the canonical public pace (fast/balanced/'
        'thorough) of this baseline; '
        + ('the stored schema-1 value ' + stored_mode
           + ' is retained as compatibility data for older engines'
           if stored_mode is not None else
           'stored schema-1 values (yolo/medium/safe) remain accepted '
           'input aliases and compatibility data for older engines'),
    ]
    if policy_error:
        notes.insert(0, 'diagnostic plan: the existing work-policy is '
                       'unreadable/malformed, so the current state stays '
                       'unresolved and no settings commands are proposed; '
                       'reconcile coord/work-policy.json first')
    if not inside and tools:
        notes.append(
            'unio init precondition: run inside a committed git repo clone '
            '(at least one commit / valid HEAD)')
    if account_conflicts:
        notes.append(
            'registered lead reservation preserved: remapping an already '
            'registered lead requires an explicit owner decision and clear '
            'first, so no failing account command or destructive unregister '
            'was proposed')
    if sequential:
        notes.append(
            'one shared subscription: default is sequential handoff — '
            'explicitly close/retire the lead session and release its '
            'reservation before a worker run, then re-register for later '
            'lead work; never keep an open but unregistered lead and '
            'never kill its CLI')
    if answers['lead_plus_worker'] and single_budget:
        notes.append(
            'lead-plus-one-worker is recorded only as an owner preference '
            'for a future per-task native one-use 15-minute consent and '
            'narrow temporary tier at dispatch; it is never precreated or '
            'persisted by this plan')

    plan = {
        'schema_version': SCHEMA_VERSION,
        'kind': KIND,
        'diagnostic': policy_error,
        'plan_only': True,
        'applied': False,
        'writes': 0,
        'provider_calls': 0,
        'note': NOTE,
        'project': {'root': context['root'], 'inside_project': inside},
        'detected': {'agents': detected,
                     'source': context['agents']['source'],
                     'error': context['agents']['error']},
        'current': {
            'present': current['present'],
            'mode': current_doc['mode'] if current_doc else None,
            'public_pace': MODE_TO_PACE[current_doc['mode']]
            if current_doc else None,
            'tier': current_doc['tier'] if current_doc else None,
            'lead': current_doc['lead_agent'] if current_doc else None,
            'accounts': current_doc['accounts'] if current_doc else None,
            'error': current['error'],
        },
        'answers': dict(answers),
        'proposed': {
            'pace': pace,
            'pace_source': pace_source,
            'stored_mode': stored_mode,
            'tier': tier,
            'tier_source': tier_source,
            'workflows_per_budget': workflows,
            'lead': lead,
            'lead_source': lead_source,
            'budget_groups': groups,
            'single_budget': single_budget,
            'sequential_handoff': sequential,
            'auto_effort': {'route': AUTO_BACKEND_LEAD,
                            'eligible': auto_eligible,
                            'route_command_in_metadata': auto_configured,
                            'capability': 'Unknown',
                            'note': auto_note},
            'review': {'external_reviewers_proposed': 1, 'plus_lead': True,
                       'policy': 'applicable owner/project policy '
                                 '(not machine-resolved)',
                       'stricter_may_apply': True},
            'lead_plus_worker_preference':
                bool(answers['lead_plus_worker'] and single_budget),
        },
        'commands': [{'argv': argv, 'shell': shlex.join(argv)}
                     for argv in commands],
        'starter_prompt': starter_prompt(plan_tools=tools, groups=groups,
                                         pace=pace, tier=tier, lead=lead,
                                         auto_note=auto_note,
                                         sequential=sequential,
                                         preference=bool(
                                             answers['lead_plus_worker']
                                             and single_budget),
                                         goal=answers['goal'],
                                         unknowns=unknowns,
                                         known_count=len(known),
                                         diagnostic=policy_error),
        'unknowns': unknowns,
        'notes': notes,
    }
    return plan


def starter_prompt(plan_tools, groups, pace, tier, lead, auto_note,
                   sequential, preference, goal, unknowns, known_count,
                   diagnostic):
    lines = [
        'You are the proposed lead for this Unio project; this plan is '
        'not applied yet. Inspect the current instructions and settings '
        'first and do only authorized setup; do not start nested '
        'sessions and do not assume this plan was accepted. Plan and '
        'delegate; do not run paid fallback and do not bypass STOP.',
        '',
        'Goal (owner text, verbatim):',
        goal if goal is not None else 'Unknown — ask the owner.',
        '',
    ]
    if pace is not None:
        lines.append('Pace: ' + PACE_DESCRIPTIONS[pace])
        lines.append('Mode: ' + pace + ' (stored schema-1 value '
                     + PACE_TO_MODE[pace] + ').')
    else:
        lines.append('Pace: Unknown — the existing work-policy is '
                     'unreadable; reconcile coord/work-policy.json '
                     'before any settings change.')
    if tier is not None:
        lines.append('Coordination tier: ' + tier + ' — '
                     + TIER_BLURB[tier] + '.')
    else:
        lines.append('Coordination tier: Unknown — reconcile the '
                     'existing work-policy first.')
    lines.append('Routes: ' + (', '.join(
        name + ' (budget group ' + (groups[name] or 'Unknown') + ')'
        for name in plan_tools) if plan_tools
        else 'Unknown — none declared or configured'))
    lines.append('Lead: ' + (lead or 'Unknown') + '. Workers: ' + (
        ', '.join(name for name in plan_tools if name != lead)
        if plan_tools else 'Unknown'))
    lines.append(auto_note + '.')
    lines.append(
        'Review: one independent external reviewer plus the lead, '
        'following the applicable owner/project policy; stricter '
        'requirements may apply.')
    if known_count >= 2:
        lines.append(
            'Independent-lab review: the routes span multiple declared '
            'budget groups, which does not establish independent AI labs '
            'by itself; independent AI lab and reviewer availability stay '
            'Unknown, and a missing independent lab is disclosed, not '
            'assumed.')
    elif known_count == 1:
        lines.append(
            'Independent-lab review: all mapped routes share one budget '
            'group, which does not establish a single AI lab; independent '
            'AI lab and reviewer availability stay Unknown, and a missing '
            'independent lab is disclosed honestly.')
    else:
        lines.append(
            'Independent-lab review: Unknown — budget groups and '
            'independent AI lab availability are not established; a '
            'missing independent lab is disclosed, not assumed.')
    if sequential:
        lines.append(
            'Sequential handoff on one shared subscription: explicitly '
            'close/retire the lead session and release its reservation '
            'before any worker run, then re-register for later lead work. '
            'Never keep an open but unregistered lead and never kill its '
            'CLI.')
    if preference:
        lines.append(
            'Owner preference only: lead plus one shared-budget worker '
            'would need a future per-task native one-use 15-minute consent '
            'and a narrow temporary tier at dispatch; it is not precreated '
            'here.')
    lines.append('Unknowns: ' + '; '.join(unknowns))
    lines.append('')
    lines.append(
        'First slice: follow the project\'s lead/worker policy. When '
        'inline work is allowed, start with a local first trial — one '
        'small end-to-end change plus the meaningful checks you know. '
        'When delegation is required, hand off a bounded slice with '
        'explicit checks, an explicit handoff (what changed, which '
        'checks ran, what remains) and a progress estimate. Keep every '
        'handoff explicit.')
    return '\n'.join(lines)


def render_json(plan):
    return json.dumps(plan, ensure_ascii=True, sort_keys=True, indent=2)


def render_text(plan):
    proposed = plan['proposed']
    current = plan['current']
    lines = ['== unio onboard: read-only plan (not applied) ==',
             'kind     : ' + plan['kind'],
             'note     : ' + plan['note'],
             'project  : ' + (plan['project']['root']
                             if plan['project']['inside_project']
                             else 'not inside a Unio project')]
    if plan['detected']['source']:
        lines.append('agents   : ' + (
            ', '.join(plan['detected']['agents']) or '(none)')
            + ' (source: ' + plan['detected']['source'] + ')')
    else:
        lines.append('agents   : (none — ' + plan['detected']['error'] + ')')
    if plan['project']['inside_project'] and current['present'] \
            and current['mode']:
        lines.append(
            'current  : mode %s (%s), tier %s, lead %s, accounts %s'
            % (current['mode'], current['public_pace'], current['tier'],
               current['lead'] or 'none',
               json.dumps(current['accounts'], sort_keys=True)))
    elif plan['project']['inside_project'] and not current['present']:
        lines.append('current  : no coord/work-policy.json yet (missing '
                     'policy uses defaults: mode medium/balanced, tier low, '
                     'lead none, accounts {})')
    elif plan['project']['inside_project']:
        lines.append('current  : unreadable — ' + (current['error']
                                                  or 'unknown state'))
        if plan['diagnostic']:
            lines.append('state    : unresolved — read-only diagnostic '
                         'plan; no setting-changing commands until the '
                         'existing work-policy is reconciled')
    else:
        lines.append('current  : not a Unio project (new-project defaults '
                     'proposed)')
    answers = plan['answers']
    goal = answers['goal']
    lines.append('answers  : tools=[%s] lead=%s goal=%s pace=%s tier=%s '
                 'shared_groups=%s lead_plus_worker=%s'
                 % (', '.join(answers['tools'] or []),
                    answers['lead'] or 'unspecified',
                    (goal[:60] + '...') if goal and len(goal) > 60
                    else (goal or 'unspecified'),
                    answers['pace'] or 'unspecified',
                    answers['tier'] or 'unspecified',
                    json.dumps(answers['shared_groups'] or {},
                               sort_keys=True),
                    'unspecified' if answers['lead_plus_worker'] is None
                    else str(answers['lead_plus_worker']).lower()))
    lines.append('proposed : pace %s (stored mode %s), tier %s — %s'
                 % (proposed['pace'].capitalize() if proposed['pace']
                    else 'Unknown',
                    proposed['stored_mode'] or 'Unknown',
                    proposed['tier'] or 'Unknown',
                    TIER_BLURB[proposed['tier']] if proposed['tier']
                    else 'one workflow per shared budget not proposed '
                    'until the existing work-policy is reconciled'))
    lines.append('           lead: %s (%s)'
                 % (proposed['lead'] or 'Unknown', proposed['lead_source']))
    lines.append('           groups: ' + (', '.join(
        '%s=%s' % (name, group or 'Unknown')
        for name, group in sorted(proposed['budget_groups'].items()))
        or 'Unknown'))
    lines.append('           shared single budget: %s; sequential handoff: %s'
                 % ('Unknown' if proposed['single_budget'] is None
                    else ('yes' if proposed['single_budget'] else 'no/Unknown'),
                    'Unknown' if proposed['sequential_handoff'] is None
                    else ('yes' if proposed['sequential_handoff'] else 'no')))
    lines.append('review   : one independent external reviewer plus the '
                 'lead, per applicable owner/project policy (not '
                 'machine-resolved; stricter may apply)')
    lines.append('auto     : ' + proposed['auto_effort']['note'])
    lines.append('commands : plan only, NOT run:')
    if plan['commands']:
        for item in plan['commands']:
            lines.append('  $ ' + item['shell'])
    elif plan['diagnostic']:
        lines.append('  (none — diagnostic plan; no settings commands '
                     'until the existing work-policy is reconciled)')
    else:
        lines.append('  (none — existing choices already match the '
                     'proposal)')
    lines.append('starter prompt (copyable):')
    lines.append('-----BEGIN STARTER PROMPT-----')
    lines.extend('  ' + line if line else '' for line
                 in plan['starter_prompt'].splitlines())
    lines.append('-----END STARTER PROMPT-----')
    lines.append('unknowns :')
    lines.extend('  - ' + item for item in plan['unknowns'])
    lines.extend('note     : ' + item for item in plan['notes'])
    return '\n'.join(lines)


def ask(prompt):
    try:
        return input(prompt)
    except EOFError:
        fail('input ended; no plan was produced (nothing was written)')


def ask_valid(prompt, validate, error):
    for _ in range(MAX_ATTEMPTS):
        value = ask(prompt).strip()
        if validate(value):
            return value
        out('unio onboard: ' + error)
    fail('too many invalid answers; no plan was produced')


def interactive_answers(context):
    """Four basic questions in owner order; conditional follow-ups only
    where needed; advanced settings optional."""
    detected = context['agents']['names']
    out('unio onboard: read-only plan; nothing will be applied, written '
        'or launched.')
    shown = ', '.join(detected) if detected else '(no configured agents found)'
    default = ' (Enter = all detected)' if detected else ''
    raw = ask_valid(
        '1. Which AI subscriptions or tools will you use? detected: %s%s\n'
        '   names, separated by spaces or commas: ' % (shown, default),
        lambda v: True, 'unexpected input')
    if not raw and detected:
        tools = list(detected)
    else:
        tools = []
        for name in raw.replace(',', ' ').split():
            if name not in tools:
                tools.append(name)
        for name in tools:
            if not is_label(name):
                fail('invalid tool name: %r' % (name,))

    lead = None
    for _ in range(MAX_ATTEMPTS):
        value = ask(
            '2. Which AI should lead? (a name, or "recommend" to decide '
            'after the goal)\n   lead: ').strip()
        if value == 'recommend':
            lead = value
            break
        if is_worker_only(value):
            out('unio onboard: free worker-only routes cannot lead')
        elif not is_label(value):
            out('unio onboard: lead must be a name or "recommend"')
        elif value not in tools:
            out('unio onboard: lead must be one of the selected tools: '
                + (', '.join(tools) if tools else '(none selected)'))
        else:
            lead = value
            break
    if lead is None:
        fail('too many invalid answers; no plan was produced')

    goal = ask_valid(
        '3. What do you want to build or improve?\n   goal: ',
        lambda v: bool(v) and len(v) <= MAX_GOAL
        and is_plain_text(v),
        'goal must be nonempty printable text of at most %d characters'
        % MAX_GOAL)

    out('4. How would you prefer to work?')
    out('   1. ' + PACE_DESCRIPTIONS['fast'])
    out('   2. ' + PACE_DESCRIPTIONS['balanced'])
    out('   3. ' + PACE_DESCRIPTIONS['thorough'])
    raw = ask_valid('   choice [1-3] (Enter = 2): ',
                    lambda v: v in ('', '1', '2', '3'),
                    'choose 1, 2 or 3')
    pace = {'1': 'fast', '2': 'balanced', '3': 'thorough'}[raw or '2']

    shared_groups = {}
    if len(tools) > 1:
        mapped = context['current']['doc']['accounts'] \
            if context['current']['present'] and context['current']['doc'] \
            else {}
        unmapped = [name for name in tools if name not in mapped]
        if unmapped:
            raw = ask_valid(
                'Do these routes share one subscription/login? '
                '(yes/no/unknown)\n   shared: ',
                lambda v: v in ('yes', 'no', 'unknown'),
                'answer yes, no or unknown')
            if raw == 'yes':
                label = ask_valid(
                    'Shared budget group label for them (shown with unio '
                    'account):\n   label: ',
                    is_label, 'invalid group label')
                for name in unmapped:
                    shared_groups[name] = label
            elif raw == 'no':
                for name in unmapped:
                    shared_groups[name] = name + '-own'

    tier = None
    preference = None
    raw = ask_valid(
        'Adjust advanced settings now? (tier, lead+worker preference) '
        '[y/N]: ', lambda v: v in ('', 'y', 'n', 'yes', 'no'),
        'answer y or n')
    if raw in ('y', 'yes'):
        raw = ask_valid('   tier [low/medium/high] (Enter = low): ',
                        lambda v: v in ('', 'low', 'medium', 'high'),
                        'tier must be low, medium or high')
        tier = raw or 'low'
        raw = ask_valid('   prefer lead plus one shared-budget worker? '
                        '(future per-task native consent only) [y/N]: ',
                        lambda v: v in ('', 'y', 'n', 'yes', 'no'),
                        'answer y or n')
        preference = raw in ('y', 'yes')

    return {'tools': tools, 'lead': lead, 'goal': goal, 'pace': pace,
            'shared_groups': shared_groups or None, 'tier': tier,
            'lead_plus_worker': preference}


def usage():
    return ('usage: unio onboard [--answers FILE] [--json]\n'
            'Read-only quick-onboarding plan: four basic questions '
            '(tools/subscriptions, lead choice, goal, preferred pace),\n'
            'a current-versus-proposed workflow, exact native commands '
            'and a copyable starter prompt.\n'
            'Plan only: nothing is applied, written or launched; no '
            'agent/model/auth/quota probes. Works outside projects.\n'
            'Noninteractive use requires --answers FILE (bounded strict '
            'JSON, schema 1); it never waits for input.\n'
            'See docs/QUICK-ONBOARDING.md.')


def main():
    args = sys.argv[1:]
    as_json = False
    answers_path = None
    pending_answers = False
    for arg in args:
        if pending_answers:
            if answers_path is not None:
                fail('duplicate --answers')
            answers_path = arg
            pending_answers = False
        elif arg == '--answers':
            if answers_path is not None:
                fail('duplicate --answers')
            pending_answers = True
        elif arg == '--json':
            if as_json:
                fail('duplicate --json')
            as_json = True
        elif arg in ('--help', '-h'):
            out(usage())
            return
        else:
            fail('unsupported argument: %s\n%s' % (arg, usage()))
    if pending_answers:
        fail('--answers requires a file path')

    root = find_project_root()
    context = {'root': root,
               'agents': read_agents_metadata(root),
               'current': read_current_policy(root)}

    if answers_path is not None:
        answers = normalize_answers(load_answers(answers_path))
    elif sys.stdin.isatty():
        answers = normalize_answers(
            dict(interactive_answers(context), schema_version=SCHEMA_VERSION))
    else:
        fail('noninteractive use requires --answers FILE (or --help); '
             'not waiting for input')

    plan = build_plan(answers, context)
    if as_json:
        out(render_json(plan))
    else:
        out(render_text(plan))


if __name__ == '__main__':
    main()
