"""The Mail Relay screen (keel handbook 0092, amendment of 2026-12-16).

No dialog opens, no keel runs and no relay is reached: keelcli.call and
the SMTP classes are replaced, and the description and the password file
live in a temporary directory.
"""

import smtplib
import ssl
from pathlib import Path

import pytest
import yaml

import keelcli
import mailcli
import mailscreen
import plugin
from conftest import FakeConsole

ENTRY = (Path(__file__).resolve().parent.parent / "plugins.d"
         / "Mail_Relaying" / "mail_relay.py")
SPEC = {"version": 1, "instance": {"hostname": "blog"},
        "app": {"email": "owner@example.org", "domain": "blog.example.org"},
        "security": {"alerts": "skip"}}
RELAY = mailcli.Relay("mail.example.net", 587, "me@example.net", "verify",
                      "", "pw")


class FakeSmtp:
    """A relay: `refuse` maps a sender to the reply that refuses it"""

    refuse: dict = {}
    login_error = None
    starttls_offered = True
    fail_after_login = None
    seen: list = []

    def __init__(self, host, port, timeout, context=None):
        self.seen.append(("connect", host, port, context is not None))

    def ehlo(self):
        return 250, b"hi"

    def has_extn(self, name):
        return self.starttls_offered

    def starttls(self, context):
        self.seen.append(("starttls", context.verify_mode))

    def close(self):
        self.seen.append(("close",))

    def login(self, user, password):
        if self.login_error:
            raise self.login_error
        self.seen.append(("login", user))

    def mail(self, sender):
        if self.fail_after_login:
            raise self.fail_after_login
        self.sender = sender
        return self.refuse.get(sender, (250, b"ok"))

    def rcpt(self, to):
        return 250, b"ok"

    def rset(self):
        return 250, b"ok"

    def quit(self):
        self.seen.append(("quit",))


def smtp(**attrs):
    return type("Smtp", (FakeSmtp,), {"seen": [], **attrs})


@pytest.fixture
def keel(monkeypatch, tmp_path):
    """keelcli.call replaced; the description and secret under tmp_path"""
    state = {"calls": [], "answers": {}}
    spec = tmp_path / "instance.yaml"
    spec.write_text(yaml.safe_dump(SPEC))
    monkeypatch.setenv("KEEL_SPEC", str(spec))
    monkeypatch.setattr(mailcli, "SECRET", str(tmp_path / "secrets" / "pw"))

    def fake_call(argv):
        state["calls"].append(list(argv))
        for prefix, outcomes in state["answers"].items():
            if " ".join(argv).startswith(prefix) and outcomes:
                outcome = outcomes.pop(0)
                if isinstance(outcome, Exception):
                    raise outcome
                return keelcli.Result(("keel", *argv), *outcome)
        return keelcli.Result(("keel", *argv), 0, "", "")

    monkeypatch.setattr(keelcli, "call", fake_call)
    state["spec"] = spec
    state["tmp"] = tmp_path
    return state


def relay_console(**kwargs):
    values = dict(
        menus=[("ok", "Relay"), ("ok", "verify")],
        forms=[("ok", ["mail.example.net", "587", "me@example.net", ""])],
        passwords=[("ok", "s3cret")],
        inputs=[("ok", "admin@example.org")],
        yesno=["cancel"])
    values.update(kwargs)
    return FakeConsole(**values)


def texts(console, kind="msgbox"):
    return [call[2] if kind == "msgbox" else call[1]
            for call in console.calls if call[0] == kind]


