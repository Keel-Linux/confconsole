# Test coverage baseline

Measured on 2026-09-26 against master 0f37b48, following the project
decisions 0003 (90 percent floor per repository, 95 percent for every file
our changes touch), 0004 (shell: bats plus kcov) and 0006 (the gate runs in
GitHub Actions and is a required status on the default branch).

The fork's master was fast-forwarded to upstream master the same day: its
previous tip a2d9f70 (2025-10-02) was 50 commits behind and lacked the
IPv6-aware rewrite of `ifutil.py` (upstream pull request #109), which is
the file the static IPv6 work starts from.

## Branch feat/installer-overlay-questions: 100 percent kept (2026-12-16)

`keelmode.py` and `keelfirstboot.py` stay at 100 percent of lines and
branches. New tests: the offered overlays asked in chain order and not
in the cloud modes, the answers with nobody to ask, a declared mode
completed with and without a terminal (`TestADeclaredMode`), and the
context keelfirstboot hands to the unattended step (handbook decision
0106). The shell gate is unchanged.

## Branch feat/administrator-access: 100 percent kept (2026-11-25)

Two new modules join the measured set, both at 100 percent of lines and
branches: `accesscli.py` (what keel access prints, read, and the text of
each screen) and `accessscreen.py` (the dialog flow of Admin access,
decision 0098). `tests/test_access_screen.py` tests both with keel and
the terminal replaced; the new entry
`plugins.d/Instance/Admin_access.py` is in the menu tests. The package
lists of both workflows name the two modules. The shell gate is
unchanged.

## Branch fix/acme-webroot-nginx: shell 100 percent (2026-11-25)

Three files under `share/letsencrypt/` join the shell gate, each at 100
percent of lines: `challenge.sh` (new: who answers the http-01 challenge,
the init fence, the reload of nginx; 18 of 18), the http-01 hook (35 of
35) and the renewal cron job (23 of 23). `tests/test-letsencrypt.bats`
(23 tests) runs them with systemctl, nginx, add-water-client and the
wrapper replaced. `plugins.d/Lets_Encrypt/dehydrated-wrapper` is not
measured: it needs root and writes to `/etc`. Shell total 100 (96 of 96
lines). The Python gate is unchanged.

## Branch feat/decision-0076-first-boot-screens: 100 percent kept (2026-11-05)

Two new modules join the measured set, both at 100 percent of lines and
branches: `keelmode.py` (the Installation mode step, 40 tests in
`tests/test_keelmode.py`) and `meshscreen.py` (Invite a node, Join a
mesh, the waits, the pair, the VIP and the status screen, 89 tests in
`tests/test_meshscreen.py`). The package lists of both workflows name
them. `keelfirstboot.py` lost the typed overlay and database steps of
decision 0013 and their tests; `tests/test_first_boot.py` now tests the
mode, role and cloud steps and the deferral to keel-init. The
plugin-driven tests of the old Cloud Primary and Replica screens are
gone; their rollback cases call `dbscreen.apply_mode` directly. 1077
passed, 7 skipped, total 100. Shell unchanged (20 of 20 lines).

## Branch fix/first-login-keel-init: shell 100 percent (2026-11-05)

The first shell file under test. `share/autostart/confconsole-auto` opens
confconsole only in an interactive shell on a terminal, and keeps
"autostart once" while the profile fence is armed or `keel-init --status`
exits 75. `tests/test-autostart.bats` (13 tests) sources it from an
interactive bash on a pty, with confconsole, sudo, whoami and keel-init
replaced. `tests/coverage.sh` runs bats under kcov over `share/`: 20 of
20 lines, 100 percent. The new CI job "tests / shell" gates it at 100.
The Python gate is unchanged: 960 passed, 7 skipped, total 100.

## Branch feat/lets-encrypt-from-the-spec: 100 percent kept (2026-10-02)

The Let's Encrypt screen reads and writes the instance description.
`keelcli.py` gains `acme_domains`, `bare_domains`, `recordable_domains`,
`with_acme` and `save_acme` (414 statements, 84 branches, 100 percent) and
stays in the measured set. `tests/test_lets_encrypt.py` (35 tests) loads
`plugins.d/Lets_Encrypt/get_certificate.py` the way confconsole does, with
the fake console, requests, dehydrated-wrapper and keel replaced: the
domains a description offers, the writer accepting and refusing (keel
refusing, keel absent, a file that cannot be staged or replaced), the
prefill (declared domains, the fqdn, more than five, the file and its
alias, a fresh machine, a description that does not read), the screen
recording an issued certificate and writing nothing on a failed request, a
refusal shown with keel's words, a wildcard left out of the description
and said so (alone, recording nothing), a cancelled form, and the form
text held to an 80x24 console with the five boxes under it. 864 passed, 7
skipped,
total 100. Measured on its own (`--source=plugins.d/Lets_Encrypt`), the
screen is at 61 percent: every line this branch adds runs, what is left
is the DNS-01 flow and the alias handling the tests do not reach, so the
file does not join the gate yet.

## Baseline: 0 percent measured

There is no `tests/` directory, no pytest or unittest suite and no
coverage configuration. `.travis.yml` only built the Debian package on a
service that no longer exists. Nothing is measured, so the baseline is 0
percent, not an estimate.

Line counts are lines neither blank nor comment; `debian/` is packaging and
is excluded. Inventory command:

    git ls-files | grep -v '^debian/' | while read f; do
      h=$(head -1 "$f"); k=""
      case "$f" in *.py) k=py;; *.sh) k=sh;;
        *) case "$h" in *python*) k=py;; *bash*|*/bin/sh*) k=sh;; esac;; esac
      [ -n "$k" ] && echo "$k $(grep -cvE '^\s*(#|$)' "$f") $f"
    done

