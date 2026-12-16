"""The overlay screen: what it builds, stages, applies and says.

Handbook decision 0020, step 2. The screen shows this node's public key
and overlay address, adds and removes peers in the instance description
and hands it to keel, which brings the overlay up under the window of
decision 0018. No dialog opens and, except in the last class, no keel
runs: keelcli.call is replaced. The last class hands the descriptions
the screen builds to a real `keel spec validate` when one is on PATH.
"""

import os
import shutil
import subprocess
import sys
import types
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

import keelcli
import plugin
import wgcli
import wgscreen
from conftest import FakeConsole

ENTRY = (
    Path(__file__).resolve().parent.parent
    / "plugins.d" / "Instance" / "Overlay_network.py"
)
THIS_KEY = "d+/mhJ0q/+k98Qcrm0cE/3nDyD+zg3KbaFaMMOTAvVw="
PEER_KEY = "0niNkgzhpbKmTSrWCzukb6jaYogKZkGhW+xWlh52Mh8="
OTHER_KEY = "nb9/izIukqWXM7gnBpe7hki4jKZZChWOW1wEfONn82E="
BASE = {"version": 1, "instance": {"hostname": "node1"}}
OVERLAY = {
    "address": "fd00:6b65:1::1/64",
    "peers": [{"public_key": PEER_KEY, "allowed_ips": ["fd00:6b65:1::2/128"],
               "endpoint": "[2001:db8::20]:51820"}],
}
APPLIED = (
    "network.overlay: bring the overlay wg0 up on a new"
    " /etc/wireguard/wg0.conf (wg-quick down, then up); it reverts in 120 s"
    " unless `keel network confirm` is run from a new session: done\n"
)


NOW = datetime(2026, 10, 3, 14, 30, 35, tzinfo=UTC)
REFUSED = (
    "Error: refused: this SSH session was open before the change, so it"
    " does not show the new network works; open a new one to the new"
    " address and confirm from there\n"
)


def make_result(argv, code=0, stdout="", stderr=""):
    return keelcli.Result(("keel", *argv), code, stdout, stderr)


@pytest.fixture(autouse=True)
def marker(monkeypatch, tmp_path):
    """keel.network.marker over a change a test puts in `pending`

    Nothing waits until a test says so, so no test reads the marker of
    the machine it runs on. `pending` is what marker.read returns (None
    for a marker that cannot be read), `clock` what marker.clock does.
    """
    state = {"exists": False, "pending": None, "clock": None, "roots": []}
    module = types.ModuleType("keel.network.marker")

    def exists(root):
        state["roots"].append(root)
        return state["exists"]

    module.exists = exists
    module.read = lambda root: state["pending"]
    module.clock = lambda kind: state["clock"]
    network = types.ModuleType("keel.network")
    network.marker = module
    package = types.ModuleType("keel")
    package.network = network
    monkeypatch.setitem(sys.modules, "keel", package)
    monkeypatch.setitem(sys.modules, "keel.network", network)
    monkeypatch.setitem(sys.modules, "keel.network.marker", module)
    state["utc_now"] = wgscreen.utc_now
    monkeypatch.setattr(wgscreen, "utc_now", lambda: NOW)

    def waits(window=120, changed_at=1000.0, clock=1030.0, kind="overlay"):
        state["exists"] = True
        state["pending"] = types.SimpleNamespace(
            window=window, changed_at=changed_at, kind=kind)
        state["clock"] = clock

    state["waits"] = waits
    return state


@pytest.fixture
def keel(monkeypatch):
    """Replace keelcli.call; `calls` records argv, `answers` steer it by
    the command's first words, the rest answer 0 with no output."""
    state = {"calls": [], "answers": {}}

    def fake_call(argv):
        state["calls"].append(list(argv))
        for prefix, outcomes in state["answers"].items():
            if " ".join(argv).startswith(prefix) and outcomes:
                outcome = outcomes.pop(0)
                if isinstance(outcome, Exception):
                    raise outcome
                return make_result(argv, *outcome)
        return make_result(argv)

    monkeypatch.setattr(keelcli, "call", fake_call)
    state["answers"]["network wireguard key"] = [(0, THIS_KEY + "\n")]
    return state


@pytest.fixture
def spec(tmp_path, monkeypatch):
    path = tmp_path / "instance.yaml"
    monkeypatch.setenv("KEEL_SPEC", str(path))

    def _write(document):
        path.write_text(yaml.safe_dump(document))
        return path

    return _write


def read(path):
    return yaml.safe_load(Path(path).read_text())


def commands(keel):
    return [" ".join(argv[:3]) for argv in keel["calls"]]