class TestCli:
    def test_form_problems(self):
        assert mailcli.form_problem("", "587", "u", "") .startswith("Host")
        assert mailcli.form_problem("a b", "587", "u", "").startswith("Host")
        assert mailcli.form_problem("h:1", "587", "u", "").startswith("Host")
        assert mailcli.form_problem("2001:db8::1", "587", "u", "") == ""
        assert mailcli.form_problem("h", "x", "u", "").startswith("Port")
        assert mailcli.form_problem("h", "0", "u", "").startswith("Port")
        assert mailcli.form_problem("h", "25", "", "").startswith("Login")
        assert mailcli.form_problem("h", "25", "a b", "").startswith("Login")
        assert mailcli.form_problem("h", "25", "u", "x").startswith("Send")
        assert mailcli.form_problem("h", "465", "u", "a@b.org") == ""

    def test_addresses_and_ips(self):
        assert mailcli.is_address("a@b.org")
        assert not mailcli.is_address("a@b")
        assert not mailcli.is_address("a@b@c.org")
        assert not mailcli.is_address("a$1@b.org")
        assert mailcli.is_ip("192.0.2.1") and mailcli.is_ip("::1")
        assert not mailcli.is_ip("mail.example.net")

    def test_default_send_as(self):
        assert mailcli.default_send_as("me@x.org", "") == "me@x.org"
        assert mailcli.default_send_as("apikey", "") == ""
        assert mailcli.default_send_as("me@x.org", "o@x.org") == "o@x.org"

    def test_context(self):
        assert mailcli.context("verify").verify_mode == ssl.CERT_REQUIRED
        encrypt = mailcli.context("encrypt")
        assert encrypt.verify_mode == ssl.CERT_NONE
        assert not encrypt.check_hostname

    def test_probe_587_starttls_and_the_senders(self):
        fake = smtp(refuse={"wordpress@blog.example.org":
                            (501, b"5.5.4 not allowed")})
        found = mailcli.probe(RELAY, ["wordpress@blog.example.org",
                                      "me@example.net"], "a@x.org", fake)
        assert found.problem == ""
        assert found.accepted == {
            "wordpress@blog.example.org": "501 5.5.4 not allowed",
            "me@example.net": None}
        assert ("starttls", ssl.CERT_REQUIRED) in fake.seen
        assert ("login", "me@example.net") in fake.seen

    def test_probe_465_is_tls_at_once(self):
        fake = smtp()
        relay = mailcli.Relay("h.example", 465, "u", "encrypt", "", "pw")
        found = mailcli.probe(relay, ["a@b.org"], "c@d.org", smtp=None,
                              smtps=fake)
        assert found == mailcli.Probe("", {"a@b.org": None})
        assert fake.seen[0] == ("connect", "h.example", 465, True)

    def test_no_starttls_sends_no_password(self):
        fake = smtp(starttls_offered=False)
        found = mailcli.probe(RELAY, ["a@b.org"], "c@d.org", fake)
        assert "clear text" in found.problem
        assert not [s for s in fake.seen if s[0] == "login"]

    def test_probe_problems(self):
        auth = smtplib.SMTPAuthenticationError(535, b"5.7.8 bad")
        found = mailcli.probe(RELAY, [], "c@d.org", smtp(login_error=auth))
        assert found.problem == "the relay refused the login: 535 5.7.8 bad"
        cert = ssl.SSLCertVerificationError(1, "x")
        cert.verify_message = "hostname mismatch"
        found = mailcli.probe(RELAY, [], "c@d.org", smtp(login_error=cert))
        assert "Another machine can be in the path" in found.problem
        broken = smtp(fail_after_login=smtplib.SMTPServerDisconnected("gone"))
        found = mailcli.probe(RELAY, ["a@b.org"], "c@d.org", broken)
        assert found.problem == "SMTPServerDisconnected: gone"

    def test_choose_sender(self):
        app, me = "wordpress@blog.example.org", "me@example.net"
        taken = mailcli.Probe("", {app: None, me: None})
        assert mailcli.choose_sender(taken, app, me) == ("", "")
        refused = mailcli.Probe("", {app: "501 no", me: None})
        assert mailcli.choose_sender(refused, app, me) == (me, "")
        both = mailcli.Probe("", {app: "501 no", me: "553 no"})
        chosen, problem = mailcli.choose_sender(both, app, me)
        assert chosen == "" and "501 no" in problem and "553 no" in problem
        assert mailcli.choose_sender(both, app, "")[1]

    def test_section_and_document(self):
        relay = mailcli.Relay("h.example", 465, "u", "encrypt", "a@b.org",
                              "pw")
        assert mailcli.section(relay) == {"relay": {
            "host": "h.example", "port": 465, "user": "u",
            "password": {"file": mailcli.SECRET}, "tls": "encrypt",
            "send_as": "a@b.org"}}
        assert "send_as" not in mailcli.section(RELAY)["relay"]
        assert "pw" not in repr(relay)
        doc = mailcli.with_alerts({"security": {"x": 1}}, "a@b.org")
        assert doc == {"security": {"x": 1, "alerts": "a@b.org"}}
        assert mailcli.with_mail({}, {"relay": "skip"}) == {
            "mail": {"relay": "skip"}}
        assert mailcli.alerts_of(SPEC) == ""
        assert mailcli.alerts_of(doc) == "a@b.org"

    def test_app_name_and_domain(self, tmp_path):
        assert mailcli.app_name({"appliance": {"name": "odoo"}}) == "odoo"
        (tmp_path / "etc").mkdir()
        assert mailcli.app_name({}, str(tmp_path)) == "keel"
        (tmp_path / "etc" / "turnkey_version").write_text(
            "turnkey-wordpress-19.0-trixie-amd64\n")
        assert mailcli.app_name({}, str(tmp_path)) == "wordpress"
        assert mailcli.mail_domain(SPEC) == "blog.example.org"
        assert mailcli.mail_domain(
            {"app": {"domain": "localhost"},
             "instance": {"fqdn": "n.example.org."}}) == "n.example.org"
        assert mailcli.mail_domain({}) == ""

    def test_the_relay_now(self, tmp_path):
        assert mailcli.current_relay({"mail": {"relay": "skip"}}) == {}
        assert mailcli.current_relay(
            {"mail": {"relay": {"host": "h"}}}) == {"host": "h"}
        root = str(tmp_path)
        assert mailcli.postfix_relay(root) == {}
        postfix = tmp_path / "etc" / "postfix"
        postfix.mkdir(parents=True)
        (postfix / "main.cf").write_text("relayhost = h.example\n")
        assert mailcli.postfix_relay(root) == {"host": "h.example",
                                               "user": ""}
        (postfix / "sasl_passwd").write_text("# no login here\n")
        (postfix / "main.cf").write_text("relayhost = h.example:2525\n")
        assert mailcli.postfix_relay(root) == {"host": "h.example",
                                               "user": "", "port": 2525}
        (postfix / "main.cf").write_text("# x\nrelayhost = [m.example]:465\n")
        (postfix / "sasl_passwd").write_text("[m.example]:465 old@x.org:p\n")
        (postfix / "keel_relay_passwd").write_text(
            "[m.example]:465 me@x.org:p2\n")
        assert mailcli.postfix_relay(root) == {"host": "m.example",
                                               "user": "me@x.org",
                                               "port": 465}

    def test_the_password_kept(self, tmp_path):
        root = str(tmp_path)
        relay = {"host": "m.example", "user": "me@x.org"}
        assert mailcli.kept_password(relay, "m.example", "me@x.org",
                                     root) == ""
        postfix = tmp_path / "etc" / "postfix"
        postfix.mkdir(parents=True)
        (postfix / "main.cf").write_text("relayhost = [m.example]:465\n")
        (postfix / "sasl_passwd").write_text(
            "# [m.example]:465 me@x.org:commented\n"
            "[other.example]:587 me@x.org:other-relay\n"
            "[m.example]:465 me@x.org:pa:ss\n"
            "[m.example]:2525 b@x.org:other-port\n")
        assert mailcli.kept_password(relay, "m.example", "me@x.org",
                                     root) == "pa:ss"
        assert mailcli.kept_password(relay, "m.example", "b@x.org",
                                     root) == ""
        assert mailcli.kept_password(relay, "new.example", "me@x.org",
                                     root) == ""
        secret = tmp_path / "etc" / "keel" / "secrets"
        secret.mkdir(parents=True)
        (secret / "mail_relay_password").write_text("from-secret\n")
        declared = {**relay, "password": {"file": mailcli.SECRET}}
        assert mailcli.kept_password(declared, "m.example", "me@x.org",
                                     root) == "from-secret"
        (secret / "other").write_text("declared\n")
        declared = {**relay, "password": {"file": "/etc/keel/secrets/other"}}
        assert mailcli.kept_password(declared, "m.example", "me@x.org",
                                     root) == "declared"
        (secret / "other").write_text("")
        assert mailcli.kept_password(declared, "m.example", "me@x.org",
                                     root) == "pa:ss"
        assert mailcli.kept_password({**relay, "password": "x"}, "m.example",
                                     "me@x.org", root) == "from-secret"

    def test_the_login_of_the_relayhost_line(self, tmp_path):
        root = str(tmp_path)
        postfix = tmp_path / "etc" / "postfix"
        postfix.mkdir(parents=True)
        (postfix / "main.cf").write_text(
            "relayhost = [ipv6:2001:db8::25]:587\n")
        (postfix / "keel_relay_passwd").write_text(
            "[ipv6:2001:db8::25]:587 v6@x.org:pw\n")
        assert mailcli.postfix_relay(root) == {
            "host": "2001:db8::25", "user": "v6@x.org", "port": 587}
        (postfix / "main.cf").write_text("relayhost = [n.example]:587\n")
        assert mailcli.table_login(root) == ("", "")

    def test_unsafe_values_are_refused(self):
        assert not mailcli.is_address("-x@example.org")
        assert not mailcli.is_address("ä@example.org")
        assert mailcli.alerts_of({"security": {"alerts": "a@b.org\r\nX"}}) \
            == ""
        assert mailcli.form_problem("h", "²", "u", "").startswith("Port")
        assert mailcli.form_problem("a" * 64 + ".org", "587", "u", "") \
            .startswith("Host")
        assert mailcli.form_problem("h", "587", "ü", "").startswith("Login")
        assert mailcli.form_problem("h", "587", "a:b", "").startswith("Login")

    def test_a_password_smtp_cannot_send_is_never_shown(self):
        found = mailcli.probe(RELAY, [], "c@d.org", smtp(
            login_error=UnicodeEncodeError("ascii", "pässword", 1, 2, "x")))
        assert "cannot send" in found.problem
        assert "ä" not in found.problem