| Group | Files | Lines | Measured |
|-------|-------|-------|----------|
| confconsole.py (dialog driver, menus, usage screen) | 1 | 811 | 0 percent, no test |
| ifutil.py (`/etc/network/interfaces` parsing and rendering, ifup/ifdown wrappers) | 1 | 663 | 0 percent, no test |
| plugin.py, conf.py, ipaddr.py | 3 | 368 | 0 percent, no test |
| plugins.d Python (get_certificate 386, dns_01 172, mail_relay 142, hostname 115, Secupdates_adv_conf 99, add-water-srv 75, apt 65, cert_auto_renew 49, keyboard 46, Confconsole_auto_start 46, example 28, add-water-client 26, locales 26, tzdata 14, Security_Update 7) | 15 | 1296 | 0 percent, no test |
| Shell (dehydrated-wrapper 268, turnkey-lexicon 77, hook-dns-01 72, mail_relay.sh 63, hook-http-01 48, dehydrated-confconsole.cron 27, confconsole-auto 20) | 7 | 575 | 0 percent, no test |

Total: 20 Python files (3138 lines) and 7 shell files (575 lines), 0
percent measured. `dialog.pyi` is a type stub, `docs/`, `conf/`, `share/`
data files and `release_notes/` are not code.

## How it is measured

Python, from the repository root (`netinfo` comes from the Debian package
`turnkey-netinfo`, which is not on PyPI; `tests/conftest.py` registers a
stub module with the same two names when the real one is not importable,
so the parsers can be tested on any host):

    PYTHONPATH=. python3 -m coverage run --branch --source=ifutil -m pytest -q tests
    python3 -m coverage report --show-missing

`--source` names the modules that have tests; a module is appended as its
tests land, so the reported number is the number of the files the tests
actually exercise (same semantics as the shell gate, which only reports
files the tests execute). The caller `.github/workflows/tests.yml` passes
the same list as `package:` to the reusable `test-python.yml` and the
threshold as `threshold:`; the threshold is only ever raised. Shell, per
decision 0004: bats files under `tests/`, external commands (`dehydrated`,
`systemctl`, `curl`, `netstat`, `ip`, `ifup`) replaced by stubs first in
PATH, kcov for the line count, `tests/coverage.sh` failing below
`COVERAGE_THRESHOLD`.

