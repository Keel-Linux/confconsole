"""What the Mail Relay screen decides, with no dialog (keel 0092).

The screen writes the ``mail`` section of the description and the
password file, and keel converges Postfix (``keel spec apply``). Before
it saves, it logs in to the relay with the values given and asks, with
``MAIL FROM`` and ``RCPT TO`` and no message, whether the relay accepts
the address of the application. Only when it does not is ``send_as``
written (amendment of 2026-12-16, section 2). Nothing here opens a
dialog; ``probe`` is the only function that uses the network.
"""

import os
import smtplib
import socket
import ssl
from dataclasses import dataclass, field

TITLE = "Mail Relay"
SECRET = "/etc/keel/secrets/mail_relay_password"
# where a password already is, in the order the screen keeps one
PASSWORD_TABLES = ("/etc/postfix/keel_relay_passwd",
                   "/etc/postfix/sasl_passwd")
TURNKEY_VERSION = "/etc/turnkey_version"
DEFAULT_PORT = 587
SMTPS_PORT = 465
TIMEOUT = 20
TLS_LEVELS = ("verify", "encrypt")
UNSAFE = set(" \t\r\n\"'$\\#,;/<>")


@dataclass(frozen=True)
class Relay:
    host: str
    port: int
    user: str
    tls: str
    send_as: str = ""
    password: str = field(default="", repr=False)


@dataclass(frozen=True)
class Probe:
    """What the relay said: `problem` is empty when the login worked;
    `accepted` maps each sender tried to the reply, None when taken"""

    problem: str
    accepted: dict


def is_address(text: str) -> bool:
    """One plain address: ASCII, no space or table character, and no
    leading "-" that a command reads as an option"""
    local, at, domain = text.partition("@")
    return bool(local and at and "." in domain and text.isascii()
                and text.isprintable() and not UNSAFE & set(text)
                and "@" not in domain and not text.startswith("-"))


def is_ip(text: str) -> bool:
    for family in (socket.AF_INET, socket.AF_INET6):
        try:
            socket.inet_pton(family, text)
            return True
        except OSError:
            pass
    return False


def form_problem(host: str, port: str, user: str, send_as: str) -> str:
    """What is wrong with the form, worded for the operator, or """""
    if not host or not host.isascii() or UNSAFE & set(host) \
            or ":" in host and not is_ip(host) \
            or any(len(label) > 63 for label in host.split(".")):
        return "Host: give the name or the IP address of the relay."
    if not (port.isascii() and port.isdigit()) or not 1 <= int(port) <= 65535:
        return "Port: give a number from 1 to 65535 (587, or 465)."
    if not user or not user.isascii() or not user.isprintable() \
            or UNSAFE & set(user) or ":" in user:
        return ("Login: give the login of the relay, with no space, quote,"
                " colon, $, #, comma or semicolon.")
    if send_as and not is_address(send_as):
        return "Send as: give one email address, or leave it empty."
    return ""


def default_send_as(user: str, send_as: str) -> str:
    """The address the relay surely accepts: the login, when it is one"""
    return send_as or (user if is_address(user) else "")


def context(tls: str) -> ssl.SSLContext:
    """verify checks the certificate and its name; encrypt does not"""
    made = ssl.create_default_context()
    if tls == "encrypt":
        made.check_hostname = False
        made.verify_mode = ssl.CERT_NONE
    return made


def connect(relay: Relay, smtp=smtplib.SMTP, smtps=smtplib.SMTP_SSL):
    """A logged in client: TLS first on 465, STARTTLS required on others"""
    tls = context(relay.tls)
    if relay.port == SMTPS_PORT:
        client = smtps(relay.host, relay.port, timeout=TIMEOUT,
                       context=tls)
        client.ehlo()
    else:
        client = smtp(relay.host, relay.port, timeout=TIMEOUT)
        client.ehlo()
        if not client.has_extn("starttls"):
            client.close()
            raise smtplib.SMTPNotSupportedError(
                "the relay offers no STARTTLS, so the password would go in"
                " clear text; nothing was sent")
        client.starttls(context=tls)
        client.ehlo()
    client.login(relay.user, relay.password)
    return client


def probe(relay: Relay, senders: list[str], to: str,
          smtp=smtplib.SMTP, smtps=smtplib.SMTP_SSL) -> Probe:
    """Log in, then try MAIL FROM each sender and RCPT TO `to`, and RSET;
    no message is sent"""
    try:
        client = connect(relay, smtp, smtps)
    except (smtplib.SMTPException, OSError, ssl.SSLError) as error:
        return Probe(describe(error), {})
    except ValueError:
        # smtplib encodes the login as ASCII; its error shows a part of
        # the password, so it is never shown
        return Probe("the relay login or the password has a character"
                     " that SMTP cannot send; nothing was sent", {})
    accepted = {}
    try:
        for sender in senders:
            code, reply = client.mail(sender)
            if code == 250:
                code, reply = client.rcpt(to)
            accepted[sender] = None if code in (250, 251) else \
                f"{code} {text(reply)}"
            client.rset()
        client.quit()
    except (smtplib.SMTPException, OSError, ValueError) as error:
        return Probe(describe(error), accepted)
    return Probe("", accepted)


