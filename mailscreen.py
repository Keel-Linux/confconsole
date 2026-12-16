"""The Mail Relay screen (keel handbook decision 0092, amendment 2026-12-16).

The screen writes the ``mail`` section of the description and the
password file, then runs ``keel spec apply``: keel writes Postfix, so the
screen never edits main.cf. After a save it runs ``keel mail test`` and
shows the ``status=`` line of Postfix, and offers to send a queue that
waits. Every dialog is here; the decisions are in mailcli.
"""

import os

import dbscreen
import keelcli
import mailcli
from mailcli import TITLE

MENU_TEXT = (
    "Each application of this node sends its mail to the local Postfix."
    " Postfix sends it directly, or through a relay (a smart host) with a"
    " login. Most mail providers refuse mail sent directly from a server,"
    " so use a relay.")
CHOICES = [
    ("Relay", "Send through a relay with a login (port 587 or 465)"),
    ("Direct", "Send directly, with no relay"),
    ("Test", "Send a test message and show the result"),
    ("Queue", "Show the messages that wait, and send them now"),
]
FORM_TEXT = (
    "The relay and its login. Port 465 starts TLS at once; each other"
    " port must offer STARTTLS. 'Send as' is used only when the relay"
    " refuses the address of the application; empty: the login, when it"
    " is an email address.")
PASSWORD_TEXT = "The password of the relay login."
KEEP_TEXT = ("The password of the relay login. Leave it empty to keep the"
             " password that this node has now.")
TLS_TEXT = ("How to check the certificate of the relay. Use 'verify' for a"
            " public relay. Use 'encrypt' only for a relay with its own"
            " certificate.")
TLS_CHOICES = [
    ("verify", "TLS, and the certificate must name the host"),
    ("encrypt", "TLS, the certificate is not checked"),
]
IP_TEXT = (
    "The relay is an IP address, so keel cannot check its certificate"
    " (tls: encrypt). Another machine in the path can then read the"
    " password. Use the name of the relay when it has one.\n\nUse"
    " {host} with no certificate check?")
ALERTS_TEXT = (
    "System mail (cron, Monit, keel alerts) goes to one person. Give the"
    " address of the administrator.")
TESTING = "Logging in to {host}:{port} to test the login and the senders..."
FIELD_WIDTH = 60


def run(console) -> None:
    code, choice = console.menu(TITLE, MENU_TEXT, CHOICES)
    if code != console.OK:
        return
    {"Relay": relay, "Direct": direct, "Test": test,
     "Queue": queue}[choice](console)


def relay(console) -> None:
    path = keelcli.spec_path()
    document, problem = keelcli.load_description(path)
    if problem:
        console.msgbox(TITLE, problem)
        return
    asked = ask_relay(console, document)
    if asked is None:
        return
    alerts = mailcli.alerts_of(document) or ask_alerts(console, document)
    if not alerts:
        return
    domain = mailcli.mail_domain(document)
    app_sender = f"{mailcli.app_name(document)}@{domain}" if domain else ""
    send_as = mailcli.default_send_as(asked.user, asked.send_as)
    console.infobox(TESTING.format(host=asked.host, port=asked.port))
    found = mailcli.probe(asked, [s for s in (app_sender, send_as) if s],
                          alerts)
    if found.problem:
        console.msgbox(TITLE, f"Nothing was saved.\n\n{found.problem}")
        return
    chosen, problem = mailcli.choose_sender(found, app_sender, send_as)
    if problem:
        console.msgbox(TITLE, f"Nothing was saved.\n\n{problem}")
        return
    asked = mailcli.Relay(asked.host, asked.port, asked.user, asked.tls,
                          chosen, asked.password)
    document = mailcli.with_alerts(document, alerts)
    if not save(console, path, mailcli.with_mail(
            document, mailcli.section(asked)), asked.password):
        return
    console.msgbox(TITLE, sender_text(app_sender, chosen), autosize=True)
    test(console, alerts)


def sender_text(app_sender: str, chosen: str) -> str:
    if not chosen:
        return (f"The relay accepts {app_sender or 'the senders'}, so each"
                " application sends with its own address.")
    return (f"The relay refuses {app_sender or 'the address of the node'}."
            f" Each message leaves as {chosen}; the old address stays in"
            " the name of the sender, and Reply-To stays.")


def ask_relay(console, document: dict):
    """The relay the operator gives, or None"""
    now = mailcli.current_relay(document) or mailcli.postfix_relay()
    values = [str(now.get("host", "")),
              str(now.get("port", mailcli.DEFAULT_PORT)),
              str(now.get("user", "")), str(now.get("send_as", ""))]
    while True:
        fields = [(label, row, 0, value, row, 10, FIELD_WIDTH, 255)
                  for row, (label, value) in enumerate(zip(
                      ("Host", "Port", "Login", "Send as"), values), 1)]
        code, values = console.form(TITLE, FORM_TEXT, fields)
        if code != console.OK:
            return None
        values = [value.strip() for value in values]
        problem = mailcli.form_problem(*values)
        if not problem:
            break
        console.msgbox(TITLE, problem)
    host, port, user, send_as = values
    kept = mailcli.kept_password(now, host, user)
    password = dbscreen.passwordbox(console, TITLE,
                                    KEEP_TEXT if kept else PASSWORD_TEXT)
    if password is None or not (password or kept):
        return None
    if mailcli.is_ip(host):
        tls = "encrypt"
        if console.yesno(IP_TEXT.format(host=host), autosize=True) \
                != console.OK:
            return None
    else:
        code, tls = console.menu(TITLE, TLS_TEXT, TLS_CHOICES)
        if code != console.OK:
            return None
    return mailcli.Relay(host, int(port), user, tls, send_as,
                         password or kept)


