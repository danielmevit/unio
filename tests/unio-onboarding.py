#!/usr/bin/env python3
# Unio — Copyright (C) 2026 damt.xyz and contributors
# SPDX-License-Identifier: Apache-2.0; see LICENSE and NOTICE.
"""Quick-onboarding planner tests (docs/QUICK-ONBOARDING.md).

Offline installed-engine fixtures only: isolated temp installs and fake
agents metadata, never real coord stores, global config or providers.
Proves the read-only `unio onboard` contract: help outside projects,
noninteractive refusal without answers (never hangs), strict bounded
answers JSON, the four owner-ordered questions with descriptions-first
pace choices (driven through a real pseudo-terminal), public
Fast/Balanced/Thorough paces with legacy input normalization, an
explicit lead being one of the selected tools (declared future tools
need no network), managed-Codex AUTO eligibility kept separate from
Unknown capability, canonical fast/balanced/thorough commands with
stored schema-1 values as compatibility data, a conditional proposed-
lead starter prompt with honest independent-lab disclosure, budget
grouping from real account mapping or declared shared groups only,
sequential handoff on one subscription, worker-only lead refusal, a
read-only diagnostic (no setter commands) for unreadable work-policy
or project agents.conf state, Unknowns without invention, opaque goal
text, zero writes/provider calls, deterministic output and installer
embedding parity.
"""
import json
import os
import pty
import select
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTE = ('plan only; nothing was applied, written or launched; provider '
        'calls 0; this does not claim authorization, readiness or acceptance')

# Test fixtures must live outside any real Unio project: an ambient
# TMPDIR/TEMP/TMP inside a coord/+wt/ layout would make the planner's
# read-only project walk-up find the real project and read its coord
# state instead of the isolated fixtures.
for _temp_var in ('TMPDIR', 'TEMP', 'TMP'):
    os.environ.pop(_temp_var, None)


def tree_digest(path):
    """Deterministic digest of a directory tree (files, links, modes)."""
    path = Path(path)
    items = []
    for child in sorted(path.rglob('*')):
        rel = str(child.relative_to(path))
        if child.is_symlink():
            items.append((rel, 'link', os.readlink(child)))
        elif child.is_file():
            items.append((rel, 'file', child.read_bytes()))
        else:
            items.append((rel, 'dir', None))
    return items