class TestRelay:
    @pytest.fixture(autouse=True)
    def relay_ok(self, monkeypatch):
        self.found = mailcli.Probe("", {"wordpress@blog.example.org": "501 no",
                                        "me@example.net": None})
        self.probed = []

        def fake_probe(relay, senders, to):
            self.probed.append((relay, senders, to))
            return self.found
        monkeypatch.setattr(mailcli, "probe", fake_probe)
        monkeypatch.setattr(mailcli, "app_name", lambda doc: "wordpress")
        monkeypatch.setattr(mailcli, "postfix_relay", lambda: {})

    def test_save_writes_the_section_the_secret_and_tests(self, keel):
        keel["answers"]["mail test"] = [(0, "queued as A\nA: status=sent", "")]
        console = relay_console()
        mailscreen.run(console)
        written = yaml.safe_load(keel["spec"].read_text())
        assert written["mail"] == {"relay": {
            "host": "mail.example.net", "port": 587, "user": "me@example.net",
            "password": {"file": mailcli.SECRET}, "tls": "verify",
            "send_as": "me@example.net"}}
        assert written["security"]["alerts"] == "admin@example.org"
        assert Path(mailcli.SECRET).read_text() == "s3cret\n"
        assert Path(mailcli.SECRET).stat().st_mode & 0o777 == 0o600
        relay, senders, to = self.probed[0]
        assert senders == ["wordpress@blog.example.org", "me@example.net"]
        assert to == "admin@example.org"
        calls = [" ".join(c) for c in keel["calls"]]
        assert calls[0].startswith("spec validate --no-secret-files")
        assert calls[1].startswith("spec apply --system-only")
        assert calls[2] == "mail test --to=admin@example.org"
        assert calls[3] == "mail check --older-than 0"
        shown = texts(console)
        assert any("Each message leaves as me@example.net" in t
                   for t in shown)
        assert any("A: status=sent" in t and "took the test" in t
                   for t in shown)
        assert not any("s3cret" in str(call) for call in console.calls)

    def test_a_relay_that_takes_the_app_address_gets_no_send_as(self, keel):
        self.found = mailcli.Probe("", {"wordpress@blog.example.org": None})
        console = relay_console()
        mailscreen.run(console)
        written = yaml.safe_load(keel["spec"].read_text())
        assert "send_as" not in written["mail"]["relay"]
        assert any("each application sends with its own address" in t
                   for t in texts(console))

    def test_alerts_already_set_are_not_asked(self, keel):
        keel["spec"].write_text(yaml.safe_dump(
            {**SPEC, "security": {"alerts": "ops@example.org"}}))
        console = relay_console(inputs=[])
        mailscreen.run(console)
        assert self.probed[0][2] == "ops@example.org"

    def test_a_bad_form_is_asked_again_and_an_ip_is_encrypt(self, keel):
        console = relay_console(
            menus=[("ok", "Relay")], yesno=["ok", "cancel"],
            forms=[("ok", ["", "587", "u", ""]),
                   ("ok", ["192.0.2.5", "465", "me@example.net", ""])])
        mailscreen.run(console)
        assert texts(console)[0].startswith("Host:")
        assert "cannot check its certificate" in texts(console, "yesno")[0]
        relay = self.probed[0][0]
        assert (relay.host, relay.port, relay.tls) == ("192.0.2.5", 465,
                                                       "encrypt")

    def test_an_ip_relay_not_confirmed_saves_nothing(self, keel):
        console = relay_console(
            menus=[("ok", "Relay")], yesno=["cancel"],
            forms=[("ok", ["192.0.2.5", "465", "me@example.net", ""])])
        mailscreen.run(console)
        assert self.probed == [] and keel["calls"] == []

    def test_a_failed_commit_puts_the_password_back(self, keel,
                                                    monkeypatch):
        Path(mailcli.SECRET).parent.mkdir()
        Path(mailcli.SECRET).write_text("old\n")
        monkeypatch.setattr(keelcli, "commit_spec",
                            lambda staged, path: "disk full")
        monkeypatch.setattr(keelcli, "restore",
                            lambda where, text: f"{where}: busy"
                            if text is None else keelcli.replace_file(
                                where, text))
        console = FakeConsole()
        assert not mailscreen.save(console, str(keel["spec"]), {}, "new")
        assert Path(mailcli.SECRET).read_text() == "old\n"
        assert "disk full" in texts(console)[0]

    def test_a_failed_rollback_says_what_stays(self, keel, monkeypatch):
        keel["answers"]["spec apply"] = [(16, "refused", "")]
        monkeypatch.setattr(keelcli, "restore",
                            lambda where, text: f"{where}: busy")
        console = FakeConsole()
        assert not mailscreen.save(console, str(keel["spec"]), {}, "new")
        assert "could NOT be put back" in texts(console)[-1]
        assert len([c for c in keel["calls"] if c[:2] == ["spec", "apply"]]) \
            == 1

    def test_an_empty_password_keeps_the_one_postfix_has(self, keel,
                                                         monkeypatch):
        monkeypatch.setattr(mailcli, "postfix_relay", lambda: {
            "host": "mail.example.net", "port": 465,
            "user": "me@example.net"})
        monkeypatch.setattr(mailcli, "kept_password",
                            lambda now, host, user: "old-pw")
        console = relay_console(passwords=[("ok", "")])
        mailscreen.run(console)
        assert self.probed[0][0].password == "old-pw"
        assert Path(mailcli.SECRET).read_text() == "old-pw\n"
        password_box = [c for c in console.calls if c[0] == "passwordbox"]
        assert "Leave it empty" in password_box[0][2]
        form = [c for c in console.calls if c[0] == "form"][0]
        assert [f[3] for f in form[2]] == ["mail.example.net", "465",
                                           "me@example.net", ""]

    @pytest.mark.parametrize("change", [
        {"forms": [("cancel", [])]},
        {"passwords": [("cancel", "")]},
        {"passwords": [("ok", "")]},
        {"menus": [("ok", "Relay"), ("cancel", "")]},
        {"inputs": [("cancel", "")]},
    ])
    def test_cancel_anywhere_saves_nothing(self, keel, change):
        before = keel["spec"].read_text()
        mailscreen.run(relay_console(**change))
        assert keel["spec"].read_text() == before
        assert keel["calls"] == []

    def test_a_bad_admin_address_is_asked_again(self, keel):
        console = relay_console(inputs=[("ok", "nobody"),
                                        ("ok", "a@example.org")])
        mailscreen.run(console)
        assert "Give one email address." in texts(console)
        assert self.probed[0][2] == "a@example.org"

    def test_a_failed_login_saves_nothing(self, keel):
        self.found = mailcli.Probe("the relay refused the login: 535", {})
        console = relay_console()
        mailscreen.run(console)
        assert "Nothing was saved" in texts(console)[0]
        assert keel["calls"] == []

    def test_every_sender_refused_saves_nothing(self, keel):
        self.found = mailcli.Probe("", {"wordpress@blog.example.org": "501",
                                        "me@example.net": "553"})
        console = relay_console()
        mailscreen.run(console)
        assert "refuses each sender" in texts(console)[0]

    def test_no_domain_means_no_app_sender(self, keel):
        keel["spec"].write_text(yaml.safe_dump(
            {"version": 1, "security": {"alerts": "a@b.org"}}))
        self.found = mailcli.Probe("", {"me@example.net": None})
        console = relay_console(inputs=[])
        mailscreen.run(console)
        assert self.probed[0][1] == ["me@example.net"]
        assert any("The relay refuses the address of the node" in t
                   for t in texts(console))

    def test_a_failed_apply_runs_no_test(self, keel):
        keel["answers"]["spec apply"] = [(16, "refused", "")]
        console = relay_console()
        mailscreen.run(console)
        assert ["mail", "check", "--older-than", "0"] not in keel["calls"]
        assert "exit 16" in texts(console)[-1]

    def test_an_unreadable_description(self, keel):
        keel["spec"].write_text("[not: a mapping")
        console = relay_console()
        mailscreen.run(console)
        assert "not valid YAML" in texts(console)[0]


