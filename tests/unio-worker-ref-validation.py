#!/usr/bin/env python3
# Unio — Copyright (C) 2026 damt.xyz and contributors
# SPDX-License-Identifier: Apache-2.0; see LICENSE and NOTICE.
"""
tests/unio-worker-ref-validation.py — Regression suite for worker Git ref
validation before Source, after Source, and at native verify.

All fixtures are disposable and offline; no real provider is contacted.
"""

from pathlib import Path
import json
import os
import shlex
import subprocess
import tempfile


def find_installer():
    root = Path(__file__).resolve().parent.parent
    installer = root / 'unio-install.sh'
    if not installer.is_file():
        raise RuntimeError(f"unio-install.sh not found at {installer}")
    return installer


def get_scratch_base():
    if 'UNIO_TEST_SCRATCH' in os.environ:
        p = Path(os.environ['UNIO_TEST_SCRATCH'])
        if p.is_dir():
            return p
    return None


def write_task(tasks_dir, name, validate_cmd='true'):
    tasks_dir.mkdir(parents=True, exist_ok=True)
    task_file = tasks_dir / (name + '.md')
    task_file.write_text(
        f'# Task {name} — worker: stub\n\n'
        '## Goal\nVerify worker ref validation\n\n'
        '## Context\nOffline regression fixture\n\n'
        '## Allowed scope\n- candidate.txt\n\n'
        '## Constraints\nnone\n\n'
        f'## Validate\n$ {validate_cmd}\n\n'
        '## Done means\ncommitted\n\n'
        '## Report\nSUMMARY\n'
    )
    return task_file