The baseline pull request (#1) created the check with the `test-shell.yml`
bootstrap placeholder at threshold 0, because `test-python.yml` cannot run
without a test file (pytest exits 5 when it collects nothing); pull
request #2 switched the caller to `test-python.yml` with the number below.

## Measured on 2026-09-26 with the first tests

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| ifutil.py | 103 (tests/test_ifutil_parse.py, test_ifutil_interfaces.py, test_ifutil_system.py) | 438 | 196 | 99.21 percent; 3 statements missed (lines 216 to 218, the inner function `format_value` of `_merge_iface_options`, which nothing calls); 0 partial branches |

Threshold in the caller: 99. Every other file: 0 percent, no test.

Two observations recorded while writing the tests, both left as they are
because these tests change no behaviour: `_merge_iface_options` keeps an
existing `hostname` line after the new one when both are given (the key
is popped from the new options before the override check), and
`format_value` is dead code. Both belong to the static IPv6 pull request
(plan 04, section 3.2), which touches that function.

## Measured on 2026-09-26 with the static IPv6 change

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| ifutil.py | 152 in the three files above plus tests/test_ifutil_static6.py, and 3 in tests/test_confconsole_ifconf6.py (`get_ip6conf`) | 551 | 230 | 100 percent, 0 missed, 0 partial |
| confconsole.py | 20 in tests/test_confconsole_ifconf6.py: `format_fields`, `_ifconf_staticipv6`, `_get_netmenu`, `_get_ifconfmenu`, `_get_ifconftext` | 811 before the change | | not measured, see below |

Total 175 tests. Threshold in the caller: 100, the measured number for the
measured package (`ifutil`). The two observations above are resolved:
`_merge_iface_options` writes a single hostname line and `format_value`
is gone.

confconsole.py is exercised without launching a dialog: `tests/conftest.py`
registers stubs for the `dialog` and `systemd.journal` modules when they
are not importable, `TurnkeyConsole` is created without `__init__`, its
`console` is replaced by a scripted fake and the `ifutil` calls are
recorded. The file is not added to `package:` because the gate measures
the package as a whole and the rest of confconsole.py (usage screen,
installer, plugin dispatch, the IPv4 form) has no tests yet; adding it
would report about 15 percent and the threshold could not be honoured.
It joins the measured set when plan item 5 below is executed; until then
the new dialog code is tested but its number is not part of the gate.

## Measured on 2026-09-26 with the IPv6-first usage screen

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| ifutil.py | 155 as above (unchanged file) | 551 | 230 | 100 percent, 0 missed, 0 partial |
| confconsole.py | 57 in tests/test_confconsole_ifconf6.py and tests/test_confconsole_usage.py: `format_fields`, `render_usage_line`, `render_usage`, `ipv6_lines`, `describe_interface`, `_ifconf_staticipv6`, `_get_netmenu`, `_get_ifconfmenu`, `_get_ifconftext`, `usage` | 646 | 236 | 38 percent measured locally with `--source=ifutil,confconsole`; the touched and new functions have 0 missed lines and 0 partial branches; the 4 partial branches left are in `_get_ifconftext` (untouched) |

Total 212 tests. Threshold in the caller: 100, unchanged, for the measured
package (`ifutil`). confconsole.py stays out of `package:` for the reason
given above; the number it would report went from about 15 percent to 38
percent with the usage screen tests (`usage()` runs with
`subprocess.run`, `conf.path`, `netinfo.get_hostname` and the address
readers stubbed). The shared dialog fixtures (`FakeConsole`, `tc`,
`net_stubs`) moved to `tests/conftest.py` so every confconsole test file
uses the same stubbing.

## Measured on 2026-09-26 with the Instance menu

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| ifutil.py | 155 as above (unchanged file) | 551 | 230 | 100 percent, 0 missed, 0 partial |
| keelcli.py (new: the keel client of the Instance menu) | 50 in tests/test_keelcli.py: `spec_path`, `report_path`, `call` with `subprocess.run` replaced, the `KeelNotInstalled` path, `describe_exit` for every code of every command, `read_text`, `format_value`, `clip`, `diff_rows`, `align`, `summary`, `render_diff`, the four screen texts | 104 | 16 | 100 percent, 0 missed, 0 partial |
| plugins.d/Instance (new: View_spec, Apply_spec, Show_drift, Export_spec) | 17 in tests/test_instance_menu.py: each entry loaded through `plugin.Plugin` and run with a scripted console and `keelcli.call` replaced; the missing keel message, cancel paths, the exit code messages | 52 | 4 | 100 percent, 0 missed, 0 partial |
| confconsole.py | 57 as above (unchanged file) | 646 | 236 | 38 percent, not measured, as above |

Total 279 tests. Threshold in the caller: 100, unchanged; the measured
package is now `ifutil,keelcli,plugins.d/Instance`. The Instance menu is
the first plugin directory written under brief section 6 (no logic in the
dialogs): the entries only collect input, call `keel` through `keelcli`
and show its text, so they are measured at 100 percent alongside the
client. `keelcli.py` lives at the package root, next to `ifutil.py`,
because `plugin.py` loads entries with `spec_from_file_location` and
never adds the plugin directory to the import path; the root is already
on it. `tests/conftest.py` gained `FakeConsole.inputbox`.

## Measured on 2026-09-26 with the mark on the usage screen

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| ifutil.py | 155 as above (unchanged file) | 551 | 230 | 100 percent, 0 missed, 0 partial |
| keelbanner.py (new: which mark goes above the usage screen, and where) | 22 in tests/test_keelbanner.py: `terminal_size` (reported and fallback), `mark_size`, `fits` (too tall, too wide, empty), `read` (present and absent), `choose` (under the floor, full, small, none, a mark not installed), `above`, `added_rows` | 43 | 14 | 100 percent, 0 missed, 0 partial |
| keelcli.py | 50 as above (unchanged file) | 104 | 16 | 100 percent, 0 missed, 0 partial |
| plugins.d/Instance | 17 as above (unchanged file) | 52 | 4 | 100 percent, 0 missed, 0 partial |
| confconsole.py | 63 in tests/test_confconsole_ifconf6.py and tests/test_confconsole_usage.py, the 6 new ones in `TestUsageMark` | 656 | 238 | 39 percent measured locally, up from 38; the touched lines (`usage`, `Console.msgbox`) have 0 missed and 0 partial |

Total 307 tests. Threshold in the caller: 100, unchanged; the measured
package is now `ifutil,keelbanner,keelcli,plugins.d/Instance`.

## Measured on 2026-09-27 with the database mode screens

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| keelcli.py | 50 as before plus 33 in tests/test_database_mode.py: the description each role builds, reading and staging and committing and discarding it, the refusal read out of what apply printed, the question that confirms it, and the three screen texts | 196 | 26 | 100 percent, 0 missed, 0 partial |
| dbscreen.py (new: the dialog flow the three mode screens share) | 30 in tests/test_database_mode.py: the form and its defaults, the engine from the description and from the machine, stage then validate then commit then apply, every way each step can fail, and the one question whose Yes loses data | 87 | 32 | 100 percent, 0 missed, 0 partial |
| plugins.d/Instance | 17 as before plus 3 on the menu itself and 16 on the four new screens | 90 | 14 | 100 percent, 0 missed, 0 partial |
| ifutil.py, keelbanner.py | unchanged | 594 | 244 | 100 percent, 0 missed, 0 partial |

Total **379 tests**, 100 percent over the measured package, which is now
`ifutil,keelbanner,keelcli,dbscreen,plugins.d/Instance`. Threshold in the
caller: 100, unchanged.

The screens hold no decision of their own. Each one says what its role is
and which fields it needs; `dbscreen` collects them, writes them into the
instance description and hands it to `keel`, and every refusal on the
screen is keel's own words rather than the console's. That is what keeps
the console and the headless path the same code path: what the operator
gets from Cloud / Replica is what `keel spec apply --system-only` does,
including its refusal to replace a database that holds data.

`dbscreen.py` lives at the package root next to `keelcli.py`, for the
reason given below: `plugin.py` loads entries with
`spec_from_file_location` and never adds the plugin directory to the
import path, and the repository root is already on it.

The console is a brand surface, so the usage screen carries the mark the
core overlay installs (`/etc/keel/banner.txt` and
`/etc/keel/banner-small.txt`), the same two files the login banner
reads. The decision is a module of its own, `keelbanner.py`, next
to `keelcli.py` and for the same reason: `plugin.py` loads entries with
`spec_from_file_location` and never adds the plugin directory to the
import path, and the repository root is already on it. `usage()` gained
five lines that ask it for a mark and grow the box by what the mark
takes; `Console.msgbox` gained an optional `height`, defaulting to the
box height it always used.

What the module enforces is the rule of the terminal surface: the mark
never costs the screen a line of what it already says. It is dropped to
the small mark, and then to nothing, before the usage text loses a row.
A terminal under 24 rows gets no mark at all; above that a mark needs the
25 rows of the usage box plus its own rows and the blank line between
them, whatever the installed art measures, so an 80 by 24 console and a
narrow serial line both keep the screen exactly as it was.
`tests/conftest.py` gained `FakeConsole.msgbox_kwargs` so a test can read
the height the box was asked for, and the `usage_env` fixture pins the
terminal size and the installed marks, so the existing usage tests do
not depend on the host carrying `/etc/keel`.

## Measured on 2026-09-27 with the centred mark

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| keelbanner.py | 60 in tests/test_keelbanner.py, up from 22: the 18 in `TestCenter` (an odd and an even leftover, a mark wider than the width, a mark exactly the width, a blank line, a line of spaces, trailing whitespace in the art, no trailing whitespace on the block, one indent for every line, the row count, plain ASCII, and the margins read off the block at seven widths), the 12 in `TestAnUnanticipatedSize` (marks from one character to 31 by 71, each measured, centred and costing the box only its own rows, and each dropped a row or a column short), `inner_width` (the frame, and the width `fits` and `center` share), `mark_size` on blocks of several shapes including ragged and empty, and the fallback ladder on a shrinking screen | 52 | 16 | 100 percent, 0 missed, 0 partial |
| ifutil.py, keelcli.py, dbscreen.py, plugins.d/Instance | unchanged files | 924 | 302 | 100 percent, 0 missed, 0 partial |
| confconsole.py | 68 in tests/test_confconsole_ifconf6.py and tests/test_confconsole_usage.py, the 8 in `TestUsageMark` | 658 | 238 | 39 percent measured locally, unchanged; the touched lines (`usage`) have 0 missed and 0 partial |

Total 419 tests, up from 379. Threshold in the caller: 100, unchanged, and
so is the measured package. Command:

    PYTHONPATH=. python3 -m coverage run --branch \
      --source=ifutil,keelbanner,keelcli,dbscreen,plugins.d/Instance \
      -m pytest -q tests
    python3 -m coverage report --show-missing

Two defects were fixed. The mark was prepended as it was read, so it sat
against the left edge of the dialog instead of under its middle;
`keelbanner.center` now shifts the whole block by one indent, measured
from the widest line, which keeps the mark's internal alignment (padding
each line on its own would not) and never truncates a mark as wide as the
box or wider. The width is `keelbanner.inner_width(cols)`, the one
definition `fits` measures against, so the width a mark is admitted on
and the width it is centred on cannot disagree. Only the mark is centred;
the usage text keeps its own left margin.