class TestSave:
    def test_invalid_description_writes_nothing(self, keel):
        keel["answers"]["spec validate"] = [(3, "", "mail.relay: bad")]
        console = FakeConsole()
        assert not mailscreen.save(console, str(keel["spec"]),
                                   {"version": 1}, "pw")
        assert "was NOT changed" in texts(console)[0]
        assert not Path(mailcli.SECRET).exists()

    def test_keel_missing(self, keel):
        keel["answers"]["spec validate"] = [
            keelcli.KeelNotInstalled(keelcli.NOT_INSTALLED)]
        console = FakeConsole()
        assert not mailscreen.save(console, str(keel["spec"]), {}, "")
        assert texts(console) == [keelcli.NOT_INSTALLED]

    def test_apply_missing_or_failed(self, keel):
        keel["answers"]["spec apply"] = [
            keelcli.KeelNotInstalled(keelcli.NOT_INSTALLED),
            (16, "mail.relay: refused", "")]
        console = FakeConsole()
        before = keel["spec"].read_text()
        assert not mailscreen.save(console, str(keel["spec"]), {}, "")
        assert keel["spec"].read_text() == before
        keel["answers"]["spec apply"] = [(16, "mail.relay: refused", "")]
        assert not mailscreen.save(console, str(keel["spec"]), {}, "")
        assert "exit 16" in texts(console)[-1]
        assert "were put back as they were" in texts(console)[-1]
        assert keel["spec"].read_text() == before

    def test_staging_secret_and_commit_problems(self, keel, monkeypatch):
        console = FakeConsole()
        monkeypatch.setattr(keelcli, "stage_spec",
                            lambda doc, path: ("", "cannot stage"))
        assert not mailscreen.save(console, "p", {}, "")
        monkeypatch.undo()
        monkeypatch.setattr(keelcli, "call", lambda argv: keelcli.Result(
            ("keel",), 0, "", ""))
        monkeypatch.setattr(keelcli, "write_secret",
                            lambda path, value: "no space")
        assert not mailscreen.save(console, str(keel["spec"]), {}, "pw")
        monkeypatch.setattr(keelcli, "commit_spec",
                            lambda staged, path: "read only")
        assert not mailscreen.save(console, str(keel["spec"]), {}, "")
        assert texts(console) == ["cannot stage",
                                  f"{keel['spec']} was NOT changed.\n\n"
                                  "no space",
                                  f"{keel['spec']} was NOT changed.\n\n"
                                  "read only"]