def run_tests():
    installer = find_installer()
    scratch_base = get_scratch_base()

    # ------------------------------------------------------------------
    # 0. Embedded browser parity (bridge/ <-> unio-install.sh heredocs)
    # ------------------------------------------------------------------
    print("[TEST 0] Embedded browser parity (embed-browser --check)...")
    emb = subprocess.run(
        ['python3', '-B', str(installer.parent / 'tools' / 'embed-browser.py'), '--check'],
        cwd=str(installer.parent), capture_output=True, text=True)
    assert emb.returncode == 0, f"embed-browser --check failed:\n{emb.stdout}\n{emb.stderr}"
    print("  PASS")

    with tempfile.TemporaryDirectory(prefix='unio-worker-ref-', dir=scratch_base) as fixture_dir:
        L = Path(fixture_dir)
        bin_dir = L / 'bin'
        conf_dir = L / 'conf'
        comp_dir = L / 'completion'
        home_dir = L / 'home'
        repo_dir = L / 'project' / 'repo'
        bin_dir.mkdir()
        conf_dir.mkdir()
        comp_dir.mkdir()
        home_dir.mkdir()
        repo_dir.mkdir(parents=True)

        env = os.environ.copy()
        env['HOME'] = str(home_dir)
        env['UNIO_BIN_DIR'] = str(bin_dir)
        env['UNIO_CONF_DIR'] = str(conf_dir)
        env['UNIO_COMPLETION_DIR'] = str(comp_dir)
        env['UNIO_CLI_UPDATES_OFFLINE'] = '1'
        env['GIT_CONFIG_GLOBAL'] = '/dev/null'
        env['GIT_CONFIG_NOSYSTEM'] = '1'
        env['GIT_AUTHOR_NAME'] = 'Worker Ref Tester'
        env['GIT_COMMITTER_NAME'] = 'Worker Ref Tester'
        env['GIT_AUTHOR_EMAIL'] = 'tester@example.invalid'
        env['GIT_COMMITTER_EMAIL'] = 'tester@example.invalid'
        env['PATH'] = f"{bin_dir}:{env.get('PATH', '')}"

        inst = subprocess.run(['bash', str(installer)], cwd=L, env=env, capture_output=True, text=True)
        assert inst.returncode == 0, f"installer failed:\n{inst.stderr}\n{inst.stdout}"

        unio_bin = str(bin_dir / 'unio')
        codegraph = bin_dir / 'codegraph'
        codegraph.write_text('#!/bin/sh\nexit 0\n')
        codegraph.chmod(0o755)

        def git(cwd, *args):
            p = subprocess.run(['git', '-C', str(cwd), *args], env=env, capture_output=True, text=True)
            assert p.returncode == 0, f"git {' '.join(args)} failed:\n{p.stderr}\n{p.stdout}"
            return p.stdout.strip()

        def unio(cwd, *args, extra_env=None):
            e = env.copy()
            if extra_env:
                e.update(extra_env)
            return subprocess.run([unio_bin, *args], cwd=str(cwd), env=e, capture_output=True, encoding='utf-8', errors='replace')

        git(repo_dir, 'init', '-b', 'main')
        (repo_dir / 'README.md').write_text('seed\n')
        git(repo_dir, 'add', 'README.md')
        git(repo_dir, 'commit', '-m', 'init')

        # Fake provider script that records calls and runs a configurable action script
        calls_file = L / 'provider_calls'
        calls_file.write_text('0\n')
        action_script = L / 'provider_action.sh'
        action_script.write_text('#!/usr/bin/env bash\nexit 0\n')
        action_script.chmod(0o755)
        stub_script = L / 'provider_stub.sh'
        stub_script.write_text(
            '#!/usr/bin/env bash\n'
            'set -e\n'
            f'c=$(cat "{calls_file}")\n'
            f'echo $((c+1)) > "{calls_file}"\n'
            f'exec bash "{action_script}"\n'
        )
        stub_script.chmod(0o755)
        (conf_dir / 'agents.conf').write_text(f'stub=bash {shlex.quote(str(stub_script))}\n')

        def get_calls():
            return int(calls_file.read_text().strip())

        init_res = unio(repo_dir, 'init', 'stub')
        assert init_res.returncode == 0, f"unio init failed:\n{init_res.stderr}\n{init_res.stdout}"

        root = repo_dir.parent
        wt = root / 'wt' / 'stub'
        tasks_dir = root / 'coord' / 'tasks'
        reports_dir = root / 'coord' / 'reports'
        results_dir = root / 'coord' / 'results' / 'stub'
        ledger_file = reports_dir / 'ledger.jsonl'
        slots_dir = root / 'coord' / '.locks' / 'work-policy-slots'

        def slots_idle():
            if not slots_dir.exists():
                return True
            for p in slots_dir.rglob('*'):
                if p.is_file() and p.name.endswith('.json'):
                    return False
            return True

        def ledger_events(task):
            if not ledger_file.is_file():
                return []
            out = []
            for ln in ledger_file.read_text().splitlines():
                if ln.strip():
                    d = json.loads(ln)
                    if d.get('task') == task:
                        out.append(d)
            return out

        # ------------------------------------------------------------------
        # 1. Pre-Source wrong branch refusal
        # ------------------------------------------------------------------
        print("[TEST 1] Pre-Source wrong branch refusal...")
        write_task(tasks_dir, 'T-PRE-WRONG')
        git(wt, 'checkout', '-b', 'unexpected-ref')
        calls_before = get_calls()
        res = unio(root, 'run', 'stub', 'T-PRE-WRONG')
        assert res.returncode != 0, "wrong branch should refuse"
        assert "expected 'agent/stub'" in res.stderr, f"missing expected branch msg:\n{res.stderr}"
        assert get_calls() == calls_before, "provider must not be called on wrong branch"
        assert 'phase=worker-ref' in (reports_dir / 'T-PRE-WRONG.md').read_text()
        assert 'phase=worker-ref' in (reports_dir / 'T-PRE-WRONG.log').read_text()
        assert not (results_dir / 'T-PRE-WRONG.json').exists()
        assert not ledger_events('T-PRE-WRONG')
        assert slots_idle()
        assert git(wt, 'symbolic-ref', '--short', 'HEAD') == 'unexpected-ref', "ref must not be mutated"
        git(wt, 'checkout', 'agent/stub')
        print("  PASS")

        # ------------------------------------------------------------------
        # 2. Pre-Source detached HEAD refusal
        # ------------------------------------------------------------------
        print("[TEST 2] Pre-Source detached HEAD refusal...")
        write_task(tasks_dir, 'T-PRE-DETACHED')
        git(wt, 'checkout', '--detach')
        calls_before = get_calls()
        res = unio(root, 'run', 'stub', 'T-PRE-DETACHED')
        assert res.returncode != 0, "detached HEAD should refuse"
        assert "detached HEAD" in res.stderr, f"missing detached HEAD msg:\n{res.stderr}"
        assert get_calls() == calls_before, "provider must not be called on detached HEAD"
        assert 'phase=worker-ref' in (reports_dir / 'T-PRE-DETACHED.md').read_text()
        assert not (results_dir / 'T-PRE-DETACHED.json').exists()
        assert not ledger_events('T-PRE-DETACHED')
        assert slots_idle()
        git(wt, 'checkout', 'agent/stub')
        print("  PASS")

        # ------------------------------------------------------------------
        # 3. Pre-Source unreadable ref refusal
        # ------------------------------------------------------------------
        print("[TEST 3] Pre-Source unreadable ref refusal...")
        write_task(tasks_dir, 'T-PRE-UNREADABLE')
        wt_gitdir = Path(git(wt, 'rev-parse', '--path-format=absolute', '--git-dir'))
        head_file = wt_gitdir / 'HEAD'
        orig_head = head_file.read_bytes()
        head_file.write_bytes(b'0000000000000000000000000000000000000000\n')
        try:
            calls_before = get_calls()
            res = unio(root, 'run', 'stub', 'T-PRE-UNREADABLE')
            assert res.returncode != 0, "unreadable ref should refuse"
            assert "unreadable" in res.stderr, f"missing unreadable msg:\n{res.stderr}"
            assert get_calls() == calls_before, "provider must not be called on unreadable ref"
            assert 'phase=worker-ref' in (reports_dir / 'T-PRE-UNREADABLE.md').read_text()
            assert not (results_dir / 'T-PRE-UNREADABLE.json').exists()
            assert slots_idle()
        finally:
            head_file.write_bytes(orig_head)
        print("  PASS")

        # ------------------------------------------------------------------
        # 4. Post-Source wrong branch with actual exit preservation (exit=7 and exit=0)
        # ------------------------------------------------------------------
        print("[TEST 4] Post-Source wrong branch with actual exit preservation...")
        base_sha = git(wt, 'rev-parse', 'HEAD')
        for code, task_name in ((7, 'T-POST-EXIT7'), (0, 'T-POST-EXIT0')):
            git(wt, 'checkout', 'agent/stub')
            git(wt, 'reset', '--hard', base_sha)
            write_task(tasks_dir, task_name)
            branch_name = f'wrong-{task_name.lower()}'
            action_script.write_text(
                '#!/usr/bin/env bash\n'
                f'git checkout -b {branch_name}\n'
                'echo "work" > candidate.txt\n'
                'git add candidate.txt\n'
                'git commit -qm "wrong branch commit"\n'
                f'exit {code}\n'
            )
            calls_before = get_calls()
            res = unio(root, 'run', 'stub', task_name, extra_env={'UNIO_AUTO_VERIFY': '1'})
            assert get_calls() == calls_before + 1, f"provider not called: rc={res.returncode}\nstderr:\n{res.stderr}\nstdout:\n{res.stdout}"
            expected_rc = code if code != 0 else 2
            assert res.returncode == expected_rc, f"expected rc={expected_rc}, got {res.returncode}\n{res.stderr}\n{res.stdout}"
            assert f'original_exit={code}' in res.stderr, f"missing original_exit={code} in stderr:\n{res.stderr}"
            assert f'observed={branch_name}' in res.stderr, f"missing observed={branch_name} in stderr:\n{res.stderr}"

            result_doc = json.loads((results_dir / f'{task_name}.json').read_text())
            assert result_doc['process']['exit_code'] == code
            assert result_doc['process']['state'] == ('failed' if code else 'succeeded')
            assert result_doc['process']['post_run_snapshot'] == 'failed'
            assert result_doc['stale'] is True
            assert result_doc['ready_for_human_review'] is False

            events = [e for e in ledger_events(task_name) if e['event'] == 'run']
            assert len(events) == 1
            assert events[0]['exit'] == code
            assert events[0]['worker_ref_failed'] == 1
            assert events[0]['worker_ref_status'] == 'wrong_branch'
            assert events[0]['worker_ref_observed'] == branch_name

            # Saved changes must remain intact on the branch where they were made
            assert git(wt, 'symbolic-ref', '--short', 'HEAD') == branch_name
            assert (wt / 'candidate.txt').is_file()

            # Explicit unio verify must also FAIL (never PASS!)
            ver = unio(root, 'verify', 'stub', task_name)
            assert ver.returncode == 1, f"verify on wrong branch must fail, got {ver.returncode}\n{ver.stdout}"
            assert 'verdict  : FAIL' in ver.stdout
            assert 'worker_ref_mismatch' in ver.stdout
            result_after_ver = json.loads((results_dir / f'{task_name}.json').read_text())
            assert result_after_ver['validation']['state'] == 'failed'
            assert 'worker_ref_mismatch' in result_after_ver['validation']['reasons']
        print("  PASS")

        # ------------------------------------------------------------------
        # 5. Detached HEAD at native verify
        # ------------------------------------------------------------------
        print("[TEST 5] Detached HEAD at native verify...")
        git(wt, 'checkout', 'agent/stub')
        git(wt, 'reset', '--hard', base_sha)
        write_task(tasks_dir, 'T-VER-DETACHED')
        git(wt, 'checkout', '--detach')
        (wt / 'candidate.txt').write_text('detached work\n')
        git(wt, 'add', 'candidate.txt')
        git(wt, 'commit', '--no-verify', '-qm', 'detached commit')
        ver = unio(root, 'verify', 'stub', 'T-VER-DETACHED')
        assert ver.returncode == 1, f"verify on detached HEAD must fail, got {ver.returncode}\n{ver.stdout}"
        assert 'verdict  : FAIL' in ver.stdout
        assert 'worker_ref_mismatch' in ver.stdout
        assert 'detached' in ver.stdout
        print("  PASS")

        # ------------------------------------------------------------------
        # 6. Branch changes during validation
        # ------------------------------------------------------------------
        print("[TEST 6] Branch changes during validation...")
        git(wt, 'checkout', 'agent/stub')
        git(wt, 'reset', '--hard', base_sha)
        (wt / 'candidate.txt').write_text('good work\n')
        git(wt, 'add', 'candidate.txt')
        git(wt, 'commit', '-qm', 'in-scope commit on agent/stub')
        write_task(tasks_dir, 'T-VER-SWITCH', validate_cmd='git checkout -b switched-during-validate')
        ver = unio(root, 'verify', 'stub', 'T-VER-SWITCH')
        assert ver.returncode == 1, f"verify with branch change during validation must fail, got {ver.returncode}\n{ver.stdout}"
        assert 'verdict  : FAIL' in ver.stdout
        assert 'worker_ref_changed_during_validation' in ver.stdout
        res_doc = json.loads((results_dir / 'T-VER-SWITCH.json').read_text())
        assert res_doc['validation']['state'] == 'failed'
        assert 'worker_ref_changed_during_validation' in res_doc['validation']['reasons']
        print("  PASS")

        # ------------------------------------------------------------------
        # 7. Correct workflow control + manual verification
        # ------------------------------------------------------------------
        print("[TEST 7] Correct workflow control and manual verify...")
        git(wt, 'checkout', 'agent/stub')
        git(wt, 'reset', '--hard', base_sha)
        write_task(tasks_dir, 'T-CTRL')
        action_script.write_text(
            '#!/usr/bin/env bash\n'
            'echo "good work" > candidate.txt\n'
            'git add candidate.txt\n'
            'git commit -qm "valid commit on agent/stub"\n'
            'exit 0\n'
        )
        res = unio(root, 'run', 'stub', 'T-CTRL', extra_env={'UNIO_AUTO_VERIFY': '1'})
        assert res.returncode == 0, f"correct workflow failed:\n{res.stderr}\n{res.stdout}"
        assert 'ref      : OK (agent/stub)' in res.stdout
        assert 'verdict  : PASS' in res.stdout
        ctrl_doc = json.loads((results_dir / 'T-CTRL.json').read_text())
        assert ctrl_doc['process']['state'] == 'succeeded'
        assert ctrl_doc['validation']['state'] == 'passed'
        assert ctrl_doc['stale'] is False

        # Manual verify without prior run
        write_task(tasks_dir, 'T-MANUAL')
        man = unio(root, 'verify', 'stub', 'T-MANUAL')
        assert man.returncode == 0, f"manual verify failed:\n{man.stderr}\n{man.stdout}"
        assert 'verdict  : PASS' in man.stdout
        print("  PASS")

        # ------------------------------------------------------------------
        # 8. Valid Git ref names with quotes/non-ASCII: ledger rows must stay
        #    decodable JSON while preserving exact fields and the real exit
        # ------------------------------------------------------------------
        print("[TEST 8] Quoted/non-ASCII ref names: JSON-encoded ledger rows...")
        git(wt, 'checkout', 'agent/stub')
        git(wt, 'reset', '--hard', base_sha)
        write_task(tasks_dir, 'T-QUOTED-REF')
        quoted_branch = 'wrong-"q"-名前'
        action_script.write_text(
            '#!/usr/bin/env bash\n'
            'git checkout -b ' + shlex.quote(quoted_branch) + '\n'
            'echo "work" > candidate.txt\n'
            'git add candidate.txt\n'
            'git commit -qm "quoted branch commit"\n'
            'exit 5\n'
        )
        calls_before = get_calls()
        res = unio(root, 'run', 'stub', 'T-QUOTED-REF', extra_env={'UNIO_AUTO_VERIFY': '1'})
        assert get_calls() == calls_before + 1, f"provider not called: rc={res.returncode}\nstderr:\n{res.stderr}\nstdout:\n{res.stdout}"
        assert res.returncode == 5, f"real exit 5 must be preserved, got {res.returncode}\n{res.stderr}"
        assert 'original_exit=5' in res.stderr
        assert f'observed={quoted_branch}' in res.stderr

        # Every ledger line must decode; the run row keeps the exact ref name.
        for ln in ledger_file.read_text().splitlines():
            if ln.strip():
                json.loads(ln)
        events = [e for e in ledger_events('T-QUOTED-REF') if e['event'] == 'run']
        assert len(events) == 1
        assert events[0]['exit'] == 5
        assert events[0]['worker_ref_failed'] == 1
        assert events[0]['worker_ref_status'] == 'wrong_branch'
        assert events[0]['worker_ref_observed'] == quoted_branch

        # Controller verifies the wrong quoted ref: verify row stays decodable.
        ver = unio(root, 'verify', 'stub', 'T-QUOTED-REF')
        assert ver.returncode == 1, f"verify on wrong quoted ref must fail, got {ver.returncode}\n{ver.stdout}"
        assert 'verdict  : FAIL' in ver.stdout
        assert 'worker_ref_mismatch' in ver.stdout
        for ln in ledger_file.read_text().splitlines():
            if ln.strip():
                json.loads(ln)
        ver_events = [e for e in ledger_events('T-QUOTED-REF') if e['event'] == 'verify']
        assert len(ver_events) == 1
        assert ver_events[0]['ref_status'] == 'wrong_branch'
        assert ver_events[0]['ref_observed'] == quoted_branch
        assert ver_events[0]['verdict'] == 'FAIL'
        print("  PASS")

        # ------------------------------------------------------------------
        # 9. Expected symbolic but unborn HEAD (no commit on agent/<worker>)
        # ------------------------------------------------------------------
        print("[TEST 9] Unborn expected branch refusal...")
        git(wt, 'checkout', 'agent/stub')
        git(wt, 'reset', '--hard', base_sha)
        write_task(tasks_dir, 'T-UNBORN')
        git(wt, 'checkout', '--detach')
        git(wt, 'branch', '-D', 'agent/stub')
        git(wt, 'symbolic-ref', 'HEAD', 'refs/heads/agent/stub')
        calls_before = get_calls()
        res = unio(root, 'run', 'stub', 'T-UNBORN')
        assert res.returncode != 0, "unborn HEAD should refuse"
        assert 'unborn' in res.stderr, f"missing unborn msg:\n{res.stderr}"
        unborn_report = (reports_dir / 'T-UNBORN.md').read_text()
        assert 'status=unborn' in unborn_report, f"missing unborn status in report:\n{unborn_report}"
        assert get_calls() == calls_before, "provider must not be called on unborn HEAD"
        assert 'phase=worker-ref' in (reports_dir / 'T-UNBORN.md').read_text()
        assert not (results_dir / 'T-UNBORN.json').exists()
        assert not ledger_events('T-UNBORN')
        assert slots_idle()
        assert git(wt, 'symbolic-ref', '--short', 'HEAD') == 'agent/stub', "ref must not be mutated"
        # restore a born agent/stub for any later use
        git(wt, 'update-ref', 'refs/heads/agent/stub', base_sha)
        git(wt, 'reset', '--hard', base_sha)
        print("  PASS")

        # ------------------------------------------------------------------
        # 10. Non-UTF-8 raw byte in Git ref name: ledger stays valid UTF-8/ASCII
        #     JSON in both run and verify while preserving Source exit
        # ------------------------------------------------------------------
        print("[TEST 10] Non-UTF-8 raw byte in Git ref name: valid JSON ledger rows...")
        git(wt, 'checkout', 'agent/stub')
        git(wt, 'reset', '--hard', base_sha)
        # Probe whether the backing filesystem accepts a raw non-UTF-8 ref byte
        probe_branch = b'probe-\xff-byte'
        probe_res = subprocess.run(
            ['git', '-C', str(wt), 'update-ref', b'refs/heads/' + probe_branch, base_sha.encode('ascii')],
            env=env, capture_output=True)
        if probe_res.returncode != 0:
            print("  SKIP (filesystem rejected non-UTF-8 ref byte)")
        else:
            subprocess.run(
                ['git', '-C', str(wt), 'update-ref', '-d', b'refs/heads/' + probe_branch],
                env=env, capture_output=True)
            write_task(tasks_dir, 'T-RAW-BYTE-REF')
            raw_branch = b'wrong-\xff-byte'
            action_script.write_bytes(
                b'#!/usr/bin/env bash\n'
                b"git checkout -b $'wrong-\\xff-byte'\n"
                b'echo "work" > candidate.txt\n'
                b'git add candidate.txt\n'
                b'git commit -qm "raw byte branch commit"\n'
                b'exit 6\n'
            )
            calls_before = get_calls()
            res = unio(root, 'run', 'stub', 'T-RAW-BYTE-REF', extra_env={'UNIO_AUTO_VERIFY': '1'})
            assert get_calls() == calls_before + 1, f"provider not called: rc={res.returncode}\nstderr:\n{res.stderr}\nstdout:\n{res.stdout}"
            assert res.returncode == 6, f"real exit 6 must be preserved, got {res.returncode}\n{res.stderr}"
            assert 'original_exit=6' in res.stderr

            # Ledger must decode strictly as UTF-8 and every line must be valid JSON.
            ledger_text = ledger_file.read_bytes().decode('utf-8')
            for ln in ledger_text.splitlines():
                if ln.strip():
                    json.loads(ln)
            events = [e for e in ledger_events('T-RAW-BYTE-REF') if e['event'] == 'run']
            assert len(events) == 1
            assert events[0]['exit'] == 6
            assert events[0]['worker_ref_failed'] == 1
            assert events[0]['worker_ref_status'] == 'wrong_branch'
            assert events[0]['worker_ref_observed'] == 'wrong-\ufffd-byte'

            # Controller verifies the wrong raw-byte ref: verify row stays valid UTF-8 JSON.
            ver = unio(root, 'verify', 'stub', 'T-RAW-BYTE-REF')
            assert ver.returncode == 1, f"verify on wrong raw-byte ref must fail, got {ver.returncode}\n{ver.stdout}"
            assert 'verdict  : FAIL' in ver.stdout
            assert 'worker_ref_mismatch' in ver.stdout
            ledger_text = ledger_file.read_bytes().decode('utf-8')
            for ln in ledger_text.splitlines():
                if ln.strip():
                    json.loads(ln)
            ver_events = [e for e in ledger_events('T-RAW-BYTE-REF') if e['event'] == 'verify']
            assert len(ver_events) == 1
            assert ver_events[0]['ref_status'] == 'wrong_branch'
            assert ver_events[0]['ref_observed'] == 'wrong-\ufffd-byte'
            assert ver_events[0]['verdict'] == 'FAIL'
            assert raw_branch != b''
            print("  PASS")

    print("\nAll worker-ref validation tests passed successfully.")


if __name__ == '__main__':
    run_tests()