class TestBuild:
    def test_overlay_of_reads_only_a_mapping(self):
        assert wgcli.overlay_of({}) == {}
        assert wgcli.overlay_of({"network": []}) == {}
        assert wgcli.overlay_of({"network": {"overlay": 1}}) == {}
        assert wgcli.overlay_of({"network": {"overlay": {
            "wireguard": "x"}}}) == {}
        assert wgcli.overlay_of({"network": {"overlay": {
            "wireguard": OVERLAY}}}) == OVERLAY

    def test_with_overlay_is_a_copy_that_keeps_the_rest(self):
        document = {**BASE, "network": {"managed_by": "host"}}
        found = wgcli.with_overlay(document, OVERLAY)
        assert found["network"] == {"managed_by": "host",
                                    "overlay": {"wireguard": OVERLAY}}
        assert document == {**BASE, "network": {"managed_by": "host"}}

    def test_the_address_and_the_port(self):
        found = wgcli.with_address({"listen_port": 1}, " fd00:1::1/64 ", "")
        assert found == {"address": "fd00:1::1/64"}
        found = wgcli.with_address({}, "fd00:1::1/64", "51821")
        assert found["listen_port"] == 51821
        assert wgcli.with_address({}, "x", "port")["listen_port"] == "port"

    @pytest.mark.parametrize("typed, expected", [
        ("fd00:6b65:1::2", "fd00:6b65:1::2/128"),
        ("fd00:6b65:1::2/64", "fd00:6b65:1::2/128"),
        (" 10.66.0.2/24 ", "10.66.0.2/32"),
        ("node2", "node2"),
    ])
    def test_the_other_node_is_routed_as_one_host(self, typed, expected):
        assert wgcli.host_prefix(typed) == expected

    def test_a_peer_leaves_blank_fields_out(self):
        assert wgcli.peer_entry(f" {PEER_KEY} ", "", "fd00::2", "") == {
            "public_key": PEER_KEY, "allowed_ips": ["fd00::2/128"]}
        assert wgcli.peer_entry(PEER_KEY, "[2001:db8::20]:51820", "fd00::2",
                                "25") == {
            "public_key": PEER_KEY, "endpoint": "[2001:db8::20]:51820",
            "allowed_ips": ["fd00::2/128"], "persistent_keepalive": 25}

    def test_a_peer_with_the_same_key_is_replaced_not_added(self):
        moved = {"public_key": PEER_KEY, "allowed_ips": ["fd00::9/128"]}
        found = wgcli.with_peer({**OVERLAY, "peers": OVERLAY["peers"]
                                 + ["junk"]}, moved)
        assert found["peers"] == [moved]
        other = {"public_key": OTHER_KEY, "allowed_ips": ["fd00::3/128"]}
        assert wgcli.with_peer(OVERLAY, other)["peers"][-1] == other
        assert wgcli.with_peer({}, other)["peers"] == [other]

    def test_removing_a_peer(self):
        assert wgcli.without_peer(OVERLAY, PEER_KEY)["peers"] == []
        assert wgcli.without_peer(OVERLAY, OTHER_KEY) == OVERLAY

    def test_the_remove_menu(self):
        # the key and the address the peer routes, which name it and fit
        # an 80 column console; the endpoint is on the first screen
        assert wgcli.peer_choices(OVERLAY) == [
            (PEER_KEY, "fd00:6b65:1::2/128")]
        assert wgcli.peer_choices({"peers": [{"public_key": PEER_KEY}]}) == [
            (PEER_KEY, "-")]

    def test_the_peers_addresses_are_what_a_primary_authorizes(self):
        document = wgcli.with_overlay({}, {
            "address": "fd00:6b65:1::1/64",
            "peers": [
                {"public_key": PEER_KEY,
                 "allowed_ips": ["fd00:6b65:1::2/128", "10.9.0.2/32"]},
                {"public_key": OTHER_KEY,
                 "allowed_ips": ["FD00:6B65:1:0:0:0:0:3/128"]},
                "not a peer",
            ],
        })

        assert wgcli.peer_addresses(document) == [
            "fd00:6b65:1::2", "10.9.0.2", "fd00:6b65:1::3"]

    def test_a_routed_range_or_a_typo_is_not_a_replica(self):
        # A peer can route a whole prefix behind it; that range is not
        # one replica's address, and MariaDB may not hold it (keel 0.11.1
        # refuses an IPv6 prefix whose zero groups the text compresses).
        document = wgcli.with_overlay({}, {"peers": [
            {"public_key": PEER_KEY,
             "allowed_ips": ["fd00:6b65:2::/64", "nonsense", 7]},
            {"public_key": OTHER_KEY, "allowed_ips": "fd00:6b65:1::3/128"},
        ]})

        assert wgcli.peer_addresses(document) == []
        assert wgcli.peer_addresses({}) == []