The second defect was documentation and tests stating how big the art is,
which is not this module's business: the art lives in the core overlay
and is redrawn there. The module docstring no longer names a size, the
fixtures in both test files are synthetic blocks of an arbitrary size
rather than copies of the shipped marks, and every expectation, including
the rows each terminal admits and the indent the screen gives, is derived
from the size the fixture itself measures. Redrawing the art changes no
test.

## Measured on 2026-09-30 with what the primary hands a replica

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| keelcli.py | as before plus those in tests/test_database_handout.py on the addresses a replica can use (IPv6 first, loopback and link local and names left out, the wildcard meaning every address of the machine), the addresses a loopback only primary is offered, the handout, the warning before a replica acts, and the secret file (0600 in a 0700 directory, a wider mode narrowed, one trailing newline, a generated value) | 265 | 36 | 100 percent, 0 missed, 0 partial |
| dbscreen.py | as before plus the password steps (kept, generated, typed, pasted, blank, cancelled), the password written after validation and before the apply and never for a refused description, and every stable address of this machine read off `/sys/class/net`, temporary and deprecated ones left out | 148 | 56 | 100 percent, 0 missed, 0 partial |
| plugins.d/Instance | as before, the Primary and Replica screens driven end to end with a fake console: the form, the password, the warning, the apply and the handout | 106 | 22 | 100 percent, 0 missed, 0 partial |
| ifutil.py, keelbanner.py | unchanged | 603 | 246 | 100 percent, 0 missed, 0 partial |