def ask_alerts(console, document: dict) -> str:
    default = str((document.get("app") or {}).get("email") or "")
    while True:
        code, address = console.inputbox(TITLE, ALERTS_TEXT, default)
        if code != console.OK:
            return ""
        if mailcli.is_address(address.strip()):
            return address.strip()
        console.msgbox(TITLE, "Give one email address.")


def save(console, path: str, document: dict, password: str) -> bool:
    """Stage, validate, write the password, commit, apply: True when
    keel applied it"""
    staged, problem = keelcli.stage_spec(document, path)
    if problem:
        console.msgbox(TITLE, problem)
        return False
    result = call(console, ["spec", "validate", "--no-secret-files",
                            "--spec", staged])
    if result is None or result.code != keelcli.OK:
        keelcli.discard_spec(staged)
        if result is not None:
            console.msgbox(TITLE, keelcli.invalid_text(path, result),
                           autosize=True)
        return False
    before = [(path, keelcli.read_back(path)),
              (mailcli.SECRET, keelcli.read_back(mailcli.SECRET))]
    if password:
        problem = keelcli.write_secret(mailcli.SECRET, password)
        if problem:
            keelcli.discard_spec(staged)
            console.msgbox(TITLE, f"{path} was NOT changed.\n\n{problem}")
            return False
    problem = keelcli.commit_spec(staged, path)
    if problem:
        keelcli.discard_spec(staged)
        console.msgbox(TITLE, "\n\n".join(
            [f"{path} was NOT changed.", problem] + put_back(before[1:])))
        return False
    result = call(console, keelcli.APPLY + ["--spec", path])
    if result is not None and result.code == keelcli.OK:
        console.msgbox(TITLE, keelcli.apply_text(result), autosize=True)
        return True
    roll_back(console, path, before, result)
    return False


def put_back(before: list) -> list[str]:
    """Restore each file of `before`, the last written first; the lines
    for the operator, about what could NOT be put back"""
    problems = [problem for where, text in reversed(before)
                if (problem := keelcli.restore(where, text))]
    return (["These could NOT be put back as they were; fix them by hand:"]
            + problems) if problems else []


def roll_back(console, path: str, before: list, refused) -> None:
    """The apply failed: the description and the password go back, and the
    old description is applied again, so Postfix has the relay that
    worked before (the new one can be half written)"""
    problems = put_back(before)
    again = None
    if before[0][1] is not None and not problems:
        again = call(console, keelcli.APPLY + ["--spec", path])
    lines = [keelcli.apply_text(refused)] if refused is not None else []
    lines.append(f"{path} and the relay password were put back as they"
                 " were.")
    lines += problems
    if again is not None:
        lines.append(keelcli.apply_text(again))
    console.msgbox(TITLE, "\n\n".join(lines), autosize=True)


def direct(console) -> None:
    path = keelcli.spec_path()
    document, problem = keelcli.load_description(path)
    if problem:
        console.msgbox(TITLE, problem)
        return
    if console.yesno("Send each message directly, with no relay? Many"
                     " providers refuse such mail.", autosize=True) \
            != console.OK:
        return
    if not save(console, path, mailcli.with_mail(
            document, {"relay": "skip"}), ""):
        return
    try:
        os.unlink(mailcli.SECRET)
    except FileNotFoundError:
        pass
    except OSError as error:
        console.msgbox(TITLE, f"{mailcli.SECRET}: {error.strerror}")


def test(console, to: str = "") -> None:
    console.infobox("Sending a test message, and waiting for the result"
                    " (at most 60 s)...")
    argv = ["mail", "test"] + ([f"--to={to}"] if to else [])
    result = call(console, argv)
    if result is None:
        return
    head = {0: "The relay took the test message.",
            1: "The test message was NOT sent.",
            2: "No result yet: the message waits in the queue."}.get(
                result.code, keelcli.describe_exit("mail test", result.code))
    console.msgbox(TITLE, "\n\n".join(
        part for part in (head, result.stdout.strip(),
                          result.stderr.strip()) if part), autosize=True)
    queue(console, quiet=True)


def queue(console, quiet: bool = False) -> None:
    result = call(console, ["mail", "check", "--older-than", "0"])
    if result is None:
        return
    lines = (result.stdout + result.stderr).strip()
    if result.code == keelcli.OK:
        if not quiet:
            console.msgbox(TITLE, lines or "No message waits.")
        return
    if console.yesno(f"{lines}\n\nSend the messages that wait now?",
                     autosize=True) != console.OK:
        return
    result = call(console, ["mail", "flush"])
    if result is not None:
        console.msgbox(TITLE, (result.stdout + result.stderr).strip(),
                       autosize=True)


def call(console, argv: list[str]):
    """keel, or None when it is not installed and the screen said so"""
    return dbscreen.call(console, TITLE, argv)