class TestDirectTestQueue:
    def test_direct_writes_skip_and_removes_the_secret(self, keel):
        Path(mailcli.SECRET).parent.mkdir()
        Path(mailcli.SECRET).write_text("old\n")
        console = FakeConsole(menus=[("ok", "Direct")], yesno=["ok"])
        mailscreen.run(console)
        written = yaml.safe_load(keel["spec"].read_text())
        assert written["mail"] == {"relay": "skip"}
        assert not Path(mailcli.SECRET).exists()
        # no secret: nothing to remove, and no error
        mailscreen.run(FakeConsole(menus=[("ok", "Direct")], yesno=["ok"]))

    def test_direct_answered_no_or_failed(self, keel, monkeypatch):
        before = keel["spec"].read_text()
        mailscreen.run(FakeConsole(menus=[("ok", "Direct")],
                                   yesno=["cancel"]))
        assert keel["spec"].read_text() == before
        keel["answers"]["spec apply"] = [(16, "", "")]
        Path(mailcli.SECRET).parent.mkdir()
        Path(mailcli.SECRET).write_text("old\n")
        mailscreen.run(FakeConsole(menus=[("ok", "Direct")], yesno=["ok"]))
        assert Path(mailcli.SECRET).exists()

    def test_direct_on_a_broken_description_or_secret(self, keel,
                                                      monkeypatch):
        keel["spec"].write_text("- a list\n")
        console = FakeConsole(menus=[("ok", "Direct")])
        mailscreen.run(console)
        assert "not a mapping" in texts(console)[0]
        keel["spec"].write_text(yaml.safe_dump(SPEC))
        monkeypatch.setattr(mailcli, "SECRET", str(keel["tmp"]))
        console = FakeConsole(menus=[("ok", "Direct")], yesno=["ok"])
        mailscreen.run(console)
        assert texts(console)[-1].startswith(str(keel["tmp"]))

    @pytest.mark.parametrize("code,head", [
        (0, "The relay took the test message."),
        (1, "The test message was NOT sent."),
        (2, "No result yet"),
        (9, "keel mail test: exit 9"),
    ])
    def test_the_test_shows_the_line(self, keel, code, head):
        keel["answers"]["mail test"] = [(code, "A: status=x", "err")]
        console = FakeConsole(menus=[("ok", "Test")])
        mailscreen.run(console)
        assert texts(console)[0].startswith(head)
        assert "A: status=x" in texts(console)[0]
        assert keel["calls"][0] == ["mail", "test"]

    def test_queue_empty_late_and_flushed(self, keel):
        keel["answers"]["mail check"] = [(0, "", ""), (1, "", "1 deferred"),
                                         (1, "", "1 deferred")]
        keel["answers"]["mail flush"] = [(0, "tries again", "")]
        console = FakeConsole(menus=[("ok", "Queue")] * 3,
                              yesno=["cancel", "ok"])
        for _ in range(3):
            mailscreen.run(console)
        assert texts(console) == ["No message waits.", "tries again"]
        questions = [c[1] for c in console.calls if c[0] == "yesno"]
        assert questions == ["1 deferred\n\nSend the messages that wait"
                             " now?"] * 2

    def test_keel_missing_for_test_queue_and_flush(self, keel):
        missing = keelcli.KeelNotInstalled(keelcli.NOT_INSTALLED)
        keel["answers"]["mail test"] = [missing]
        keel["answers"]["mail check"] = [missing, (1, "late", "")]
        keel["answers"]["mail flush"] = [missing]
        console = FakeConsole(menus=[("ok", "Test"), ("ok", "Queue"),
                                     ("ok", "Queue")], yesno=["ok"])
        for _ in range(3):
            mailscreen.run(console)
        assert texts(console) == [keelcli.NOT_INSTALLED] * 3

    def test_the_menu_cancelled(self, keel):
        mailscreen.run(FakeConsole(menus=[("cancel", "")]))
        assert keel["calls"] == []


class TestEntry:
    def test_the_plugin_runs_the_screen(self, monkeypatch):
        seen = []
        monkeypatch.setattr(mailscreen, "run", seen.append)
        loaded = plugin.Plugin(str(ENTRY))
        console = FakeConsole()
        loaded.updateGlobals({"console": console})
        loaded.run()
        assert seen == [console]
        assert loaded.module.TITLE == "Mail Relay"