Total 462 tests, up from 419, 45 of them in the new
tests/test_database_handout.py. Threshold in the caller: 100, unchanged,
and so is the measured package. The `keel`, `spec` and `screen` fixtures
moved from tests/test_database_mode.py to tests/conftest.py, because both
database files use them, and `FakeConsole` answers `_wrapper
("passwordbox", ...)` from a `passwords` queue.

## Measured on 2026-09-30 after the review of #12

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| keelcli.py | as before plus the apply argv (--skip-network, --defer-certificate), the origin offered (the public /64, a unique local one when nothing is public, none without IPv6, a declared one kept), the handout's empty origin and failure warnings and its bare address, a bracketed address stored bare, the secret written all at once (no debris after a failed write, a failed replace or a refused temporary file), unique staged names, a fresh description, and putting files back | 325 | 58 | 100 percent, 0 missed, 0 partial |
| dbscreen.py | as before plus the private temporary directory (0700, removed and the environment restored even when the box raises), the handout read from a 0600 file that is gone afterwards, the password never in any keel argv, and No to dropping data rolling back the description and the password and applying the old description again | 191 | 62 | 100 percent, 0 missed, 0 partial |
| plugins.d/Instance | as before plus a failed primary apply and an empty origin list | 109 | 24 | 100 percent, 0 missed, 0 partial |
| ifutil.py, keelbanner.py | unchanged | 603 | 246 | 100 percent, 0 missed, 0 partial |

