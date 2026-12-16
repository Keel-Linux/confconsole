"""What confconsole shows the operator names Keel Linux, not TurnKey.

The backtitle at the top of every screen, the appliance name the menus
are titled with, and the text of the screens a Keel appliance ships are
checked for TurnKey's name and addresses. What stays, and why, is
ALLOWED: the names of commands a screen runs or tells the operator to
run, kept so that existing installs and documentation keep working.
"""

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# Every Python file whose strings reach a screen.
SHOWN = [
    "confconsole.py",
    "plugins.d/Mail_Relaying/mail_relay.py",
    "mailscreen.py",
    "plugins.d/Lets_Encrypt/get_certificate.py",
    "plugins.d/Lets_Encrypt/dns_01.py",
    "plugins.d/System_Settings/Secupdates_adv_conf.py",
    "plugins.d/System_Settings/Security_Update.py",
]
# Command names, not branding: the lexicon wrapper confconsole installs
# and the security update command inithooks installs.
ALLOWED = ["turnkey-lexicon", "turnkey-install-security-updates"]


def strings(path: str) -> list[str]:
    """Every string literal of the Python file at PATH but its docstrings
    and the names it imports"""
    tree = ast.parse((ROOT / path).read_text())
    skipped = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)):
            if ast.get_docstring(node, clean=False) is not None:
                skipped.add(id(node.body[0].value))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in skipped
    ]


def names_turnkey(text: str) -> bool:
    for allowed in ALLOWED:
        text = text.replace(allowed, "")
    return "turnkey" in text.lower() or "tklbam" in text.lower()


class FakePluginManager:
    def updateGlobals(self, values):
        self.globals = values


@pytest.fixture
def console_title(confconsole, monkeypatch):
    """The backtitle and appname a TurnkeyConsole is created with."""
    seen = {}

    class FakeConsole:
        def __init__(self, title, width, height):
            seen["title"] = title

    monkeypatch.setattr(confconsole, "Console", FakeConsole)
    monkeypatch.setattr(confconsole.netinfo, "get_hostname", lambda: "web")
    monkeypatch.setattr(confconsole, "APPNAME_PATH", "/nonexistent/appname")
    tc = confconsole.TurnkeyConsole(FakePluginManager(), object())
    return seen["title"], tc.appname


def test_backtitle_names_keel_linux(console_title):
    title, _ = console_title
    assert title == "Keel Linux Configuration Console"


def test_appname_without_etc_appname_names_keel_linux(console_title):
    _, appname = console_title
    assert appname == "Keel Linux WEB"


def test_first_boot_screens_carry_the_inithooks_backtitle():
    # The role and Keel Cloud screens run between the inithooks dialogs,
    # whose backtitle is "Keel Linux - First boot configuration"
    # (Keel-Linux/inithooks libinithooks/dialog_wrapper.py); the same words
    # keep the top line still as the operator moves from one to the next.
    import keelfirstboot

    assert keelfirstboot.BACKTITLE == "Keel Linux - First boot configuration"


def test_etc_appname_still_wins(confconsole, monkeypatch, tmp_path):
    path = tmp_path / "appname"
    path.write_text("My Site\n")
    monkeypatch.setattr(confconsole, "Console", lambda *args: None)
    monkeypatch.setattr(confconsole, "APPNAME_PATH", str(path))
    tc = confconsole.TurnkeyConsole(FakePluginManager(), object())
    assert tc.appname == "My Site"


@pytest.mark.parametrize("path", SHOWN)
def test_no_screen_text_names_turnkey(path):
    shown = [text for text in strings(path) if names_turnkey(text)]
    assert shown == []


def test_help_text_names_keel_linux(confconsole):
    # The module docstring is what --help prints.
    assert confconsole.__doc__.splitlines()[0] == (
        "Keel Linux Configuration Console"
    )
    assert "turnkey" not in confconsole.USAGE.lower()


def test_help_exits_zero(confconsole):
    with pytest.raises(SystemExit) as exc:
        confconsole.usage(code=0)
    assert exc.value.code == 0


def test_usage_error_exits_one(confconsole):
    with pytest.raises(SystemExit) as exc:
        confconsole.usage("bad option")
    assert exc.value.code == 1


def test_lexicon_wrapper_sends_problems_to_keel():
    text = (ROOT / "turnkey-lexicon").read_text()
    assert "turnkeylinux" not in text
    assert "TurnKey" not in text
    assert "https://git.pop.coop/Keel-Linux/confconsole/issues" in text


FORGEJO_DOCS = "https://git.pop.coop/Keel-Linux/confconsole/src/branch/master/"
SHIPPED = ["confconsole.py", "turnkey-lexicon", "plugins.d"]


def _shipped_texts():
    for name in SHIPPED:
        path = ROOT / name
        files = sorted(path.rglob("*")) if path.is_dir() else [path]
        for f in files:
            if f.is_file() and f.suffix in ("", ".py", ".txt", ".conf"):
                yield f, f.read_text(errors="replace")


def _joined(text):
    # Python joins adjacent string literals; the links are split over lines.
    return re.sub(r'"\s*\n\s*f?"', "", text)


def test_no_shipped_link_points_to_github():
    # The source is git.pop.coop; GitHub is only a push mirror.
    for f, text in _shipped_texts():
        assert "github.com/Keel-Linux" not in _joined(text), f


def test_every_forgejo_doc_link_names_a_file_in_the_tree():
    found = 0
    for _, text in _shipped_texts():
        joined = _joined(text)
        start = joined.find(FORGEJO_DOCS)
        while start != -1:
            rest = joined[start + len(FORGEJO_DOCS):]
            rel = rest.split('"')[0].split()[0].rstrip(".,)")
            assert (ROOT / rel).is_file(), rel
            found += 1
            start = joined.find(FORGEJO_DOCS, start + 1)
    assert found >= 3
