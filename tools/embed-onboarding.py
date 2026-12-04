#!/usr/bin/env python3
# Unio — Copyright (C) 2026 damt.xyz and contributors
# SPDX-License-Identifier: Apache-2.0; see LICENSE and NOTICE.
"""Keep the standalone installer's onboarding helper byte-identical.

Embeds tools/onboarding.py into unio-install.sh as an EMBEDDED ONBOARDING
block (unsafe-path safety plus the installed $CONF_DIR/lib/onboarding.py
helper) and keeps the `unio onboard` CLI dispatch arm, the cmd_help entry
and the bash-completion registration in sync.

Run without arguments to refresh; --check verifies byte identity.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
installer = ROOT / 'unio-install.sh'
helper = ROOT / 'tools' / 'onboarding.py'
source = helper.read_text()

BEGIN = '# BEGIN EMBEDDED ONBOARDING\n'
END = '# END EMBEDDED ONBOARDING\n'
DELIMITER = 'UNIO_ONBOARDING_PY'


def embedded_block():
    if not source.endswith('\n') or '\r' in source or DELIMITER in source:
        raise SystemExit('onboarding helper must be UTF-8 LF text with a '
                         'final newline')
    block = BEGIN + '# Check every generated destination before replacing any onboarding file.\n'
    block += '''for onboarding_dir in "$CONF_DIR/lib"; do
  if [ -L "$onboarding_dir" ] || { [ -e "$onboarding_dir" ] && [ ! -d "$onboarding_dir" ]; }; then
    echo "unio: refusing unsafe onboarding directory: $onboarding_dir" >&2
    exit 1
  fi
done
for onboarding_file in "$CONF_DIR/lib/onboarding.py"; do
  if [ -L "$onboarding_file" ] || { [ -e "$onboarding_file" ] && { [ ! -f "$onboarding_file" ] || [ "$(stat -c '%h' -- "$onboarding_file")" != 1 ]; }; }; then
    echo "unio: refusing unsafe onboarding file: $onboarding_file" >&2
    exit 1
  fi
done
mkdir -p "$CONF_DIR/lib"
'''
    block += 'cat > "$CONF_DIR/lib/onboarding.py" <<\'' + DELIMITER + "'\n"
    block += source + DELIMITER + '\n'
    return block + END


DISPATCH = '''  onboard)
    shift
    command -v python3 >/dev/null || die "onboard requires Python 3"
    [ -f "$CONF_DIR/lib/onboarding.py" ] || die "onboarding helper missing; reinstall the same complete release"
    export UNIO_CONF_DIR="$CONF_DIR"
    exec python3 -I -S -B "$CONF_DIR/lib/onboarding.py" "$@";;
'''
DISPATCH_ANCHOR = '  policy)   shift; cmd_policy "$@";;\n'

HELP = '''  unio onboard [--answers FILE] [--json]
                                     read-only quick-onboarding plan: four
                                     basic questions in owner order (tools,
                                     lead, goal, preferred pace), then a
                                     current-versus-proposed workflow,
                                     exact native commands and a copyable
                                     starter prompt. Plan only: nothing is
                                     applied, written or launched; no
                                     agent/model/auth/quota probes; works
                                     outside projects; noninteractive use
                                     needs --answers FILE (docs/QUICK-ONBOARDING.md)
'''
HELP_ANCHOR = ('  unio policy [--json]          current mode/tier/lead/'
               'accounts, per-group\n')

COMPLETION_CMDS_OLD = 'status mode tier lead account policy agents'
COMPLETION_CMDS_NEW = 'status mode tier lead account onboard policy agents'
COMPLETION_ARM = ('    onboard) COMPREPLY=( $(compgen -W '
                  '"--answers --json --help" -- "$cur") );;\n')
COMPLETION_ANCHOR = ('    policy) COMPREPLY=( $(compgen -W "--json" '
                     '-- "$cur") );;\n')


def main():
    old = installer.read_text()
    updated = old
    block = embedded_block()

    if BEGIN in updated:
        left, rest = updated.split(BEGIN, 1)
        _, right = rest.split(END, 1)
        updated = left + block + right
    else:
        marker = '# END EMBEDDED ROLE CARDS\n'
        assert marker in updated, 'role cards marker missing'
        updated = updated.replace(marker, marker + block, 1)

    if DISPATCH not in updated:
        assert updated.count(DISPATCH_ANCHOR) == 1, 'policy dispatch anchor missing'
        updated = updated.replace(DISPATCH_ANCHOR,
                                  DISPATCH + DISPATCH_ANCHOR, 1)

    if HELP not in updated:
        assert updated.count(HELP_ANCHOR) == 1, 'help anchor missing'
        updated = updated.replace(HELP_ANCHOR, HELP + HELP_ANCHOR, 1)

    if COMPLETION_CMDS_NEW not in updated:
        assert updated.count(COMPLETION_CMDS_OLD) == 1, 'completion cmds missing'
        updated = updated.replace(COMPLETION_CMDS_OLD, COMPLETION_CMDS_NEW, 1)
    if COMPLETION_ARM not in updated:
        assert updated.count(COMPLETION_ANCHOR) == 1, 'completion anchor missing'
        updated = updated.replace(COMPLETION_ANCHOR,
                                  COMPLETION_ARM + COMPLETION_ANCHOR, 1)

    if sys.argv[1:] == ['--check']:
        if old != updated:
            raise SystemExit('embedded onboarding differs; run '
                             'python3 -B tools/embed-onboarding.py')
        print('embedded onboarding: helper, dispatch, help and completion '
              'byte-identical')
    elif not sys.argv[1:]:
        installer.write_text(updated)
    else:
        raise SystemExit('usage: embed-onboarding.py [--check]')


if __name__ == '__main__':
    main()