Total 493 tests, up from 462. Threshold in the caller: 100, unchanged.
`FakeConsole` gained `textbox`, reached as `console.console.textbox` the
way the real `Console` reaches pythondialog.

The final verification of #12 added 11 more: a commit that fails taking a
new password back, putting an older one back, and naming one that cannot
be; an old description without a server not applied again after No;
`declares_server` over a server section and six things that are not one;
and the handout on a terminal too small for its box. keelcli.py 334
statements and 60 branches, dbscreen.py 204 and 66, both 100 percent.
Total **504 tests**, 100 percent over the measured package.

## Measured on 2026-09-30 with the overlay screen

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| wgcli.py (new: what the overlay screen builds and says, without a dialog) | in tests/test_overlay_screen.py: the overlay read out of a description and written back as a copy, the address and port, the other node's address as a one-host prefix, a peer with blank fields left out, a peer replaced by key, removed, listed, every screen text including the confirmation instructions whenever a network change waits (the overlay's or the uplink's, brought up before a later step failed, or left by an earlier run) and only then, and an apply argv without --skip-network and with --skip-uplink | 84 | 10 | 100 percent, 0 missed, 0 partial |
| wgscreen.py (new: the dialog flow of the overlay screen) | in tests/test_overlay_screen.py: the public key from keel, the choices offered with and without an address and peers, keel's suggested first address, a peer added then confirmed from the console or left to a new session, a refused apply, an invalid peer, a description that cannot be staged, validated or committed (each leaving the file as it was), a cancelled form, a removal that asks first, and keel missing at each step | 102 | 42 | 100 percent, 0 missed, 0 partial |
| plugins.d/Instance | Overlay_network.py joins the entries every loader test runs | 4 more | 0 more | 100 percent, 0 missed, 0 partial |

Total 546 tests, 100 percent over the measured package, which is now
`ifutil,keelbanner,keelcli,dbscreen,wgcli,wgscreen,plugins.d/Instance`.
Threshold in the caller: 100, unchanged. `tests/conftest.py`'s
`FakeConsole.menu` answers from a `menus` queue when a test scripts one,
and fails as before when none is scripted.

Unlike the database screens, this one applies without `--skip-network`:
bringing the overlay up under keel's window is what it is for. It passes
keel's `--skip-uplink` (keel#49), so the uplink never moves from here,
and the package recommends `keel (>= 0.11.0)`, the first keel with that
flag.

Two of the 546 hand the descriptions the screen builds to a real `keel
spec validate`, so what the screen writes is judged by keel's own rules
and not by a mock of them: a valid address and peer pass, and a bad
port, key, endpoint, address and keepalive are each named by keel. They
run when a keel 0.11 or later is at hand (on `PATH`, or named by
`KEEL`), and skip otherwise, since keel is not a dependency of this
package.

## Measured on 2026-09-30 with the first boot role and Keel Cloud screens

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| keelfirstboot.py (new: the first boot entry point inithooks calls) | in tests/test_first_boot.py: the usage error and the script run as `__main__`, each reason a step is not asked (a declared role or key, a preseeded SKIP, keel missing, a description that does not read, no terminal) and keel-init asking anyway and ignoring the preseed, a preseeded key stored with no screen, the screen drawn on the terminal of standard input when standard output is a pipe (a real pseudo terminal and pipe), a console no taller than the terminal, the role menu with Standalone first and opening on the declared role, the engine asked of keel inspect quietly and a machine without a database server not asked, Standalone recorded without an apply or through its own screen, the Primary and Replica flows with each Later, the overlay step's choices, the Database mode screens loaded the way confconsole loads them, the key written to a 0600 file and never into the description, a held key kept on Keep, Cancel or an empty Replace and cleared only by Remove, with every failure leaving the description and the key file as they were | 265 | 90 | 100 percent, 0 missed, 0 partial |
| dbscreen.py | as before plus a long screen text read first in a box that scrolls, a field that holds more than its width, and password boxes sized to their text; `engine_of` asks the new `observed_engine`, which the first boot calls without a dialog | 221 | 70 | 100 percent, 0 missed, 0 partial |
| wgscreen.py | as before; `commit` takes the title its messages carry | 102 | 42 | 100 percent, 0 missed, 0 partial |
| plugins.d/Instance | Keel_Cloud.py joins the entries | 4 more | 0 more | 100 percent, 0 missed, 0 partial |