class Onboarding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='onboarding install ')
        cls.addClassCleanup(cls.temp.cleanup)
        cls.install = Path(cls.temp.name)
        cls.env = {k: v for k, v in os.environ.items()
                   if not k.startswith(('UNIO_', 'PYTHON', 'GIT_')) and k != 'BASH_ENV'}
        tmp = cls.install / 'tmp'
        tmp.mkdir()
        cls.env.update(UNIO_BIN_DIR=str(cls.install / 'bin'),
                       UNIO_CONF_DIR=str(cls.install / 'conf'),
                       UNIO_COMPLETION_DIR=str(cls.install / 'completion'),
                       UNIO_AUTO_VERIFY='0', UNIO_AUTO_OFF='0', UNIO_AUTO_SYNC='0',
                       UNIO_CLI_UPDATES_OFFLINE='1',
                       UNIO_TIMEOUT='30', GIT_CONFIG_GLOBAL='/dev/null',
                       GIT_CONFIG_NOSYSTEM='1', GIT_AUTHOR_NAME='mock',
                       GIT_COMMITTER_NAME='mock', GIT_AUTHOR_EMAIL='mock@test.invalid',
                       GIT_COMMITTER_EMAIL='mock@test.invalid',
                       PYTHONDONTWRITEBYTECODE='1', TMPDIR=str(tmp),
                       LC_ALL='C.UTF-8', LANG='C.UTF-8')
        copy = cls.install / 'copied standalone installer.sh'
        copy.write_bytes((ROOT / 'unio-install.sh').read_bytes())
        p = subprocess.run(['bash', str(copy)], cwd=cls.install, env=cls.env,
                           capture_output=True, text=True, timeout=180)
        assert p.returncode == 0, p.stderr
        cls.engine = str(cls.install / 'bin' / 'unio')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(
            prefix='onboarding case ', dir=self.__class__.env['TMPDIR'])
        self.addCleanup(self.temp.cleanup)
        self.case = Path(self.temp.name)
        self.env = dict(self.__class__.env)
        self.env['TMPDIR'] = str(self.case)
        self.conf_dir = self.case / 'conf'
        self.conf_dir.mkdir()
        shutil.copytree(self.install / 'conf' / 'templates',
                        self.conf_dir / 'templates')
        shutil.copytree(self.install / 'conf' / 'lib', self.conf_dir / 'lib')
        self.env['UNIO_CONF_DIR'] = str(self.conf_dir)
        self.write_conf('mock=bash -c "exit 0"\n'
                        'codex=codex exec x\n'
                        'claude=claude -p\n')

    def write_conf(self, text):
        (self.conf_dir / 'agents.conf').write_text(text, encoding='utf-8')

    def call(self, args, code=0, env=None, cwd=None, stdin=subprocess.DEVNULL,
             timeout=60):
        p = subprocess.run(args, cwd=cwd or self.case, env=env or self.env,
                           capture_output=True, text=True, timeout=timeout,
                           stdin=stdin)
        if code is not None:
            self.assertEqual(p.returncode, code,
                             (args, p.stdout[-4000:], p.stderr[-2000:]))
        return p

    def unio(self, *args, code=0, env=None, cwd=None, **kwargs):
        return self.call([self.engine, *args], code=code, env=env,
                         cwd=cwd or self.case, **kwargs)

    def answers(self, doc, name='answers.json'):
        path = self.case / name
        if isinstance(doc, (dict, list)):
            path.write_text(json.dumps(doc), encoding='utf-8')
        else:
            path.write_text(doc, encoding='utf-8')
        return str(path)

    def plan(self, doc, code=0, as_json=True, name='answers.json', **kwargs):
        args = ['onboard', '--answers', self.answers(doc, name)]
        if as_json:
            args.append('--json')
        p = self.unio(*args, code=code, **kwargs)
        return (json.loads(p.stdout) if as_json and code == 0 else p)

    def basic(self, **extra):
        doc = {'schema_version': 1, 'tools': ['codex', 'claude'],
               'lead': 'recommend', 'goal': 'build a demo site',
               'pace': 'balanced'}
        doc.update(extra)
        return doc

    # ------------------------------------------------------------ surfaces

    def test_help_outside_project(self):
        p = self.unio('onboard', '--help')
        self.assertIn('usage: unio onboard [--answers FILE] [--json]', p.stdout)
        self.assertIn('Plan only', p.stdout)
        self.assertIn('docs/QUICK-ONBOARDING.md', p.stdout)
        self.assertNotIn('Unknown', p.stdout.splitlines()[0])
        help_text = self.unio('help').stdout
        self.assertIn('unio onboard [--answers FILE] [--json]', help_text)
        self.assertIn('docs/QUICK-ONBOARDING.md', help_text)
        starters = (ROOT / 'docs' / 'ai' / 'NEW-USER-STARTERS.md').read_text(
            encoding='utf-8')
        self.assertIn('unio onboard', starters)

    def test_completion_registers_onboard(self):
        self.assertEqual(self.complete(['unio', 'onboard', '']),
                         ['--answers', '--json', '--help'])
        self.assertEqual(self.complete(['unio', 'onboard', '--json', '']),
                         ['--answers', '--json', '--help'])

    def complete(self, words):
        script = (self.install / 'completion' / 'unio').read_text(encoding='utf-8')
        quoted = ' '.join("'%s'" % w.replace("'", "'\\''") for w in words)
        prog = ('%s\nCOMP_WORDS=(%s)\nCOMP_CWORD=%d\nCOMPREPLY=()\n_unio\n'
                "printf '%%s\\n' \"${COMPREPLY[@]}\"\n"
                % (script, quoted, len(words) - 1))
        p = subprocess.run(['bash'], input=prog, capture_output=True, text=True,
                          env=self.env, cwd=self.case, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return [line for line in p.stdout.splitlines() if line]

    def test_noninteractive_without_answers_never_hangs(self):
        start = time.monotonic()
        p = self.unio('onboard', code=2)
        self.assertLess(time.monotonic() - start, 30)
        self.assertIn('--answers', p.stderr)
        self.assertIn('not waiting for input', p.stderr)
        self.assertEqual(p.stdout, '')

    def test_unsupported_arguments(self):
        for bad in (['onboard', '--json', '--json'], ['onboard', 'extra'],
                    ['onboard', '--answers'], ['onboard', '--bogus']):
            p = self.unio(*bad, code=2)
            self.assertIn('unio onboard:', p.stderr)

    # ------------------------------------------------------ answers bounds

    def test_malformed_answers_rejected(self):
        cases = [
            '{"schema_version": 1, "goal": "x", "goal": "y"}',      # duplicate key
            '{"schema_version": 1, "bogus": true}',                 # unknown key
            '{"schema_version": 2}',                               # bad schema
            '{}',                                                 # missing schema
            '{"schema_version": 1, "tools": "codex"}',             # wrong type
            '{"schema_version": 1, "tools": []}',                   # empty tools
            '{"schema_version": 1, "tools": ["codex", "codex"]}',   # duplicate
            '{"schema_version": 1, "tools": ["a/b"]}',              # path char
            '{"schema_version": 1, "tools": ["-x"]}',               # dash name
            '{"schema_version": 1, "goal": "x\\u0007y"}',           # control char
            '{"schema_version": 1, "goal": "' + 'g' * 4097 + '"}',  # oversize
            '{"schema_version": 1, "pace": "quick"}',              # bad pace
            '{"schema_version": 1, "tier": "huge"}',                # bad tier
            '{"schema_version": 1, "lead_plus_worker": "yes"}',     # not bool
            '{"schema_version": 1, "shared_groups": {"a b": "g"}}',  # bad label
            'not json at all',
            '[]',
        ]
        for text in cases:
            p = self.unio('onboard', '--answers', self.answers(text),
                           '--json', code=2)
            self.assertIn('unio onboard:', p.stderr)

    def test_answers_file_failures_honest(self):
        missing = self.unio('onboard', '--answers',
                            str(self.case / 'no such file.json'), code=2)
        self.assertIn('cannot read answers file', missing.stderr)
        oversize = self.case / 'big.json'
        oversize.write_text('{"schema_version": 1, "goal": "' + 'x' * 70000
                           + '"}', encoding='utf-8')
        p = self.unio('onboard', '--answers', str(oversize), code=2)
        self.assertIn('exceeds bound', p.stderr)

    def test_answers_path_with_spaces(self):
        doc = self.basic()
        path = self.answers(doc, name='my answers with spaces.json')
        p = self.unio('onboard', '--answers', path, '--json', code=0)
        self.assertEqual(json.loads(p.stdout)['kind'], 'onboarding-plan')

    # ------------------------------------------------------------- paces

    def test_public_and_legacy_pace_inputs_normalize(self):
        expected = {'fast': ('fast', 'yolo'), 'yolo': ('fast', 'yolo'),
                    'balanced': ('balanced', 'medium'),
                    'medium': ('balanced', 'medium'),
                    'thorough': ('thorough', 'safe'), 'safe': ('thorough', 'safe')}
        for raw, (pace, mode) in expected.items():
            doc = self.basic(pace=raw)
            plan = self.plan(doc)
            self.assertEqual(plan['proposed']['pace'], pace, raw)
            self.assertEqual(plan['proposed']['stored_mode'], mode, raw)
            self.assertIn(plan['proposed']['pace'].capitalize(),
                          plan['starter_prompt'])

    def test_descriptions_before_labels_in_help_and_prompt(self):
        # Each pace description leads with the human description and puts
        # the label after it, per the frozen contract wording.
        for pace, description in (
                ('fast', 'Build quickly — Fast'),
                ('balanced', 'Keep a balance — Balanced'),
                ('thorough', 'Check thoroughly — Thorough')):
            plan = self.plan(self.basic(pace=pace))
            self.assertIn(description, plan['starter_prompt'])
            self.assertLess(plan['starter_prompt'].index(description),
                            plan['starter_prompt'].index(
                                description.split(' — ')[1] + ':'))
        # The interactive question shows all three descriptions before the
        # choice prompt (exercised through a real pty below).

    def test_commands_use_canonical_public_paces(self):
        # The baseline now accepts fast/balanced/thorough argv; fresh
        # plans must not promote the legacy yolo command, while the
        # stored schema-1 value stays compatibility data.
        for pace, stored in (('fast', 'yolo'), ('balanced', 'medium'),
                             ('thorough', 'safe')):
            plan = self.plan(self.basic(pace=pace))
            shells = [c['shell'] for c in plan['commands']]
            self.assertIn('unio mode ' + pace, shells, pace)
            self.assertNotIn('unio mode ' + stored, shells, pace)
            self.assertEqual(plan['proposed']['stored_mode'], stored)
            self.assertNotIn('unio mode yolo', plan['starter_prompt'])
        joined = ' '.join(self.plan(self.basic(pace='fast'))['notes'])
        self.assertIn('canonical public pace', joined)
        self.assertIn('compatibility data', joined)
        self.assertNotIn('unio mode yolo',
                         self.unio('onboard', '--help').stdout)

    def test_starter_prompt_is_conditional_and_honest(self):
        plan = self.plan(self.basic())
        prompt = plan['starter_prompt']
        self.assertIn('proposed lead', prompt)
        self.assertNotIn('registered lead', prompt)
        self.assertIn('this plan is not applied yet', prompt)
        self.assertIn('Inspect the current instructions and settings',
                      prompt)
        self.assertIn('do only authorized setup', prompt)
        self.assertIn('do not start nested sessions', prompt)
        self.assertIn('do not assume this plan was accepted', prompt)
        # The first slice follows the project's lead/worker policy; an
        # inline local trial is conditional, not universal.
        self.assertIn("follow the project's lead/worker policy", prompt)
        self.assertIn('When inline work is allowed', prompt)
        self.assertIn('When delegation is required', prompt)
        self.assertIn('Independent-lab review', prompt)

    def test_independent_lab_gap_disclosed_on_one_and_multiple_budgets(self):
        # One shared budget does not establish a single AI lab; reviewer and
        # lab independence stay Unknown and the gap is disclosed honestly.
        plan = self.plan(self.basic(
            shared_groups={'codex': 'chatgpt', 'claude': 'chatgpt'}))
        self.assertIn('all mapped routes share one budget group',
                      plan['starter_prompt'])
        self.assertIn('does not establish a single AI lab',
                      plan['starter_prompt'])
        self.assertIn('stay Unknown', plan['starter_prompt'])
        self.assertIn('disclosed honestly', plan['starter_prompt'])
        self.assertIn('a shared budget does not establish a single AI lab',
                      ' '.join(plan['notes']))
        self.assertIn('reasoning effort, work pace, coordination slots and '
                      'independent AI labs are separate',
                      ' '.join(plan['notes']))
        # Multiple declared budget groups do not establish independent AI
        # labs by themselves either.
        multi = self.plan(self.basic(
            shared_groups={'codex': 'acct-a', 'claude': 'acct-b'}))
        self.assertFalse(multi['proposed']['single_budget'])
        self.assertFalse(multi['proposed']['sequential_handoff'])
        self.assertIn('multiple declared budget groups',
                      multi['starter_prompt'])
        self.assertIn('does not establish independent AI labs by itself',
                      multi['starter_prompt'])
        self.assertIn('stay Unknown', multi['starter_prompt'])
        # Unknown grouping never claims an independent lab either.
        plan = self.plan(self.basic())
        self.assertIn('Independent-lab review: Unknown',
                      plan['starter_prompt'])

    # ------------------------------------------------- budgets and groups

    def test_declared_shared_groups_one_budget_sequential(self):
        plan = self.plan(self.basic(
            shared_groups={'codex': 'chatgpt', 'claude': 'chatgpt'}))
        proposed = plan['proposed']
        self.assertTrue(proposed['single_budget'])
        self.assertTrue(proposed['sequential_handoff'])
        self.assertEqual(proposed['workflows_per_budget'], 1)
        self.assertEqual(proposed['budget_groups'],
                         {'codex': 'chatgpt', 'claude': 'chatgpt'})
        shells = [c['shell'] for c in plan['commands']]
        self.assertIn('unio account codex chatgpt', shells)
        self.assertIn('unio account claude chatgpt', shells)
        joined = ' '.join(plan['notes'])
        self.assertIn('close/retire the lead session', joined)
        self.assertIn('release its reservation', joined)
        self.assertIn('re-register', joined)
        self.assertIn('never kill its CLI', joined)
        self.assertFalse(any('kill' in s and s.startswith('unio kill')
                              for s in shells))

    def test_unknown_groups_are_not_invented(self):
        plan = self.plan(self.basic())  # no mapping, no declaration
        proposed = plan['proposed']
        self.assertFalse(proposed['single_budget'])
        self.assertFalse(proposed['sequential_handoff'])
        self.assertEqual(proposed['budget_groups'],
                         {'codex': None, 'claude': None})
        self.assertTrue(any('budget group for claude: Unknown' in u
                            for u in plan['unknowns']))
        self.assertTrue(any('declare shared_groups' in u
                            for u in plan['unknowns']))

    def test_real_account_mapping_derives_budget(self):
        self.init_project()
        # The real existing account mapping is the native work-policy
        # state. (`unio account` itself hits a pre-existing engine bug in
        # this environment, unrelated to this slice; the state file is
        # the authoritative mapping this planner must read.)
        (self.coord / 'work-policy.json').write_text(json.dumps({
            'schema_version': 1, 'mode': 'medium', 'tier': 'low',
            'lead_agent': 'mock', 'accounts': {'mock': 'shared'}}),
            encoding='utf-8')
        doc = {'schema_version': 1, 'tools': ['mock'], 'lead': 'mock',
               'goal': 'improve the docs', 'pace': 'thorough'}
        plan = self.plan(doc, cwd=self.repo)
        self.assertEqual(plan['proposed']['budget_groups'], {'mock': 'shared'})
        self.assertTrue(plan['proposed']['single_budget'])
        self.assertTrue(plan['proposed']['sequential_handoff'])
        self.assertEqual(plan['proposed']['lead'], 'mock')
        self.assertEqual(plan['proposed']['lead_source'], 'answers')

    def test_lead_counts_toward_the_one_workflow_budget(self):
        plan = self.plan(self.basic(
            shared_groups={'codex': 'chatgpt', 'claude': 'chatgpt'}))
        self.assertIn('including the lead', plan['starter_prompt'])
        self.assertEqual(plan['proposed']['workflows_per_budget'], 1)

    def test_lead_plus_worker_is_preference_only(self):
        plan = self.plan(self.basic(
            shared_groups={'codex': 'chatgpt', 'claude': 'chatgpt'},
            lead_plus_worker=True))
        self.assertTrue(plan['proposed']['lead_plus_worker_preference'])
        joined = ' '.join(plan['notes'])
        self.assertIn('one-use 15-minute consent', joined)
        self.assertIn('never precreated or persisted', joined)
        self.assertFalse(any(c['shell'].startswith('unio lead-budget')
                             for c in plan['commands']))

    # --------------------------------------------------------------- lead

    def test_worker_only_routes_cannot_lead(self):
        for name in ('copilot', 'perplexity', 'glm-free', 'zen-helper'):
            p = self.unio('onboard', '--answers',
                          self.answers(self.basic(lead=name)), '--json', code=2)
            self.assertIn('worker-only route cannot be lead', p.stderr)

    def test_recommendation_deferred_until_goal(self):
        plan = self.plan(self.basic())  # lead: recommend, goal known
        self.assertEqual(plan['proposed']['lead'], 'codex')
        self.assertEqual(plan['proposed']['lead_source'], 'recommended')
        # Deterministic preference: codex before claude even if reversed.
        plan2 = self.plan(self.basic(tools=['claude', 'codex']))
        self.assertEqual(plan2['proposed']['lead'], 'codex')

    def test_no_eligible_lead_stays_unknown(self):
        plan = self.plan({'schema_version': 1, 'tools': ['copilot'],
                          'lead': 'recommend', 'goal': 'chores',
                          'pace': 'fast'})
        self.assertIsNone(plan['proposed']['lead'])
        self.assertEqual(plan['proposed']['lead_source'], 'Unknown')
        self.assertTrue(any('lead: Unknown' in u for u in plan['unknowns']))

    def test_explicit_lead_must_be_a_selected_tool(self):
        # Selected tools [codex] plus explicit lead claude used to build
        # an impossible plan (init codex, lead claude, no group for the
        # lead); it must be a clear actionable error instead.
        p = self.unio('onboard', '--answers',
                      self.answers(self.basic(tools=['codex'],
                                              lead='claude')),
                      '--json', code=2)
        self.assertIn('explicit lead must be one of the selected tools',
                      p.stderr)
        self.assertIn('codex', p.stderr)
        self.assertIn('add it to the tools answer', p.stderr)
        self.assertEqual(p.stdout, '')

    def test_declared_future_tool_can_be_named_lead(self):
        # Naming an explicitly declared but unconfigured future tool
        # needs no network, auth or probe; it is only flagged as not
        # present in the agents metadata.
        plan = self.plan(self.basic(tools=['codex', 'futuretool'],
                                    lead='futuretool'))
        self.assertEqual(plan['proposed']['lead'], 'futuretool')
        self.assertEqual(plan['proposed']['lead_source'], 'answers')
        self.assertTrue(any('not present in agents metadata' in u
                            and 'futuretool' in u
                            for u in plan['unknowns']))

    def test_existing_lead_outside_selected_tools_surfaced(self):
        # An existing lead outside a newly explicit selected list is
        # surfaced as an unresolved conflict, never silently kept in an
        # impossible plan.
        self.init_project()
        self.unio('lead', 'mock', cwd=self.repo)
        doc = {'schema_version': 1, 'tools': ['codex'], 'goal': 'x',
               'pace': 'fast'}
        plan = self.plan(doc, cwd=self.repo)
        self.assertIsNone(plan['proposed']['lead'])
        self.assertEqual(plan['proposed']['lead_source'], 'Unknown')
        joined = ' '.join(plan['unknowns'])
        self.assertIn('existing lead mock', joined)
        self.assertIn('not among the selected tools', joined)
        self.assertIn('add it to the tools answer', joined)
        shells = [c['shell'] for c in plan['commands']]
        self.assertFalse(any(s.startswith('unio lead') for s in shells))

    def test_existing_lead_inside_selected_tools_preserved(self):
        self.init_project()
        self.unio('lead', 'mock', cwd=self.repo)
        doc = {'schema_version': 1, 'tools': ['mock', 'codex'],
               'goal': 'x', 'pace': 'fast'}
        plan = self.plan(doc, cwd=self.repo)
        self.assertEqual(plan['proposed']['lead'], 'mock')
        self.assertEqual(plan['proposed']['lead_source'], 'existing')

    # ------------------------------------------------------- auto effort

    def test_auto_effort_eligibility_separate_from_capability(self):
        # A configured codex route line proves neither an installed
        # managed command nor advertised model efforts; eligibility and
        # capability stay separate and no agent is run to discover it.
        plan = self.plan(self.basic(lead='codex'))
        auto = plan['proposed']['auto_effort']
        self.assertTrue(auto['eligible'])
        self.assertTrue(auto['route_command_in_metadata'])
        self.assertEqual(auto['capability'], 'Unknown')
        self.assertIn('proves neither an installed managed command nor '
                      'advertised model efforts', auto['note'])
        self.assertIn('protocol compatibility or ownership', auto['note'])
        self.assertIn('no configured agent is run to discover it',
                      auto['note'])
        self.assertIn('explicit work kinds', auto['note'])
        self.assertIn('manually recorded terminal wakeups', auto['note'])
        self.assertIn('no automatic planning detector', auto['note'])
        self.assertIn('hands-free scheduler', auto['note'])
        self.assertIn('unmanaged TUI adoption', auto['note'])
        self.assertIn('a pasted prompt never launches a nested managed '
                      'lead', auto['note'])
        text = json.dumps(plan)
        self.assertNotIn('verified by version', text)

    def test_auto_effort_other_backend_distinct_from_unverified_codex(self):
        plan = self.plan(self.basic(lead='claude'))
        auto = plan['proposed']['auto_effort']
        self.assertFalse(auto['eligible'])
        self.assertEqual(auto['capability'], 'Unknown')
        self.assertIn('unsupported fixed backend', auto['note'])
        self.assertIn('distinct from unverified Codex capability',
                      auto['note'])

        self.write_conf('claude=claude -p\n')  # codex route absent
        plan = self.plan(self.basic(lead='codex'))
        auto = plan['proposed']['auto_effort']
        # Eligibility is route-level, not metadata-presence-level.
        self.assertTrue(auto['eligible'])
        self.assertFalse(auto['route_command_in_metadata'])
        self.assertEqual(auto['capability'], 'Unknown')
        self.assertIn('no codex route command is present', auto['note'])

        plan = self.plan({'schema_version': 1, 'tools': ['copilot'],
                          'lead': 'recommend', 'goal': 'chores',
                          'pace': 'fast'})
        auto = plan['proposed']['auto_effort']
        self.assertFalse(auto['eligible'])
        self.assertIn('unresolved lead', auto['note'])

    # ---------------------------------------------------------- unknowns

    def test_unknowns_without_invention(self):
        plan = self.plan(self.basic())
        unknowns = ' '.join(plan['unknowns'])
        for fragment in ('capacity/allowance', 'authentication/login',
                        'effective model/effort', 'reviewer availability',
                        'project review policy'):
            self.assertIn(fragment, unknowns)
        self.assertIn('Unknown', unknowns)
        text = json.dumps(plan)
        self.assertNotIn('gpt-5', text.lower())
        self.assertNotIn('quota ok', text.lower())

    def test_unconfigured_tools_flagged(self):
        plan = self.plan(self.basic(tools=['codex', 'zzz']))
        self.assertTrue(any('not present in agents metadata' in u
                            and 'zzz' in u for u in plan['unknowns']))

    def test_missing_agents_conf_honest(self):
        (self.conf_dir / 'agents.conf').unlink()
        plan = self.plan(self.basic())
        self.assertEqual(plan['detected']['agents'], [])
        self.assertIn('no agents.conf', plan['detected']['error'])
        self.assertEqual(plan['detected']['source'], None)

    # ------------------------------------------------- opaque goal text

    def test_goal_text_is_opaque_data(self):
        poison = ('build "$(rm -rf /tmp/unio-ob-sentinel)" '
                  '`id` && echo pwned; cat /etc/passwd')
        plan = self.plan(self.basic(goal=poison))
        self.assertIn(poison, plan['starter_prompt'])
        self.assertEqual(plan['answers']['goal'], poison)
        for command in plan['commands']:
            self.assertNotIn('rm -rf', command['shell'])
            self.assertNotIn('sentinel', command['shell'])
        self.assertFalse(Path('/tmp/unio-ob-sentinel').exists())

    # -------------------------------------------------- existing project

    def init_project(self):
        self.project = self.case / 'project'
        self.repo = self.project / 'repo'
        self.repo.mkdir(parents=True)
        self.call(['git', 'init', '-q', '-b', 'dev'], cwd=self.repo)
        (self.repo / 'baseline.txt').write_text('baseline\n')
        self.call(['git', 'add', 'baseline.txt'], cwd=self.repo)
        self.call(['git', 'commit', '-qm', 'initial'], cwd=self.repo)
        self.unio('init', 'mock', cwd=self.repo)
        self.coord = self.project / 'coord'

    def test_existing_choices_preserved_when_unspecified(self):
        self.init_project()
        self.unio('mode', 'safe', cwd=self.repo)
        self.unio('tier', 'medium', cwd=self.repo)
        self.unio('lead', 'mock', cwd=self.repo)
        doc = {'schema_version': 1, 'goal': 'keep going'}
        plan = self.plan(doc, cwd=self.repo)
        self.assertEqual(plan['current']['mode'], 'safe')
        self.assertEqual(plan['current']['public_pace'], 'thorough')
        self.assertEqual(plan['current']['tier'], 'medium')
        self.assertEqual(plan['current']['lead'], 'mock')
        proposed = plan['proposed']
        self.assertEqual(proposed['pace'], 'thorough')
        self.assertEqual(proposed['pace_source'], 'existing')
        self.assertEqual(proposed['tier'], 'medium')
        self.assertEqual(proposed['tier_source'], 'existing')
        self.assertEqual(proposed['lead'], 'mock')
        self.assertEqual(proposed['lead_source'], 'existing')
        self.assertEqual(plan['commands'], [])

    def test_new_project_defaults_balanced_conservative(self):
        plan = self.plan({'schema_version': 1, 'goal': 'start something'})
        proposed = plan['proposed']
        self.assertEqual(proposed['pace'], 'balanced')
        self.assertEqual(proposed['pace_source'], 'default')
        self.assertEqual(proposed['tier'], 'low')
        self.assertEqual(proposed['tier_source'], 'default')
        self.assertEqual(proposed['workflows_per_budget'], 1)

    def test_unreadable_policy_is_diagnostic_not_default_setters(self):
        # A malformed current work-policy must not become an invented
        # default setter sequence: the plan is a read-only diagnostic
        # with unresolved state and no setting-changing commands.
        self.init_project()
        (self.coord / 'work-policy.json').write_text('{not json',
                                                     encoding='utf-8')
        doc = {'schema_version': 1, 'goal': 'keep going'}
        plan = self.plan(doc, cwd=self.repo)
        self.assertTrue(plan['project']['inside_project'])
        self.assertTrue(plan['diagnostic'])
        self.assertIn('unreadable work-policy.json',
                      plan['current']['error'])
        proposed = plan['proposed']
        self.assertIsNone(proposed['pace'])
        self.assertEqual(proposed['pace_source'], 'unresolved')
        self.assertIsNone(proposed['stored_mode'])
        self.assertIsNone(proposed['tier'])
        self.assertEqual(proposed['tier_source'], 'unresolved')
        self.assertIsNone(proposed['workflows_per_budget'])
        self.assertEqual(plan['commands'], [])
        joined = ' '.join(plan['unknowns'])
        self.assertIn('current work-policy: unresolved', joined)
        self.assertIn('no setting-changing commands', joined)
        self.assertIn('reconcile', joined)
        self.assertIn('reconcile coord/work-policy.json',
                      ' '.join(plan['notes']))
        text = self.unio('onboard', '--answers', self.answers(doc),
                         cwd=self.repo).stdout
        self.assertIn('read-only diagnostic plan', text)
        self.assertIn('plan only, NOT run', text)
        self.assertNotIn('$ unio mode', text)
        self.assertNotIn('$ unio tier', text)
        self.assertNotIn('$ unio lead', text)
        self.assertNotIn('$ unio account', text)

    def test_absent_policy_is_different_from_unreadable(self):
        # Outside any project there is no policy at all: honest
        # new-project defaults still apply (no diagnostic).
        plan = self.plan({'schema_version': 1, 'goal': 'start something'})
        self.assertFalse(plan['diagnostic'])
        self.assertEqual(plan['proposed']['pace'], 'balanced')
        self.assertEqual(plan['proposed']['pace_source'], 'default')

    def test_malformed_policy_variants_are_clean_diagnostics(self):
        # Strict schema handling must match the claimed strictness:
        # duplicates, nonfinite constants and wrong types are all
        # unresolved diagnostics, never tracebacks or guessed values.
        self.init_project()
        cases = [
            '{"schema_version": 1, "mode": "medium", "tier": "low", '
            '"mode": "safe"}',
            '{"schema_version": 1, "mode": "medium", "tier": "low", '
            '"accounts": {"mock": NaN}}',
            '{"schema_version": true, "mode": "medium", "tier": "low"}',
            '{"schema_version": 1, "mode": ["fast"], "tier": "low"}',
            '{"schema_version": 1, "mode": "medium", "tier": "low", '
            '"lead_agent": "a b"}',
            '{"schema_version": 1, "mode": "medium", "tier": "low", '
            '"accounts": {"mock": "a b"}}',
        ]
        for text in cases:
            (self.coord / 'work-policy.json').write_text(
                text, encoding='utf-8')
            plan = self.plan({'schema_version': 1, 'goal': 'x'},
                             cwd=self.repo)
            self.assertTrue(plan['diagnostic'], text)
            self.assertIsNone(plan['current']['mode'])
            self.assertIsNotNone(plan['current']['error'])
            self.assertEqual(plan['commands'], [], text)

    def test_unreadable_project_agents_conf_no_silent_global_fallback(self):
        # An existing unreadable project agents.conf must not silently
        # fall back to global metadata as if the override were absent.
        self.init_project()
        (self.coord / 'agents.conf').write_bytes(b'mock=bash\xff\n')
        plan = self.plan({'schema_version': 1, 'goal': 'x'}, cwd=self.repo)
        self.assertEqual(plan['detected']['agents'], [])
        self.assertIn('not valid UTF-8', plan['detected']['error'])
        self.assertEqual(plan['detected']['source'],
                        str(self.coord / 'agents.conf'))
        # The global names (mock, codex, claude) were not picked up.
        self.assertNotIn('codex', plan['detected']['agents'])

    def test_missing_project_agents_conf_still_uses_global(self):
        self.init_project()
        self.assertFalse((self.coord / 'agents.conf').exists())
        plan = self.plan({'schema_version': 1, 'goal': 'x'}, cwd=self.repo)
        self.assertEqual(plan['detected']['source'],
                         str(self.conf_dir / 'agents.conf'))
        self.assertIn('codex', plan['detected']['agents'])

    # ------------------------------------------------------ read-only

    def test_zero_writes_and_zero_provider_calls(self):
        self.init_project()
        before_project = tree_digest(self.project)
        before_conf = tree_digest(self.conf_dir)
        doc = self.basic(shared_groups={'codex': 'chatgpt'})
        plan = self.plan(doc, cwd=self.repo)
        self.assertTrue(plan['plan_only'])
        self.assertFalse(plan['applied'])
        self.assertEqual(plan['writes'], 0)
        self.assertEqual(plan['provider_calls'], 0)
        self.assertEqual(plan['note'], NOTE)
        self.assertEqual(tree_digest(self.project), before_project)
        self.assertEqual(tree_digest(self.conf_dir), before_conf)
        outside = self.plan(self.basic())
        self.assertFalse(outside['project']['inside_project'])
        self.assertEqual(outside['writes'], 0)

    def test_deterministic_output(self):
        doc = self.basic()
        first = self.unio('onboard', '--answers', self.answers(doc, 'a.json'),
                          '--json')
        second = self.unio('onboard', '--answers', self.answers(doc, 'b.json'),
                           '--json')
        self.assertEqual(first.stdout, second.stdout)
        first = self.unio('onboard', '--answers', self.answers(doc, 'a.json'))
        second = self.unio('onboard', '--answers', self.answers(doc, 'b.json'))
        self.assertEqual(first.stdout, second.stdout)

    def test_text_and_json_aligned(self):
        doc = self.basic()
        text = self.unio('onboard', '--answers', self.answers(doc)).stdout
        plan = self.plan(doc)
        self.assertIn('== unio onboard: read-only plan (not applied) ==', text)
        self.assertIn(NOTE, text)
        self.assertIn('plan only, NOT run', text)
        self.assertIn('-----BEGIN STARTER PROMPT-----', text)
        self.assertIn('-----END STARTER PROMPT-----', text)
        self.assertIn(plan['proposed']['lead'], text)
        self.assertIn('unknowns :', text)
        self.assertNotIn('PASS', text)

    # ------------------------------------------------- interactive (pty)

    def run_pty(self, args, feed, cwd, env=None, timeout=60):
        pid, fd = pty.fork()
        if pid == 0:
            try:
                os.chdir(cwd)
                os.execve(self.engine, ['unio', *args], env or self.env)
            except OSError:
                os._exit(127)
        try:
            time.sleep(0.3)
            for chunk in feed:
                os.write(fd, chunk.encode('utf-8'))
                time.sleep(0.15)
            output = []
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                ready, _, _ = select.select([fd], [], [], 1.0)
                if not ready:
                    try:
                        done, _ = os.waitpid(pid, os.WNOHANG)
                        if done:
                            break
                    except ChildProcessError:
                        break
                    continue
                try:
                    piece = os.read(fd, 65536)
                except OSError:
                    break
                if not piece:
                    break
                output.append(piece.decode('utf-8', 'replace'))
            # A child still waiting for input gets EOF: input() must end
            # the plan honestly instead of hanging forever.
            try:
                os.close(fd)
            except OSError:
                pass
            _, status = os.waitpid(pid, 0)
            return ''.join(output).replace('\r\n', '\n'), status
        finally:
            try:
                os.close(fd)
            except OSError:
                pass

    def test_interactive_four_questions_owner_order(self):
        feed = ['codex claude\n', 'recommend\n', 'build a demo site\n',
                '2\n', 'unknown\n', 'n\n']
        output, status = self.run_pty(['onboard'], feed, self.case)
        self.assertEqual(os.waitstatus_to_exitcode(status), 0, output)
        q1 = output.index('1. Which AI subscriptions or tools will you use?')
        q2 = output.index('2. Which AI should lead?')
        q3 = output.index('3. What do you want to build or improve?')
        q4 = output.index('4. How would you prefer to work?')
        self.assertLess(q1, q2)
        self.assertLess(q2, q3)
        self.assertLess(q3, q4)
        # Descriptions come before the choice prompt.
        fast = output.index('Build quickly — Fast')
        balanced = output.index('Keep a balance — Balanced')
        thorough = output.index('Check thoroughly — Thorough')
        self.assertLess(fast, balanced)
        self.assertLess(balanced, thorough)
        self.assertLess(q4, fast)
        # Conditional shared-subscription follow-up and optional advanced
        # settings were asked only where needed.
        self.assertIn('share one subscription/login', output)
        self.assertIn('Adjust advanced settings now?', output)
        self.assertIn('== unio onboard: read-only plan (not applied) ==', output)
        self.assertIn('lead: codex (recommended)', output)

    def test_interactive_and_answers_use_one_plan_builder(self):
        feed = ['codex claude\n', 'recommend\n', 'build a demo site\n',
                '2\n', 'unknown\n', 'n\n']
        output, status = self.run_pty(['onboard', '--json'], feed, self.case)
        self.assertEqual(os.waitstatus_to_exitcode(status), 0, output)
        start = output.index('{\n')
        interactive = json.loads(output[start:])
        doc = self.basic()  # same answers, noninteractive
        filed = self.plan(doc)
        self.assertEqual(interactive['proposed'], filed['proposed'])
        self.assertEqual(interactive['starter_prompt'], filed['starter_prompt'])
        self.assertEqual(interactive['unknowns'], filed['unknowns'])
        self.assertEqual(interactive['commands'], filed['commands'])

    def test_interactive_worker_only_lead_rejected_then_reasked(self):
        feed = ['codex\n', 'copilot\n', 'codex\n', 'a goal\n', '1\n', 'n\n']
        output, status = self.run_pty(['onboard'], feed, self.case)
        self.assertEqual(os.waitstatus_to_exitcode(status), 0, output)
        self.assertIn('worker-only routes', output)
        self.assertIn('lead: codex (answers)', output)

    def test_interactive_lead_outside_tools_reasked(self):
        # A lead outside the selected tools is refused with the list of
        # valid names and asked again, not turned into an error exit.
        feed = ['codex\n', 'claude\n', 'codex\n', 'a goal\n', '1\n', 'n\n']
        output, status = self.run_pty(['onboard'], feed, self.case)
        self.assertEqual(os.waitstatus_to_exitcode(status), 0, output)
        self.assertIn('lead must be one of the selected tools', output)
        self.assertIn('codex', output)
        self.assertIn('lead: codex (answers)', output)

    def test_interactive_eof_ends_without_plan(self):
        # Ctrl-D on the pseudo-terminal ends input; the planner must
        # report honestly and exit 2 without writing anything.
        output, status = self.run_pty(['onboard'], ['\x04'], self.case,
                                      timeout=15)
        self.assertEqual(os.waitstatus_to_exitcode(status), 2)
        self.assertIn('input ended; no plan was produced', output)

    # --------------------------------------------------- embedding parity

    def test_embedding_parity(self):
        p = subprocess.run(['python3', '-B',
                            str(ROOT / 'tools' / 'embed-onboarding.py'),
                            '--check'], cwd=ROOT, capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        installed = Path(self.install / 'conf' / 'lib' / 'onboarding.py')
        self.assertEqual(installed.read_bytes(),
                         (ROOT / 'tools' / 'onboarding.py').read_bytes())
        engine_text = Path(self.engine).read_text(encoding='utf-8')
        self.assertIn('onboard)', engine_text)
        completion = (self.install / 'completion' / 'unio').read_text(
            encoding='utf-8')
        self.assertIn('onboard', completion)

    # --------------------------------------------------- post-0.5.34 fixes

    def test_v3_contract_exists(self):
        v3 = ROOT / 'docs' / 'development' / 'contracts' / 'QUICK-ONBOARDING-V3.md'
        self.assertTrue(v3.is_file(), v3)
        text = v3.read_text(encoding='utf-8')
        self.assertIn('QUICK-ONBOARDING-V2.md', text)
        self.assertIn('unio account', text)

    def test_fresh_shared_budget_command_order_and_native_apply(self):
        repo = self.case / 'fresh-project' / 'repo'
        repo.mkdir(parents=True)
        self.call(['git', 'init', '-q', '-b', 'dev'], cwd=repo)
        (repo / 'README.md').write_text('hi\n', encoding='utf-8')
        self.call(['git', 'add', 'README.md'], cwd=repo)
        self.call(['git', 'commit', '-qm', 'initial'], cwd=repo)

        doc = self.basic(
            lead='codex',
            shared_groups={'codex': 'shared', 'claude': 'shared'},
            tier='low',
        )
        plan = self.plan(doc, cwd=repo)
        argvs = [c['argv'] for c in plan['commands']]
        self.assertEqual(argvs[0], ['unio', 'init', 'codex', 'claude'])
        acct_indices = [i for i, a in enumerate(argvs) if a[:2] == ['unio', 'account']]
        lead_idx = argvs.index(['unio', 'lead', 'codex'])
        self.assertEqual(len(acct_indices), 2)
        self.assertTrue(all(i < lead_idx for i in acct_indices), argvs)
        self.assertIn('committed git repo clone', ' '.join(plan['notes']))

        # Apply the exact listed argv sequence against the disposable native
        # engine with zero provider calls.
        for argv in argvs:
            self.assertEqual(argv[0], 'unio')
            self.unio(*argv[1:], cwd=repo, code=0)
        policy = json.loads(self.unio('policy', '--json', cwd=repo).stdout)
        self.assertEqual(policy['lead_agent'], 'codex')
        self.assertEqual(policy['accounts'], {'claude': 'shared', 'codex': 'shared'})
        self.assertEqual(policy['mode'], 'medium')
        self.assertEqual(policy['tier'], 'low')

    def test_already_registered_lead_mapping_conflict_preserved(self):
        self.init_project()
        self.unio('lead', 'codex', cwd=self.repo)
        doc = self.basic(
            lead='codex',
            shared_groups={'codex': 'shared', 'claude': 'shared'},
        )
        plan = self.plan(doc, cwd=self.repo)
        argvs = [c['argv'] for c in plan['commands']]
        self.assertNotIn(['unio', 'lead', 'none'], argvs)
        self.assertNotIn(['unio', 'account', 'codex', 'shared'], argvs)
        self.assertIn(['unio', 'account', 'claude', 'shared'], argvs)
        self.assertIsNone(plan['proposed']['budget_groups']['codex'])
        self.assertFalse(plan['proposed']['single_budget'])
        self.assertTrue(any('account mapping conflict for registered lead codex' in u
                            for u in plan['unknowns']))
        self.assertTrue(any('registered lead reservation preserved' in n
                            for n in plan['notes']))
        for argv in argvs:
            self.unio(*argv[1:], cwd=self.repo, code=0)
        policy = json.loads(self.unio('policy', '--json', cwd=self.repo).stdout)
        self.assertEqual(policy['lead_agent'], 'codex')
        self.assertEqual(policy['accounts'], {'claude': 'shared'})

    def test_no_routes_budget_and_sequential_handoff_unknown(self):
        self.write_conf('')
        plan = self.plan({'schema_version': 1, 'goal': 'explore'})
        self.assertIsNone(plan['proposed']['single_budget'])
        self.assertIsNone(plan['proposed']['sequential_handoff'])
        self.assertTrue(any('budget and sequential handoff: Unknown' in u
                            for u in plan['unknowns']))
        self.assertNotIn('Sequential handoff on one shared subscription',
                         plan['starter_prompt'])
        text = self.unio('onboard', '--answers',
                         self.answers({'schema_version': 1, 'goal': 'explore'})).stdout
        self.assertIn('shared single budget: Unknown; sequential handoff: Unknown', text)

    def test_missing_policy_in_existing_project_uses_defaults_not_unreadable(self):
        self.init_project()
        self.assertFalse((self.coord / 'work-policy.json').exists())
        doc = {'schema_version': 1, 'goal': 'start'}
        plan = self.plan(doc, cwd=self.repo)
        self.assertFalse(plan['diagnostic'])
        self.assertFalse(plan['current']['present'])
        self.assertIsNone(plan['current']['error'])
        text = self.unio('onboard', '--answers', self.answers(doc),
                         cwd=self.repo).stdout
        self.assertNotIn('current  : unreadable', text)
        self.assertIn('missing policy uses defaults', text)

    def test_policy_native_read_boundary_parity(self):
        self.init_project()
        policy_path = self.coord / 'work-policy.json'
        malformed_cases = [
            json.dumps({'schema_version': 1, 'mode': 'medium', 'tier': 'low',
                        'accounts': {}}),  # missing lead_agent
            json.dumps({'schema_version': 1, 'mode': 'medium', 'tier': 'low',
                        'lead_agent': None, 'accounts': {}, 'extra': 1}),
            json.dumps({'schema_version': 1, 'mode': 'medium', 'tier': 'low',
                        'lead_agent': None, 'accounts': {},
                        'updated_at': '2026-11-23T10:00:00'}),  # no tz
        ]
        for text in malformed_cases:
            policy_path.write_text(text, encoding='utf-8')
            plan = self.plan({'schema_version': 1, 'goal': 'x'}, cwd=self.repo)
            self.assertTrue(plan['diagnostic'], text)
            self.assertEqual(plan['commands'], [], text)

        # Hardlinked policy file refused
        other = self.case / 'hardlink.json'
        other.write_text(json.dumps({
            'schema_version': 1, 'mode': 'medium', 'tier': 'low',
            'lead_agent': None, 'accounts': {}}), encoding='utf-8')
        policy_path.unlink()
        os.link(other, policy_path)
        plan = self.plan({'schema_version': 1, 'goal': 'x'}, cwd=self.repo)
        self.assertTrue(plan['diagnostic'])
        self.assertEqual(plan['commands'], [])

        # Symlinked policy file refused (including broken symlink)
        policy_path.unlink()
        policy_path.symlink_to(self.case / 'nonexistent.json')
        plan = self.plan({'schema_version': 1, 'goal': 'x'}, cwd=self.repo)
        self.assertTrue(plan['diagnostic'])
        self.assertEqual(plan['commands'], [])


if __name__ == '__main__':
    os.environ.setdefault('PYTHONDONTWRITEBYTECODE', '1')
    unittest.main()