def text(reply) -> str:
    return reply.decode(errors="replace") if isinstance(reply, bytes) \
        else str(reply)


def describe(error: Exception) -> str:
    if isinstance(error, smtplib.SMTPAuthenticationError):
        return f"the relay refused the login: {error.smtp_code}" \
            f" {text(error.smtp_error)}"
    if isinstance(error, ssl.SSLCertVerificationError):
        return (f"the certificate of the relay does not pass the check"
                f" ({error.verify_message}). Another machine can be in the"
                " path and read the password. Choose encrypt only when you"
                " know that the relay has a certificate of its own")
    return f"{type(error).__name__}: {error}"


def choose_sender(found: Probe, app_sender: str, send_as: str) -> tuple:
    """(send_as to write, or "", the problem): no rewrite when the relay
    takes the address of the application (section 2)"""
    if found.accepted.get(app_sender, "") is None:
        return "", ""
    if send_as and found.accepted.get(send_as, "") is None:
        return send_as, ""
    refused = "; ".join(f"{sender}: {reply}" for sender, reply
                        in found.accepted.items() if reply)
    return "", ("the relay refuses each sender that was tried ("
                f"{refused}). Give in 'Send as' an address of the account"
                " of the relay.")


def section(relay: Relay) -> dict:
    out = {"host": relay.host, "port": relay.port, "user": relay.user,
           "password": {"file": SECRET}, "tls": relay.tls}
    if relay.send_as:
        out["send_as"] = relay.send_as
    return {"relay": out}


def with_mail(document: dict, mail: dict) -> dict:
    return {**document, "mail": mail}


def alerts_of(document: dict) -> str:
    """security.alerts when it is an address, else """""
    value = str((document.get("security") or {}).get("alerts") or "")
    return value if is_address(value) else ""


def with_alerts(document: dict, address: str) -> dict:
    security = {**(document.get("security") or {}), "alerts": address}
    return {**document, "security": security}


def app_name(document: dict, root: str = "/") -> str:
    """wordpress for the WordPress image: the appliance of the spec, else
    the second word of /etc/turnkey_version, else keel"""
    name = str((document.get("appliance") or {}).get("name") or "")
    if name:
        return name
    try:
        with open(os.path.join(root, TURNKEY_VERSION.lstrip("/"))) as fob:
            words = fob.read().strip().split("-")
    except OSError:
        words = []
    return words[1] if len(words) > 2 else "keel"


def mail_domain(document: dict) -> str:
    """The domain the application sends from: app.domain, else the FQDN"""
    for value in ((document.get("app") or {}).get("domain"),
                  (document.get("instance") or {}).get("fqdn")):
        if value and "." in str(value):
            return str(value).rstrip(".")
    return ""


def current_relay(document: dict) -> dict:
    """The relay the description declares, or {}"""
    relay = (document.get("mail") or {}).get("relay")
    return relay if isinstance(relay, dict) else {}


def kept_password(now: dict, host: str, user: str, root: str = "/") -> str:
    """The password of this relay login that the node holds now, or "":
    an empty password field keeps it (amendment, section 7)

    Only for the same host and the same login, so a password never goes
    to a different relay or with a different login.
    """
    if str(now.get("host", "")) != host or now.get("user") != user:
        return ""
    if "password" in now:
        declared = now["password"]
        secret = declared.get("file") if isinstance(declared, dict) else None
        found = read(os.path.join(root, (secret or SECRET).lstrip("/")))
        if found.strip():
            return found.rstrip("\n")
    login, password = table_login(root)
    return password if login == user else ""


def table_login(root: str = "/") -> tuple[str, str]:
    """(login, password) of the line keyed by the relayhost of main.cf,
    in the first table that has one; ("", "") when none has"""
    value = relayhost(root)
    if not value:
        return "", ""
    for path in PASSWORD_TABLES:
        for line in read(os.path.join(root, path.lstrip("/"))).splitlines():
            if line.lstrip().startswith("#"):
                continue
            parts = line.split(None, 1)
            if len(parts) == 2 and parts[0] == value and ":" in parts[1]:
                login, _, password = parts[1].partition(":")
                return login, password
    return "", ""


def relayhost(root: str = "/") -> str:
    """The relayhost value of main.cf, or """""
    value = ""
    for line in read(os.path.join(root, "etc/postfix/main.cf")).splitlines():
        key, eq, rest = line.partition("=")
        if eq and key.strip() == "relayhost":
            value = rest.strip()
    return value


def read(path: str) -> str:
    try:
        with open(path) as fob:
            return fob.read()
    except OSError:
        return ""


def postfix_relay(root: str = "/") -> dict:
    """host, port and user of the relay Postfix has now, for a node whose
    description has no mail section yet (the old screen, or keel mail
    adopt): what the form shows first"""
    value = relayhost(root)
    if value.startswith("["):
        host, _, port = value[1:].partition("]")
        port = port.lstrip(":")
    else:
        host, _, port = value.partition(":")
    if host.lower().startswith("ipv6:"):
        host = host[5:]
    if not host:
        return {}
    found: dict = {"host": host, "user": table_login(root)[0]}
    if port.isdigit():
        found["port"] = int(port)
    return found