Total 646 tests with a keel 0.11 at hand (641 passed and 5 skipped
without one), 100 percent over the measured package, which gains
`keelfirstboot`. Threshold in the caller: 100, unchanged. Three of the
new tests hand what the first boot records (a standalone role, `hub:
api_key: skip`, a key file reference) to a real `keel spec validate`.

`confconsole.py` is not measured (see above); its usage screen tests
lose the TKLBAM and TurnKey Hub footer and gain one that checks neither
is shown and that the screen runs no command.

## Measured on 2026-10-01 with the maintainer's art in tiers

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| keelbanner.py | 92 in tests/test_keelbanner.py, up from 60: the tiers wide, full, small and none by width and by height on synthetic block character marks, the locale (LC_ALL, LC_CTYPE, LANG, spelled every way glibc accepts, and an empty setting skipped), the two ladders and their paths, `available` (the backtitle and the shadow, measured with dialog on trixie), `text_rows` (dialog's wrap of a real IPv6 usage line), `box_width`, and `read` of a UTF-8 file and of one that is not | 80 | 22 | 100 percent, 0 missed, 0 partial |
| confconsole.py | `TestUsageMark` has 12, up from 8: the box never taller than the room, 80 by 24 dual stack keeping the screen whole, the UTF-8 ladder in a UTF-8 locale, the wide mark widening the box, and the C locale never drawing a UTF-8 mark | | | not measured, see above; `usage` and `Console.msgbox` have 0 missed lines |

Total 682 tests with a keel 0.11 at hand (677 passed and 5 skipped
without one), 100 percent over the measured package, unchanged.
Threshold in the caller: 100, unchanged.

The tier is chosen from the room the dialog has, not from the terminal:
dialog centres the box on the whole screen, so the backtitle costs four
rows and the shadow four columns, and the box needs its text, wrapped as
dialog wraps it, and five rows of frame, the blank row
`Console._wrapper` puts above the text, and the button. The 25 row floor
of the first version is gone: on 80 by 24 a 20 row box is what fits, so
the small mark goes above a usage text of up to seven rows, and a dual
stack usage screen keeps no mark.

## Measured on 2026-10-02 with the menus the manifest decides

| File | Tests | Stmts | Branches | Cover |
|------|-------|-------|----------|-------|
| keelmenu.py (new: which Keel screens a machine shows) | in tests/test_keelmenu.py: the chain's overlays and data engines from keel's resolution (replaced; two tests run keel's own where it is installed), an application's services, a chain keel cannot resolve or a keel that fails or is missing, the spec's appliance and mode and the overlay in use, Database mode, Overlay network and Keel Cloud placed for Core, Web, a MariaDB appliance and WordPress in each mode, the flag that turns Keel Cloud on, the Advanced menu and where the overlay screen is | 107 | 24 | 100 percent, 0 missed, 0 partial |
| keelfit.py (new: box sizes) | in tests/test_keelfit.py: the room the terminal leaves, a box cut to it, a menu as wide as its widest choice or line of text, a message box sized to its text, an item shortened with an ellipsis only past the full width | 43 | 8 | 100 percent, 0 missed, 0 partial |
| keelcli.py | as before plus the drift table stacked two lines a field when it is wider than the box | | | 100 percent, 0 missed, 0 partial |
| keelfirstboot.py, wgcli.py, wgscreen.py, plugins.d/Instance | as before plus the Keel Cloud gate at first boot and run by name, the overlay screen in 24 rows, the mesh address wording, the Instance menu built for each appliance and every Keel menu fitting 80 columns | | | 100 percent, 0 missed, 0 partial |

Total 796 tests with keel at hand (789 passed and 7 skipped without
it), 100 percent over the measured package, which gains `keelfit` and
`keelmenu`. Threshold in the caller: 100, unchanged.
`tests/test_confconsole_boxes.py` holds `Console`'s sizes; confconsole.py
stays unmeasured.

## Plan to reach 90 percent per file

Priority order (size: small under 30 lines of test, medium under 150,
large above). Addresses in fixtures are IPv6 wherever the code accepts
them, for example `2001:db8:1::10/64` with gateway `2001:db8:1::1` and
nameserver `2001:db8::53`.

1. `ifutil.py` (663 lines, large). Done on 2026-09-26 at 99.21 percent,
   then 100 percent with the static IPv6 change (`set_static6`,
   `set_dhcp6`, `get_ip6conf`, `_list_ipv6_global`, the IPv6 validators),
   see the tables above. First because the static IPv6 writer
   (plan 04, section 3.2) changes `NetworkInterfaces.set_static()`,
   `set_dhcp()`, `set_manual()`, `gen_default_if_config()` and the
   `inet_family` defaults, and no change lands there without a test.
   Pure functions to cover first: `_preprocess_interface_config`,
   `_list_to_data`, `_data_to_list`, `_get_raw_opts`,
   `_merge_iface_options`, `_strip_static_opts`, `_valid_ip`,
   `IPv4.parse`, `NetworkInterfaces` (`read` and `write` take a
   `conf_file` argument, so a scratch file replaces
   `/etc/network/interfaces`), `_parse_resolv`. Then the thin wrappers
   with stubs: `ifup`, `ifdown`, `get_ipv6conf` (a stub `ip` output with a
   `2001:db8::/64` address), `get_ifmethod`, `get_nameservers`,
   `unconfigure_if`, module `set_static` and `set_dhcp`, `get_ipconf`
   (`InterfaceInfo` stubbed, `sleep` replaced).
2. `ipaddr.py` (72, small): `is_legal_ip`, `IP` arithmetic, `IPRange`
   from CIDR and containment. Plan 04 item A3 makes `is_legal_ip` accept
   IPv6; the test comes first.
3. `conf.py` (73, small): every `op` of `Conf._load_conf` on a scratch
   file, the illegal line error, `path()` lookup order.
4. `plugin.py` (223, medium): plugin discovery from a scratch
   `plugins.d`, ordering, `description` files, `impByPath`, event
   manager.
5. `confconsole.py` (811, large): the dialogs hold logic today (the
   static form validator `_ifconf_staticip._validate`, `_validip`, the
   usage template rendering, the "not configured" decision of the
   network menu). Per brief section 6 that logic moves into functions
   without a dialog, tested directly with `dialog` stubbed; the dialog
   class then stays thin. `_ifconf_staticipv6` (plan 04 section 3.2) was
   written that way on 2026-09-26, with the stubbing in place in
   `tests/conftest.py` and `tests/test_confconsole_ifconf6.py` as the
   pattern for the rest of the file. The usage template rendering
   followed the same day (`render_usage`, `render_usage_line`,
   `describe_interface`, pure functions; `usage()` tested with stubs), and
   the mark above it the same way (`keelbanner.py`, measured at 100
   percent; `usage()` only asks it what fits).
   Left: `_ifconf_staticip._validate`, `_validip`, `_get_default_nic`,
   `_get_filtered_ifnames`, `_get_advmenu`, the installer and the loop.
6. `plugins.d` Python, smallest first (the Instance directory is done,
   see above, and is the pattern for the rest: a client module without a
   dialog, entries that only collect input and show text):
   Security_Update, tzdata,
   add-water-client, locales, example, Confconsole_auto_start, keyboard,
   cert_auto_renew (small each); apt, add-water-srv (request each route
   on `[::1]`), Secupdates_adv_conf, hostname, mail_relay (medium);
   dns_01 and get_certificate (medium to large, `requests`, `lexicon`
   and `dehydrated` stubbed).
7. Shell (decision 0004): confconsole-auto, dehydrated-confconsole.cron,
   hook-http-01, mail_relay.sh, hook-dns-01, turnkey-lexicon (small
   each); dehydrated-wrapper (268, large: split the port check, domain
   parsing and service handling into a sourceable library, stubs for
   `dehydrated`, `systemctl`, `netstat`, `curl`).