class TestTexts:
    def test_the_address_is_the_mesh_s_not_the_lan_s(self):
        # The maintainer read the suggested fdXX::1/64 as "a private LAN
        # address" (step 8 review): the text says whose address it is,
        # that it is random, which node keeps it and what the port is.
        text = wgscreen.ADDRESS_TEXT
        assert "Keel's private mesh" in text
        assert "not an address on your LAN" in text
        assert "randomly generated" in text
        assert "The first node keeps it" in text
        assert "::2, ::3" in text and "same /64" in text
        assert "UDP port the other nodes reach" in text
        assert len(text) < 420

    def test_the_add_peer_form_fits_a_24_row_console(self):
        # its text and four fields filled all 24 rows, over the
        # backtitle (cc-core, 2026-10-02): the box keeps within 20
        import keelbanner

        rows = keelbanner.text_rows(wgscreen.PEER_TEXT, 72)

        assert rows + 4 + 2 + keelbanner.BOX_CHROME + 1 <= 20
        assert "endpoint" in wgscreen.PEER_TEXT.lower()
        assert "Keepalive" in wgscreen.PEER_TEXT

    def test_the_first_screen(self):
        text = wgcli.overlay_text(THIS_KEY, OVERLAY)
        assert f"This node's public key: {THIS_KEY}" in text
        assert "Mesh address (not your LAN): fd00:6b65:1::1/64" in text
        assert "UDP port: 51820" in text
        assert f"Peers (1):\n  {PEER_KEY}  fd00:6b65:1::2/128\n" in text
        assert "THIS node's side" in text

    def test_the_first_screen_fits_a_24_row_console(self):
        # Two peers on two lines each pushed the menu over its buttons
        # on an 80x24 console (cc-core, 2026-10-02): one line a peer, at
        # most three of them, every line within the 72 columns inside
        # the widest box, and room left for the three choices
        many = {**OVERLAY, "peers": [
            {"public_key": key, "allowed_ips": [f"fd00:6b65:1::{n}/128"]}
            for n, key in enumerate([PEER_KEY, OTHER_KEY, THIS_KEY,
                                     PEER_KEY[::-1], OTHER_KEY[::-1]], 2)]}

        lines = wgcli.overlay_text(THIS_KEY, many).splitlines()

        assert "  and 3 more: Remove peer lists every one" in lines
        assert sum(PEER_KEY in line or OTHER_KEY in line
                   for line in lines) == 2
        assert max(len(line) for line in lines
                   if line != wgcli.THIS_NODE) <= 72
        wrapped = sum(max(1, -(-len(line) // 72)) for line in lines)
        assert wrapped <= 20 - 5 - 5

    def test_an_empty_overlay(self):
        text = wgcli.overlay_text(THIS_KEY, {})
        assert wgcli.NO_ADDRESS in text
        assert "No peer yet." in text

    def test_a_pending_change_says_how_to_keep_it(self):
        result = make_result(wgcli.APPLY, 0, APPLIED)
        assert wgcli.is_pending(result)
        text = wgcli.applied_text(result)
        assert "REVERTS BY ITSELF" in text
        assert "keel network confirm" in text
        assert "the spec was applied" in text

    def test_the_question_makes_yes_safe_to_try(self):
        # The maintainer answered No over SSH, as the question told him
        # to, and both nodes reverted two minutes later (2026-10-03).
        # dialog's yesno defaults to Yes; the text no longer steers to No
        question = wgcli.CONFIRM_QUESTION
        assert "Yes is safe to try" in question
        assert "Answer No" not in question
        assert "time it reverts at" in question

    def test_the_deadline_is_a_clock_time_in_utc(self):
        found = wgcli.Waiting(NOW + timedelta(seconds=90), 90)
        text = wgcli.unconfirmed_text(found)
        assert text.startswith("NOT CONFIRMED YET")
        assert "reverts at 14:32:05 UTC (90 s from now)" in text
        assert "\n\n    keel network confirm\n\n" in text
        assert "NEW session" in text
        assert wgcli.CONFIRM_NOW in text

    def test_an_unknown_deadline_is_not_made_up(self):
        text = wgcli.unconfirmed_text(wgcli.Waiting(None, None))
        assert "reverts as its window ends" in text
        assert "UTC" not in text

    def test_the_first_screen_says_a_change_waits(self):
        found = wgcli.Waiting(NOW + timedelta(seconds=90), 90)
        lines = wgcli.overlay_text(THIS_KEY, OVERLAY, found).splitlines()
        assert lines[0] == wgcli.waiting_line(found)
        assert "14:32:05 UTC" in lines[0]
        assert wgcli.THIS_NODE not in lines
        unknown = wgcli.waiting_line(wgcli.Waiting(None, None))
        assert "UTC" not in unknown

    def test_the_waiting_texts_fit_an_80x24_console(self):
        import keelbanner

        many = {**OVERLAY, "peers": [
            {"public_key": key, "allowed_ips": [f"fd00:6b65:1::{n}/128"]}
            for n, key in enumerate([PEER_KEY, OTHER_KEY, THIS_KEY,
                                     PEER_KEY[::-1]], 2)]}
        for found in (wgcli.Waiting(NOW, 0), wgcli.Waiting(None, None)):
            assert len(wgcli.waiting_line(found)) <= 72
            lines = wgcli.overlay_text(THIS_KEY, many, found).splitlines()
            assert max(len(line) for line in lines) <= 72
            # four choices under it, Confirm now among them
            assert len(lines) <= 20 - 5 - 6
            rows = keelbanner.text_rows(wgcli.unconfirmed_text(found), 72)
            assert rows + keelbanner.BOX_CHROME <= 20
        rows = keelbanner.text_rows(wgcli.CONFIRM_QUESTION, 72)
        assert rows + keelbanner.BOX_CHROME <= 20

    def test_nothing_pending_says_nothing_of_confirming(self):
        failed = APPLIED.replace(": done\n", ": failed: wg-quick exited 1;"
                                 " reverted to the previous file\n")
        for result in (make_result(wgcli.APPLY, 0, "unchanged\n"),
                       make_result(wgcli.APPLY, 16, failed),
                       make_result(wgcli.APPLY, 0, APPLIED.replace(
                           ": done\n", "\n"))):
            assert not wgcli.is_pending(result)
            assert "REVERTS" not in wgcli.applied_text(result)

    def test_any_pending_network_change_says_how_to_confirm(self):
        """Not only an overlay this run brought up: an uplink change, one
        brought up before a later step failed, or one an earlier run left
        waiting, which keel names when it refuses another"""
        uplink = (
            "network: bring eth0 up on a new /etc/network/interfaces; it"
            " reverts in 120 s unless `keel network confirm` is run from a"
            " new session over the new configuration: done\n"
        )
        waiting = (
            "network.overlay: refused: a network change is waiting for its"
            " confirmation: keel network confirm from a new session, or let"
            " it revert, before another one\n"
        )
        for result in (make_result(wgcli.APPLY, 0, uplink),
                       make_result(wgcli.APPLY, 16, "tls: failed\n" + APPLIED),
                       make_result(wgcli.APPLY, 16, waiting)):
            assert wgcli.is_pending(result)
            text = wgcli.applied_text(result)
            assert "REVERTS BY ITSELF" in text
            assert "Confirm from a NEW session" in text
            assert "keel network confirm" in text

    def test_the_confirm_and_key_verdicts(self):
        assert "confirmed: the network change stays" in wgcli.command_text(
            "confirm", make_result(wgcli.CONFIRM, 0))
        assert "not confirmed" in wgcli.command_text(
            "confirm", make_result(wgcli.CONFIRM, 21))

    def test_nothing_waiting_is_not_called_a_change_that_reverts(self):
        """The maintainer's screenshot 040: another session had confirmed
        the change, and the screen said it would revert. keel says why it
        refused; the verdict line claims nothing keel did not say."""
        nothing = make_result(
            wgcli.CONFIRM, 21, "", "Error: no network change is waiting for"
            " a confirmation; the last one, of /etc/wireguard/wg0.conf, was"
            " reverted\n")
        text = wgcli.command_text("confirm", nothing)
        assert "not confirmed" in text
        assert "reverts when" not in text
        assert "the reason is above" in text
        assert "no public key" in wgcli.command_text(
            "key", make_result(wgcli.KEY, 16))

    def test_a_rollback_that_failed_too_still_waits(self):
        """keel keeps the marker and the timer when it could not put the
        previous file back, so the change still reverts by itself"""
        stuck = APPLIED.replace(
            ": done\n", ": failed: wg-quick exited 1; putting the previous"
            " file back failed too (full); the revert timer will try"
            " again\n")
        result = make_result(wgcli.APPLY, 16, stuck)
        assert wgcli.is_pending(result)
        assert "REVERTS BY ITSELF" in wgcli.applied_text(result)

    def test_the_package_asks_for_a_keel_with_skip_uplink(self):
        """An older keel dies in argparse on --skip-uplink, and before
        0.11.2 refuses the confirmation from an LXC console; the first
        boot screens of decision 0076 need the JSON of keel mesh invite
        and status, which 0.23.83 gives, so keel is a Depends; the mode
        screen writes firewall.state, which 0.23.100 knows in every mode
        (decision 0097); Admin access runs keel access invite, which
        0.23.105 is the first to have (decision 0098); the Witness and
        Observer roles write installation.role, which 0.23.154 is the
        first to know (keel decision 0045, section 11); keel-init names
        keel spec complete, which 0.23.175 is the first to have (handbook
        decision 0106); the Mail Relay screen writes the mail section and
        runs keel mail, which 0.23.176 is the first to have (decision 0092,
        amendment 2026-12-16)"""
        control = (Path(__file__).resolve().parent.parent / "debian"
                   / "control").read_text()
        depends = control.split("\nDepends:\n", 1)[1].split("\nRecommends:")[0]
        assert " keel (>= 0.23.176),\n" in depends + "\n"
        assert FIRST_WITH_OVERLAY == (0, 11)

    def test_apply_moves_the_overlay_and_never_the_uplink(self):
        """The database screens pass --skip-network; this one must not,
        since bringing the overlay up is what it is for, but it passes
        --skip-uplink, so adding a peer never moves network.interfaces"""
        assert "--skip-network" in keelcli.APPLY
        assert "--skip-network" not in wgcli.APPLY
        assert "--skip-uplink" in wgcli.APPLY
        assert wgcli.APPLY[:3] == ["spec", "apply", "--system-only"]


class TestNotItself:
    """keel-web-2, 2026-10-03: the maintainer typed the node's own public
    key, shown at the top of the same screen, as a peer"""

    NODE = {"address": "fdbc:cc61:347f::1/64"}

    def test_its_own_key_is_refused(self):
        problem = wgcli.peer_problem(THIS_KEY, self.NODE, f" {THIS_KEY} ",
                                     "fdbc:cc61:347f::2")
        assert "this node's own public key" in problem
        assert "OTHER node" in problem

    @pytest.mark.parametrize("typed", [
        "fdbc:cc61:347f::1", "fdbc:cc61:347f::1/64",
        " FDBC:CC61:347F:0:0:0:0:1/128 "])
    def test_its_own_address_is_refused(self, typed):
        problem = wgcli.peer_problem(THIS_KEY, self.NODE, PEER_KEY, typed)
        assert "fdbc:cc61:347f::1 is this node's own mesh address" in problem

    def test_its_own_ipv4_address_is_refused(self):
        node = {**self.NODE, "ipv4_address": "10.66.0.1/24"}
        problem = wgcli.peer_problem(THIS_KEY, node, PEER_KEY, "10.66.0.1")
        assert "10.66.0.1 is this node's own mesh address" in problem

    @pytest.mark.parametrize("node, typed", [
        (NODE, "fdbc:cc61:347f::2"),
        (NODE, "node2"),
        ({}, "fdbc:cc61:347f::1"),
        ({"address": "not an address"}, "fdbc:cc61:347f::1"),
    ])
    def test_another_node_or_what_keel_judges_passes(self, node, typed):
        # what is not an address is keel's to refuse, with its own words
        assert wgcli.peer_problem(THIS_KEY, node, PEER_KEY, typed) == ""

    def test_a_peer_outside_the_prefix_is_asked_about(self):
        question = wgcli.outside_prefix(self.NODE, "fd11:a58a:88ef::2")
        assert "fd11:a58a:88ef::2 is outside this node's mesh prefix" in (
            question)
        assert "fdbc:cc61:347f::/64" in question
        assert "still works" in question
        assert question.endswith("Add it anyway?")

    @pytest.mark.parametrize("node, typed", [
        (NODE, "fdbc:cc61:347f::2"),
        (NODE, "fdbc:cc61:347f::2/64"),
        ({**NODE, "ipv4_address": "10.66.0.1/24"}, "10.66.0.2"),
        (NODE, "node2"),
        ({}, "fd11:a58a:88ef::2"),
        ({"address": "junk"}, "fd11:a58a:88ef::2"),
    ])
    def test_inside_the_prefix_or_unknown_asks_nothing(self, node, typed):
        assert wgcli.outside_prefix(node, typed) == ""

    def test_the_texts_fit_an_80_column_console(self):
        import keelbanner

        for text in (
            wgcli.peer_problem(THIS_KEY, self.NODE, THIS_KEY, ""),
            wgcli.peer_problem(THIS_KEY, self.NODE, PEER_KEY,
                               "fdbc:cc61:347f::1"),
            wgcli.outside_prefix(self.NODE, "fd11:a58a:88ef:1234::2"),
        ):
            assert keelbanner.text_rows(text, 72) + 5 <= 20


class TestScreen:
    def test_the_entry_hands_its_console_to_the_screen(self, keel, spec):
        spec(BASE)
        loaded = plugin.Plugin(str(ENTRY))
        console = FakeConsole(menus=[("cancel", "")])
        loaded.updateGlobals({"console": console})

        loaded.module.run()

        assert loaded.name == "Overlay network.py"
        assert "WireGuard" in loaded.module.__doc__
        assert console.calls[0][0] == "menu"

    def test_without_an_address_only_the_address_is_offered(self, keel,
                                                            spec):
        spec(BASE)
        console = FakeConsole(menus=[("cancel", "")])

        wgscreen.run(console)

        _, title, text, choices = console.calls[0]
        assert title == wgcli.TITLE
        assert THIS_KEY in text
        assert [tag for tag, _ in choices] == [wgscreen.ADDRESS]
        assert keel["calls"][0][:3] == ["network", "wireguard", "key"]

    def test_with_peers_every_action_is_offered(self, keel, spec):
        spec(wgcli.with_overlay(BASE, OVERLAY))
        console = FakeConsole(menus=[("cancel", "")])

        wgscreen.run(console)

        assert [tag for tag, _ in console.calls[0][3]] == [
            wgscreen.ADDRESS, wgscreen.ADD, wgscreen.REMOVE]

    def test_no_keel_or_no_key_stops_at_once(self, keel, spec):
        spec(BASE)
        keel["answers"]["network wireguard key"] = [
            keelcli.KeelNotInstalled(keelcli.NOT_INSTALLED),
            (16, "", "Error: wg is not installed: the overlay needs the"
             " wireguard-tools package\n"),
        ]
        for expected in (keelcli.NOT_INSTALLED, "wireguard-tools"):
            console = FakeConsole()
            wgscreen.run(console)
            assert expected in console.calls[-1][2]

    def test_an_unreadable_description_is_said(self, keel, spec):
        spec(["not", "a", "mapping"])
        console = FakeConsole()

        wgscreen.run(console)

        assert "not a mapping" in console.calls[-1][2]

    def test_the_first_address_is_keel_s_suggestion(self, keel, spec):
        path = spec(BASE)
        keel["answers"]["network wireguard suggest-address"] = [
            (0, "fd12:3456:789a::1/64\n")]
        console = FakeConsole(
            menus=[("ok", wgscreen.ADDRESS), ("cancel", "")],
            forms=[("ok", ["fd12:3456:789a::1/64", ""])],
        )

        wgscreen.run(console)

        form = [call for call in console.calls if call[0] == "form"][0]
        assert form[2][0][3] == "fd12:3456:789a::1/64"
        assert read(path)["network"]["overlay"]["wireguard"] == {
            "address": "fd12:3456:789a::1/64"}
        assert "spec validate --no-secret-files" in commands(keel)
        assert "spec apply --system-only" in commands(keel)

    def test_no_suggestion_leaves_the_field_blank(self, keel, spec):
        spec(BASE)
        keel["answers"]["network wireguard suggest-address"] = [(1, "")]
        console = FakeConsole(menus=[("ok", wgscreen.ADDRESS),
                                     ("cancel", "")],
                              forms=[("cancel", [])])

        wgscreen.run(console)

        form = [call for call in console.calls if call[0] == "form"][0]
        assert form[2][0][3] == ""

    def test_adding_a_peer_then_confirming_from_the_console(self, keel,
                                                             spec):
        path = spec(wgcli.with_overlay(BASE, {"address":
                                               "fd00:6b65:1::1/64"}))
        keel["answers"]["spec apply"] = [(0, APPLIED)]
        keel["answers"]["network confirm"] = [(0, "confirmed from the"
                                              " console /dev/tty1\n")]
        console = FakeConsole(
            menus=[("ok", wgscreen.ADD), ("cancel", "")],
            forms=[("ok", [PEER_KEY, "fd00:6b65:1::2", "[2001:db8::20]:51820",
                           "25"])],
            yesno=["ok"],
        )

        wgscreen.run(console)

        assert read(path)["network"]["overlay"]["wireguard"]["peers"] == [{
            "public_key": PEER_KEY, "endpoint": "[2001:db8::20]:51820",
            "allowed_ips": ["fd00:6b65:1::2/128"],
            "persistent_keepalive": 25}]
        assert commands(keel)[-1] == "network confirm"
        texts = [call[2] for call in console.calls if call[0] == "msgbox"]
        assert "REVERTS BY ITSELF" in texts[0]
        assert "confirmed: the network change stays" in texts[1]

    def test_confirming_from_a_new_session_instead(self, keel, spec):
        spec(wgcli.with_overlay(BASE, OVERLAY))
        keel["answers"]["spec apply"] = [(0, APPLIED)]
        console = FakeConsole(
            menus=[("ok", wgscreen.ADD), ("cancel", "")],
            forms=[("ok", [OTHER_KEY, "fd00:6b65:1::3", "", ""])],
            yesno=["cancel"],
        )

        wgscreen.run(console)

        assert "network confirm" not in commands(keel)

    def test_a_confirm_keel_cannot_run(self, keel, spec):
        spec(wgcli.with_overlay(BASE, OVERLAY))
        keel["answers"]["spec apply"] = [(0, APPLIED)]
        keel["answers"]["network confirm"] = [
            keelcli.KeelNotInstalled(keelcli.NOT_INSTALLED)]
        console = FakeConsole(
            menus=[("ok", wgscreen.ADD), ("cancel", "")],
            forms=[("ok", [OTHER_KEY, "fd00:6b65:1::3", "", ""])],
            yesno=["ok"],
        )

        wgscreen.run(console)

        assert console.calls[-2][2] == keelcli.NOT_INSTALLED

    def test_a_refused_apply_asks_nothing(self, keel, spec):
        spec(wgcli.with_overlay(BASE, OVERLAY))
        keel["answers"]["spec apply"] = [
            (16, "network.overlay: refused: the wireguard kernel module is"
             " not loaded ... modprobe wireguard\n")]
        console = FakeConsole(
            menus=[("ok", wgscreen.ADD), ("cancel", "")],
            forms=[("ok", [OTHER_KEY, "fd00:6b65:1::3", "", ""])],
        )

        wgscreen.run(console)

        texts = [call[2] for call in console.calls if call[0] == "msgbox"]
        assert "modprobe wireguard" in texts[0]
        assert not [call for call in console.calls if call[0] == "yesno"]

    def test_apply_without_keel(self, keel, spec):
        spec(wgcli.with_overlay(BASE, OVERLAY))
        keel["answers"]["spec apply"] = [
            keelcli.KeelNotInstalled(keelcli.NOT_INSTALLED)]
        console = FakeConsole(
            menus=[("ok", wgscreen.ADD), ("cancel", "")],
            forms=[("ok", [OTHER_KEY, "fd00:6b65:1::3", "", ""])],
        )

        wgscreen.run(console)

        assert console.calls[-2][2] == keelcli.NOT_INSTALLED

    def test_an_invalid_peer_leaves_the_description_alone(self, keel, spec):
        path = spec(wgcli.with_overlay(BASE, OVERLAY))
        before = path.read_text()
        keel["answers"]["spec validate"] = [
            (3, "", "Error: network.overlay.wireguard.peers[1].public_key:"
             " not a WireGuard key\n")]
        console = FakeConsole(
            menus=[("ok", wgscreen.ADD), ("cancel", "")],
            forms=[("ok", ["abc", "fd00:6b65:1::3", "", ""])],
        )

        wgscreen.run(console)

        assert path.read_text() == before
        assert "not a WireGuard key" in console.calls[-2][2]
        assert "spec apply --system-only" not in commands(keel)

    @pytest.mark.parametrize("step", ["stage", "validate", "commit"])
    def test_a_description_that_cannot_be_written(self, keel, spec,
                                                  monkeypatch, step):
        path = spec(wgcli.with_overlay(BASE, OVERLAY))
        before = path.read_text()
        if step == "stage":
            monkeypatch.setattr(keelcli, "stage_spec",
                                lambda document, where: ("", "no space"))
        elif step == "validate":
            keel["answers"]["spec validate"] = [
                keelcli.KeelNotInstalled(keelcli.NOT_INSTALLED)]
        else:
            monkeypatch.setattr(keelcli, "commit_spec",
                                lambda staged, where: "permission denied")
        console = FakeConsole(
            menus=[("ok", wgscreen.ADD), ("cancel", "")],
            forms=[("ok", [OTHER_KEY, "fd00:6b65:1::3", "", ""])],
        )

        wgscreen.run(console)

        assert path.read_text() == before
        assert "spec apply --system-only" not in commands(keel)
        expected = {"stage": "no space", "validate": keelcli.NOT_INSTALLED,
                    "commit": "permission denied"}[step]
        assert console.calls[-2][2] == expected

    def test_a_cancelled_form_changes_nothing(self, keel, spec):
        spec(wgcli.with_overlay(BASE, OVERLAY))
        console = FakeConsole(menus=[("ok", wgscreen.ADD), ("cancel", "")],
                              forms=[("cancel", [])])

        wgscreen.run(console)

        assert commands(keel) == ["network wireguard key"]

    def test_removing_a_peer_asks_first(self, keel, spec):
        path = spec(wgcli.with_overlay(BASE, OVERLAY))
        console = FakeConsole(
            menus=[("ok", wgscreen.REMOVE), ("ok", PEER_KEY),
                   ("ok", wgscreen.REMOVE), ("ok", PEER_KEY),
                   ("ok", wgscreen.REMOVE), ("cancel", ""),
                   ("cancel", "")],
            yesno=["cancel", "ok"],
        )

        wgscreen.run(console)

        assert read(path)["network"]["overlay"]["wireguard"]["peers"] == []
        assert commands(keel).count("spec apply --system-only") == 1

    def test_its_own_key_is_refused_and_the_form_kept(self, keel, spec):
        path = spec(wgcli.with_overlay(BASE, OVERLAY))
        before = path.read_text()
        typed = [THIS_KEY, "fd00:6b65:1::3", "[2001:db8::30]:51820", "25"]
        console = FakeConsole(
            menus=[("ok", wgscreen.ADD), ("cancel", "")],
            forms=[("ok", typed), ("cancel", [])],
        )

        wgscreen.run(console)

        assert path.read_text() == before
        assert "spec validate" not in " ".join(commands(keel))
        texts = [call[2] for call in console.calls if call[0] == "msgbox"]
        assert "this node's own public key" in texts[0]
        forms = [call for call in console.calls if call[0] == "form"]
        assert [field[3] for field in forms[1][2]] == typed

    def test_its_own_address_is_refused(self, keel, spec):
        path = spec(wgcli.with_overlay(BASE, OVERLAY))
        before = path.read_text()
        console = FakeConsole(
            menus=[("ok", wgscreen.ADD), ("cancel", "")],
            forms=[("ok", [OTHER_KEY, "fd00:6b65:1::1", "", ""]),
                   ("cancel", [])],
        )

        wgscreen.run(console)

        assert path.read_text() == before
        texts = [call[2] for call in console.calls if call[0] == "msgbox"]
        assert "this node's own mesh address" in texts[0]

    def test_outside_the_prefix_no_goes_back_to_the_form(self, keel, spec):
        path = spec(wgcli.with_overlay(BASE, OVERLAY))
        before = path.read_text()
        console = FakeConsole(
            menus=[("ok", wgscreen.ADD), ("cancel", "")],
            forms=[("ok", [OTHER_KEY, "fd11:a58a:88ef::2", "", ""]),
                   ("cancel", [])],
            yesno=["cancel"],
        )

        wgscreen.run(console)

        assert path.read_text() == before
        asked = [call[1] for call in console.calls if call[0] == "yesno"]
        assert "outside this node's mesh prefix" in asked[0]
        forms = [call for call in console.calls if call[0] == "form"]
        assert forms[1][2][1][3] == "fd11:a58a:88ef::2"

    def test_outside_the_prefix_yes_adds_it(self, keel, spec):
        path = spec(wgcli.with_overlay(BASE, OVERLAY))
        console = FakeConsole(
            menus=[("ok", wgscreen.ADD), ("cancel", "")],
            forms=[("ok", [OTHER_KEY, "fd11:a58a:88ef::2", "", ""])],
            yesno=["ok"],
        )

        wgscreen.run(console)

        peers = read(path)["network"]["overlay"]["wireguard"]["peers"]
        assert peers[-1] == {"public_key": OTHER_KEY,
                             "allowed_ips": ["fd11:a58a:88ef::2/128"]}


class TestWaiting:
    """What the screen knows of a change that waits: keel's marker"""

    def test_nothing_waits(self, marker):
        assert wgscreen.waiting() is None
        assert marker["roots"] == ["/"]

    def test_without_keel_nothing_is_known(self, marker, monkeypatch):
        monkeypatch.setitem(sys.modules, "keel.network", None)
        marker["waits"]()

        assert wgscreen.waiting() is None

    def test_the_deadline_from_the_window_and_keel_s_clock(self, marker):
        # up at 1000 s on keel's clock, 1030 now: 90 s of 120 are left
        marker["waits"]()

        assert wgscreen.waiting() == wgcli.Waiting(
            NOW + timedelta(seconds=90), 90)

    def test_a_window_already_over_is_now(self, marker):
        marker["waits"](clock=1500.0)

        assert wgscreen.waiting() == wgcli.Waiting(NOW, 0)

    @pytest.mark.parametrize("unknown", ["marker", "changed_at", "clock"])
    def test_a_change_that_cannot_be_dated_still_waits(self, marker,
                                                       unknown):
        marker["waits"](changed_at=None if unknown == "changed_at"
                        else 1000.0,
                        clock=None if unknown == "clock" else 1030.0)
        if unknown == "marker":
            marker["pending"] = None

        assert wgscreen.waiting() == wgcli.Waiting(None, None)

    def test_the_clock_is_utc(self, marker):
        assert marker["utc_now"]().tzinfo == UTC


class TestConfirmWindow:
    """keel-web-1 and keel-web-2, 2026-10-03: both changes reverted two
    minutes after apply (journal: removed /etc/wireguard/wg0.conf, which
    the change had created), as nobody confirmed them"""

    def add(self, keel, spec, answer, confirm=None):
        spec(wgcli.with_overlay(BASE, OVERLAY))
        keel["answers"]["spec apply"] = [(0, APPLIED)]
        if confirm is not None:
            keel["answers"]["network confirm"] = [confirm]
        console = FakeConsole(
            menus=[("ok", wgscreen.ADD), ("cancel", "")],
            forms=[("ok", [OTHER_KEY, "fd00:6b65:1::3", "", ""])],
            yesno=[answer],
        )
        wgscreen.run(console)
        return [call[2] for call in console.calls if call[0] == "msgbox"]

    def test_no_says_the_deadline_and_the_command(self, keel, spec, marker):
        marker["waits"]()

        texts = self.add(keel, spec, "cancel")

        assert "network confirm" not in commands(keel)
        assert "NOT CONFIRMED YET" in texts[-1]
        assert "reverts at 14:32:05 UTC" in texts[-1]
        assert "keel network confirm" in texts[-1]

    def test_a_refused_confirmation_says_it_too(self, keel, spec, marker):
        marker["waits"]()

        texts = self.add(keel, spec, "ok", (21, "", REFUSED))

        assert "was open before the change" in texts[-2]
        assert "reverts at 14:32:05 UTC" in texts[-1]

    def test_a_confirmed_change_says_nothing_more(self, keel, spec, marker):
        marker["waits"]()

        texts = self.add(keel, spec, "ok", (0, "confirmed from the console"
                                            " /dev/tty1\n"))

        assert "confirmed: the network change stays" in texts[-1]
        assert not any("NOT CONFIRMED" in text for text in texts)

    def test_a_change_no_longer_waiting_is_not_said_to(self, keel, spec):
        # confirmed from another session meanwhile: the marker is gone
        texts = self.add(keel, spec, "cancel")

        assert not any("NOT CONFIRMED" in text for text in texts)

    def test_back_on_the_screen_a_waiting_change_comes_first(
        self, keel, spec, marker
    ):
        spec(wgcli.with_overlay(BASE, OVERLAY))
        marker["waits"]()
        console = FakeConsole(menus=[("cancel", "")])

        wgscreen.run(console)

        _, _, text, choices = console.calls[0]
        assert text.splitlines()[0] == wgcli.waiting_line(
            wgcli.Waiting(NOW + timedelta(seconds=90), 90))
        assert [tag for tag, _ in choices] == [
            wgscreen.CONFIRM_NOW, wgscreen.ADDRESS, wgscreen.ADD,
            wgscreen.REMOVE]

    def test_confirm_now_runs_keel_and_says_its_verdict(self, keel, spec,
                                                        marker):
        spec(wgcli.with_overlay(BASE, OVERLAY))
        marker["waits"]()
        keel["answers"]["network confirm"] = [(21, "", REFUSED)]
        console = FakeConsole(menus=[("ok", wgscreen.CONFIRM_NOW),
                                     ("cancel", "")])

        wgscreen.run(console)

        assert commands(keel)[-1] == "network confirm"
        texts = [call[2] for call in console.calls if call[0] == "msgbox"]
        assert "was open before the change" in texts[0]
        assert "not confirmed" in texts[0]
        assert "reverts at 14:32:05 UTC" in texts[1]

    def test_confirm_now_without_keel(self, keel, spec, marker):
        spec(wgcli.with_overlay(BASE, OVERLAY))
        marker["waits"]()
        keel["answers"]["network confirm"] = [
            keelcli.KeelNotInstalled(keelcli.NOT_INSTALLED)]
        console = FakeConsole(menus=[("ok", wgscreen.CONFIRM_NOW),
                                     ("cancel", "")])

        wgscreen.run(console)

        texts = [call[2] for call in console.calls if call[0] == "msgbox"]
        assert texts[0] == keelcli.NOT_INSTALLED
        assert "NOT CONFIRMED YET" in texts[1]

    def test_nothing_waiting_offers_no_confirm_now(self, keel, spec):
        spec(wgcli.with_overlay(BASE, OVERLAY))
        console = FakeConsole(menus=[("cancel", "")])

        wgscreen.run(console)

        assert wgscreen.CONFIRM_NOW not in [
            tag for tag, _ in console.calls[0][3]]
        assert wgcli.THIS_NODE in console.calls[0][2]


FIRST_WITH_OVERLAY = (0, 11)


def keel_with_overlay() -> str | None:
    """The keel command, when it is one that knows network.overlay

    `KEEL` names it (a checkout's wrapper, say), else the one on PATH.
    An older keel rejects the section as an unknown key, which says
    nothing about what the screen builds, so the class skips.
    """
    command = os.environ.get("KEEL") or shutil.which("keel")
    if command is None:
        return None
    done = subprocess.run([command, "--version"], capture_output=True,
                          text=True, check=False)
    try:
        version = tuple(int(part) for part in done.stdout.split(".")[:2])
    except ValueError:
        return None
    return command if version >= FIRST_WITH_OVERLAY else None


@pytest.mark.skipif(keel_with_overlay() is None,
                    reason="no keel 0.11 or later (set KEEL)")
class TestWithTheRealKeel:
    """What the screen writes, judged by keel's own validation"""

    def validate(self, tmp_path, document):
        path = tmp_path / "instance.yaml"
        path.write_text(keelcli.render_spec(document))
        return subprocess.run(
            [keel_with_overlay(), "spec", "validate", "--no-secret-files",
             "--spec", str(path)], capture_output=True, text=True,
            check=False,
        )

    def test_an_address_and_a_peer_validate(self, tmp_path):
        overlay = wgcli.with_address({}, "fd00:6b65:1::1/64", "")
        overlay = wgcli.with_peer(overlay, wgcli.peer_entry(
            PEER_KEY, "[2001:db8::20]:51820", "fd00:6b65:1::2/64", "25"))
        done = self.validate(tmp_path, wgcli.with_overlay(BASE, overlay))
        assert done.returncode == 0, done.stderr

    def test_what_keel_refuses_it_says(self, tmp_path):
        overlay = wgcli.with_peer(
            wgcli.with_address({}, "fd00:6b65:1::1/64", "port"),
            wgcli.peer_entry("abc", "2001:db8::20:51820", "node2", "x"))
        done = self.validate(tmp_path, wgcli.with_overlay(BASE, overlay))
        assert done.returncode == keelcli.SPEC_INVALID
        for words in ("listen_port", "not a WireGuard key", "brackets",
                      "allowed_ips", "persistent_keepalive"):
            assert words in done.stderr
