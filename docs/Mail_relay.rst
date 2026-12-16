Confconsole - Mail relay
========================

.. contents::

Overview
--------

Each application of a Keel node sends its mail to the local Postfix, at
``127.0.0.1:25`` or through ``/usr/sbin/sendmail``. The screen Mail Relay
says where Postfix sends it next (keel handbook decision 0092 and its
amendment of 2026-12-16). Most mail providers refuse mail that a server
sends directly, so use a relay with a login.

The screen does not edit ``main.cf``. It writes the ``mail`` section of
``/etc/keel/instance.yaml`` and the password file
``/etc/keel/secrets/mail_relay_password`` (mode 0600), and runs
``keel spec apply``. keel writes Postfix.

Relay
-----

1. Give the host, the port, the login and, if you want, a "Send as"
   address. Port 465 starts TLS at once. Each other port must offer
   STARTTLS, or the screen sends no password.
2. Give the password. If the node has a relay already, an empty field
   keeps its password.
3. Choose ``verify`` for a public relay, or ``encrypt`` for a relay with
   its own certificate.
4. If ``security.alerts`` has no address, give the address of the
   administrator. System mail goes there.

The screen then logs in to the relay and asks, with no message, if the
relay accepts the address of the application (for example
``wordpress@DOMAIN``). If it does, each application keeps its own
address. If it does not, each message leaves as the "Send as" address
(the login, when it is an email address). The old address stays in the
name of the sender, and ``Reply-To`` stays.

After the save, the screen sends a test message to the administrator and
shows the line of Postfix for it: ``status=sent``, ``deferred`` or
``bounced``, with the reason of the relay. If messages wait in the queue,
it offers to send them now.

Direct, Test and Queue
----------------------

- Direct: send with no relay (``mail: {relay: skip}``).
- Test: ``keel mail test``.
- Queue: ``keel mail check --older-than 0``, then ``keel mail flush``.

The same from a shell::

    keel mail test --to admin@example.org
    keel mail check
    keel mail flush
