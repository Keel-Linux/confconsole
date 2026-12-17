"""The installation mode of this node, the first step of its first boot.

Handbook decisions 0028 and 0076: the operator chooses one of three
modes, simple, cloud simple or cloud advanced, and the appliance's
manifest says which of them it allows (``modes:``). The screen writes
``appliance.name``, ``installation.mode`` and every overlay of the chain
at that mode's column, the facts keel itself gives
(``keel.manifest.facts.gather``), and applies the description. The
first choice also writes ``firewall.state: enforce`` (decision 0097,
section 5), unless the description already says a state. Nothing
here decides what a mode means: the columns are the manifests', and
every check is ``keel spec validate``'s.

The mode is chosen once. Under keel-init a node that has a mode shows it
and offers one change only, cloud simple to cloud advanced, the move of
decision 0057.

A step with one answer only (an appliance that allows one mode, no
overlay to ask about) runs with no terminal too, so a headless first
boot is not held for a question that has one answer.

Handbook decision 0106: in every mode the installer asks whether to turn
on CrowdSec, Coraza and Anubis where the mode's column leaves them off
(OFFERED), Yes first; the cloud modes need them, so their column has
them on and nothing is asked there. A first boot with no person to ask
(no terminal: a spec given, cloud-init, an inithooks preseed) turns them
on and writes it. The manifests keep `disabled`, the default keel gives
an upgraded node that does not name an overlay, so an upgrade changes
no machine. A preseed that declares the mode skipped this step before:
now the step completes it, writing `appliance.name` and every overlay
the spec leaves out, and keeps what the spec declares.
"""

import os
import sys
from dataclasses import dataclass

import yaml

import keelcli
import keelmenu

OK = "ok"
ROOT = "/"
APPLIANCES = os.path.join("usr", "share", "keel", "appliances")
SUFFIX = ".yaml"
SIMPLE = "simple"
CLOUD_SIMPLE = "cloud_simple"
CLOUD_ADVANCED = "cloud_advanced"
MODES = (SIMPLE, CLOUD_SIMPLE, CLOUD_ADVANCED)
CLOUD_MODES = (CLOUD_SIMPLE, CLOUD_ADVANCED)
ENABLED = "enabled"
DISABLED = "disabled"
ASK = "ask"
VIP = "vip"
ENFORCE = "enforce"

TITLE = "Installation mode"
LABEL = {SIMPLE: "Simple", CLOUD_SIMPLE: "Cloud simple",
         CLOUD_ADVANCED: "Cloud advanced"}
MODE_OF = {label: mode for mode, label in LABEL.items()}
ITEM = {
    SIMPLE: "one node, no mesh",
    CLOUD_SIMPLE: "two nodes, failover by hand",
    CLOUD_ADVANCED: "two nodes and a witness, failover by itself",
}
TEXT = (
    "How this appliance is installed (decision 0028). You choose it once."
    "\n\n"
    "Simple: one node. Everything is on this machine, with no mesh.\n\n"
    "Cloud simple: two nodes, a primary and a replica on a WireGuard"
    " mesh. The data follows the primary. When the primary stops, you"
    " promote the replica by hand.\n\n"
    "Cloud advanced: two data nodes and a witness, three sites, etcd of"
    " three. When the primary stops, the replica takes over by itself.\n\n"
    "Choose the same mode on every node of the set."
)
ASK_TEXT = (
    "Turn on the overlay {name}?\n\n"
    "The appliance's manifest leaves it to you in the {label} mode."
)
# decision 0106: asked in every mode where the column leaves them off,
# and on when nobody is there to answer; in chain order. Each: what it
# does, then what it costs.
OFFERED = {
    "crowdsec": (
        "CrowdSec",
        ("reads the logs of this node and bans, in the firewall, the"
         " addresses that attack it. The addresses of your access network"
         " (Admin access) and of the mesh are never banned."),
        ("some memory, and an address that sends many bad requests is"
         " banned for some hours, also a person's."),
    ),
    "coraza": (
        "Coraza",
        ("a web application firewall in Nginx, with the OWASP Core Rule"
         " Set: it refuses requests that look like attacks."),
        ("it can refuse an unusual request of the application, and each"
         " request takes a little longer."),
    ),
    "anubis": (
        "Anubis",
        ("the browser of a new visitor solves a short proof-of-work"
         " challenge before the first page. It stops most scrapers and"
         " bots."),
        ("a short wait at the first visit, and a browser without"
         " JavaScript cannot pass."),
    ),
}
OFFER_TEXT = (
    "Turn on {title}?\n\n"
    "{title}: {what}\n\n"
    "Cost: {cost}\n\n"
    "Yes is recommended. To change it later: edit overlays.{name} in"
    " /etc/keel/instance.yaml, then keel spec apply --system."
)
COMPLETED = (
    "installation.mode is declared ({mode}): the appliance and the"
    " overlays the spec left out are written{answers}: {outcome}"
)
COMPLETE = (
    "installation.mode is declared ({mode}), and so are the appliance"
    " and every overlay of its chain"
)
NOT_COMPLETED = (
    "installation.mode is declared ({mode}), but the appliance and the"
    " overlays were NOT written: {problem}"
)
APPLIED = "{path}: installation.mode: {mode}\n\n{output}"
HELD = (
    "This node was installed in the {label} mode. The mode is chosen once"
    " (decision 0028), so this screen does not change it."
)
NOT_NAMED = (
    "\n\nIts description does not name the appliance or every overlay."
    " This screen does not change a node in use. To write them at the state"
    " this node has now, run: keel spec complete --dry-run, then keel spec"
    " complete, then keel spec apply --system --dry-run (decision 0106)."
)
# Written by the first boot when it leaves the mode step of a declared
# mode (a preseed) to keel-init: only then does keel-init write the
# sections. A node in use has no such mark, and keel-init does not
# change it (decision 0106).
PENDING = "/var/lib/confconsole/mode-pending"
MOVE_TEXT = (
    "This node was installed in the Cloud simple mode.\n\n"
    "Its pair can move to Cloud advanced (decision 0057): etcd of three,"
    " with a witness on a third site, and a failover that runs by itself."
    " Move both nodes of the pair, then add the witness. A move back is"
    " not possible.\n\n"
    "Keep Cloud simple, or move this node to Cloud advanced?"
)
KEEP = "Keep"
MOVE_CHOICES = [
    (KEEP, "stay in Cloud simple"),
    (LABEL[CLOUD_ADVANCED], "etcd of three; move both nodes of the pair"),
]
MOVE_NEXT = (
    "Next:\n\n"
    "  1. Do the same on the other node of the pair.\n"
    "  2. On a node of the pair, invite the witness: confconsole,"
    " Advanced Menu > Instance > Database mode > Cloud > Primary, or"
    " keel mesh invite. The witness is a Keel Core container in the"
    " Cloud advanced mode, with the role Witness.\n"
    "  3. On the node that made the mesh: keel mesh etcd form --dry-run,"
    " then keel mesh etcd form."
)
NO_MANIFEST = (
    "no appliance manifest under {where}, so no mode to choose: a machine"
    " of before decision 0041 keeps the screens it had"
)
SEVERAL = "{names} are installed, and none is built on the other"


@dataclass(frozen=True)
class Facts:
    """What the appliance's chain says about the modes

    `columns` maps each overlay of the chain, in chain order, to its
    state in each mode; `engines` are the data engines of the chain;
    `refused` the overlays the appliance refuses (manifest `refuses:`,
    keel 0.23.178, keel-opencloud#12), which are never asked.
    """

    name: str
    modes: tuple[str, ...] = MODES
    witness: bool = False
    columns: dict | None = None
    engines: frozenset = frozenset()
    refused: frozenset = frozenset()


def say(text: str) -> None:
    """What was done or not asked, and why: stderr, which inithooks
    journals"""
    print(f"keelfirstboot mode: {text}", file=sys.stderr)


def section(document: dict, key: str) -> dict:
    found = document.get(key)
    return found if isinstance(found, dict) else {}


def mode_of(document: dict) -> str:
    """The declared installation mode, or "" """
    mode = section(document, "installation").get("mode")
    return mode if mode in MODES else ""


def installed(root: str = ROOT) -> tuple[list[str], str]:
    """The appliance manifests that no other is built on, the top of the
    chain (how keel inspect names the appliance); and why none is one"""
    where = os.path.join(root, APPLIANCES)
    try:
        entries = sorted(os.listdir(where))
    except OSError:
        return [], NO_MANIFEST.format(where=where)
    names, bases = [], set()
    for entry in entries:
        if not entry.endswith(SUFFIX):
            continue
        names.append(entry[: -len(SUFFIX)])
        bases.add(base_of(os.path.join(where, entry)))
    tops = [name for name in names if name not in bases]
    if not tops:
        return [], NO_MANIFEST.format(where=where)
    return tops, ""


def base_of(path: str) -> str:
    """The base a manifest names, or "" when it cannot be read"""
    try:
        with open(path) as fob:
            document = yaml.safe_load(fob)
    except (OSError, yaml.YAMLError):
        return ""
    return str(document.get("base") or "") if isinstance(
        document, dict) else ""


def appliance_name(document: dict, root: str = ROOT) -> tuple[str, str]:
    """The declared appliance, else the one installed; (name, why not)"""
    declared = section(document, "appliance").get("name")
    if declared:
        return str(declared), ""
    tops, problem = installed(root)
    if problem:
        return "", problem
    if len(tops) > 1:
        return "", SEVERAL.format(names=" and ".join(tops))
    return tops[0], ""


def facts_of(document: dict, root: str = ROOT) -> tuple[Facts | None, str]:
    """The facts of this node's appliance, or None and why not"""
    name, problem = appliance_name(document, root)
    if problem:
        return None, problem
    try:
        from keel.manifest.facts import gather
    except ImportError:
        return None, keelcli.NOT_INSTALLED
    try:
        found = gather(root, name)
    except Exception as error:  # a keel that fails is an unknown chain
        return None, f"keel cannot read the chain of {name}: {error}"
    if found.problems or found.resolved is None:
        return None, "; ".join(found.problems) or (
            f"the chain of {name} does not resolve")
    return Facts(name, tuple(found.modes), bool(found.witness),
                 {one: dict(states) for one, states in
                  found.defaults.items()},
                 keelmenu.engines_of(found.resolved),
                 # a keel older than 0.23.178 names no refused overlay
                 frozenset(getattr(found, "refused", None) or ())), ""


def column(facts: Facts, mode: str, document: dict,
           answers: dict | None = None) -> dict:
    """Every overlay of the chain at the column of `mode`

    An `ask` takes the operator's answer. A node that declares
    `appliance.vip` keeps the VIP overlay on, which keel needs for it
    (keel.spec.validate_pair): the cloud simple pair that moves to cloud
    advanced is such a node.
    """
    answers = answers or {}
    overlays = {}
    for name, states in (facts.columns or {}).items():
        state = states.get(mode, DISABLED)
        overlays[name] = answers.get(name, state) if is_question(
            name, state, facts.refused) else state
    if section(document, "appliance").get("vip") and VIP in overlays:
        overlays[VIP] = ENABLED
    return overlays


def is_question(name: str, state: str, refused=frozenset()) -> bool:
    """Whether the operator gives this state: the manifest's `ask`, or
    an offered overlay the column leaves off (decision 0106), but never
    one the appliance refuses (keel-opencloud#12)"""
    if name in refused:
        return False
    return state == ASK or (name in OFFERED and state == DISABLED)


def asked(facts: Facts, mode: str, declared=()) -> list[str]:
    """The overlays whose state the operator gives in `mode`, but those
    the description `declared` already"""
    return [name for name, states in (facts.columns or {}).items()
            if is_question(name, states.get(mode, DISABLED), facts.refused)
            and name not in declared]


def unanswered(questions: list[str]) -> dict | None:
    """The answers with nobody to ask: an offered overlay is on (decision
    0106); None when a question has no such answer (the manifest's own
    `ask`), which waits for a person"""
    if any(name not in OFFERED for name in questions):
        return None
    return {name: ENABLED for name in questions}


def declared_overlays(document: dict) -> dict:
    """The overlays the description declares, enabled or disabled"""
    return {name: state for name, state in
            section(document, "overlays").items()
            if state in (ENABLED, DISABLED)}


def complete(document: dict, facts: Facts) -> bool:
    """Whether the description names the appliance and every overlay of
    its chain"""
    declared = declared_overlays(document)
    return bool(section(document, "appliance").get("name")) and all(
        name in declared for name in facts.columns or {})


def with_mode(document: dict, facts: Facts, mode: str,
              answers: dict | None = None, kept: bool = False) -> dict:
    """A new description at `mode`; a copy, never an edit in place.
    `kept`: the overlays the description declares stay (a mode that was
    declared, so its column is the same)"""
    appliance = {**section(document, "appliance"), "name": facts.name}
    installation = {**section(document, "installation"), "mode": mode}
    overlays = column(facts, mode, document, answers)
    if kept:
        overlays = {**overlays, **{
            name: state for name, state in
            declared_overlays(document).items() if name in overlays}}
    return {**document, "appliance": appliance,
            "installation": installation, "overlays": overlays}


def closed(document: dict) -> dict:
    """A copy with `firewall.state: enforce`, the state of a new node
    (decision 0097, section 5)

    A state the description declares stays: it is the operator's word.
    `enabled: true` stays too, because keel reads it as enforce and
    refuses it together with `state`. `enabled: false` records no
    choice (keel inspect of keel 0.23.97 wrote it where it found no
    file), so it goes. `allow` stays.
    """
    found = document.get("firewall")
    firewall = dict(found) if isinstance(found, dict) else {}
    if "state" in firewall or firewall.get("enabled") is True:
        return document
    firewall.pop("enabled", None)
    return {**document, "firewall": {**firewall, "state": ENFORCE}}


def record(path: str, document: dict, facts: Facts, mode: str,
           answers: dict | None = None, first: bool = False,
           kept: bool = False) -> tuple[str, keelcli.Result | None]:
    """Write the mode and apply it: (the problem or "", the apply)

    `first` is the first choice of the mode, on a new node: it also
    writes `firewall.state: enforce`. The move of decision 0057 is on a
    node in the field, where keel's rule B decides (decision 0097).
    `kept` keeps the overlays the description declares (with_mode)."""
    described = with_mode(document, facts, mode, answers, kept)
    problem = keelcli.save_spec(path, closed(described) if first
                                else described)
    if problem:
        return problem, None
    try:
        result = keelcli.call(keelcli.APPLY + ["--spec", path])
    except keelcli.KeelNotInstalled as error:
        return str(error), None
    return "", result


def applied_text(path: str, mode: str, problem: str,
                 result: keelcli.Result | None) -> str:
    if problem:
        return problem
    return APPLIED.format(path=path, mode=mode,
                          output=keelcli.apply_text(result))


def unattended(path: str, document: dict, can_ask: bool = False,
               explicit: bool = False) -> int | None:
    """The step when it has one answer, run with or without a terminal:
    its status, or None when the operator must be asked

    `can_ask`: a person can answer on a terminal, so the questions are
    asked; with nobody, an offered overlay is on (decision 0106).
    `explicit`: keel-init, which shows a declared mode (held)."""
    mode = mode_of(document)
    if mode and explicit:
        return None
    facts, problem = facts_of(document)
    if facts is None:
        say(f"{problem}; not asked")
        return 0
    if mode:
        return completed(path, document, facts, mode, can_ask)
    if len(facts.modes) != 1:
        return None
    mode = facts.modes[0]
    answers = unanswered(asked(facts, mode))
    if answers is None or (answers and can_ask):
        return None
    problem, result = record(path, document, facts, mode, answers,
                             first=True)
    if problem:
        say(f"{mode}, the one mode {facts.name} allows, was NOT recorded:"
            f" {problem}")
    else:
        say(f"{mode}, the one mode {facts.name} allows{said(answers)}:"
            f" {keelcli.describe_exit('apply', result.code)}")
    return 0


def said(answers: dict) -> str:
    """The answers taken with nobody to ask, for the journal"""
    if not answers:
        return ""
    return " (" + ", ".join(f"{name} {state}" for name, state in
                            answers.items()) + ", nobody to ask)"


def completed(path: str, document: dict, facts: Facts, mode: str,
              can_ask: bool) -> int | None:
    """A declared mode (a preseed): the appliance and the overlays the
    description leaves out are written and applied, with no firewall
    state (decision 0106); None when a person answers the questions"""
    if complete(document, facts):
        say(COMPLETE.format(mode=mode))
        return 0
    answers = unanswered(asked(facts, mode, declared_overlays(document)))
    if answers is None or (answers and can_ask):
        return None
    problem, result = record(path, document, facts, mode, answers,
                             kept=True)
    say(NOT_COMPLETED.format(mode=mode, problem=problem) if problem else
        COMPLETED.format(mode=mode, answers=said(answers),
                         outcome=keelcli.describe_exit('apply',
                                                       result.code)))
    return 0


def choose(console, path: str, document: dict) -> None:
    """The screen: the modes the appliance allows, or the mode it has"""
    facts, problem = facts_of(document)
    if facts is None:
        console.msgbox(TITLE, problem, autosize=True)
        return
    if mode_of(document):
        if not complete(document, facts) and os.path.exists(PENDING):
            # keel-init after a deferred first boot of a preseed: the
            # sections are still missing, so they are asked here (0106)
            finish(console, path, document)
            return
        held(console, path, document, facts)
        return
    choices = [(LABEL[mode], ITEM[mode]) for mode in MODES
               if mode in facts.modes]
    while True:
        # ESC is not an answer: a node with no mode has no role either
        # (BR1, 2026-11-06), so the question stays until it is answered
        code, choice = console.menu(TITLE, TEXT, choices, no_cancel=True,
                                    default_item=choices[0][0])
        if code == OK and save(console, path, document, facts,
                               MODE_OF[choice], first=True):
            return


def ask(console, names: list[str], mode: str) -> dict:
    """Yes or no for each overlay the operator gives; Yes is the box's
    first answer. ESC is not an answer: confconsole asks whether to quit,
    and the question stays."""
    answers = {}
    for name in names:
        if name in OFFERED:
            title, what, cost = OFFERED[name]
            question = OFFER_TEXT.format(title=title, what=what, cost=cost,
                                         name=name)
        else:
            question = ASK_TEXT.format(name=name, label=LABEL[mode])
        answers[name] = ENABLED if console.yesno(
            question, autosize=True) == OK else DISABLED
    return answers


def save(console, path: str, document: dict, facts: Facts,
         mode: str, first: bool = False) -> bool:
    """Ask what the column leaves to the operator, then record and apply;
    whether the mode was recorded"""
    answers = ask(console, asked(facts, mode), mode)
    problem, result = record(path, document, facts, mode, answers, first)
    console.msgbox(TITLE, applied_text(path, mode, problem, result),
                   autosize=True)
    return not problem


def finish(console, path: str, document: dict) -> None:
    """The first boot of a declared mode (a preseed) with a person at the
    terminal: the questions, then the appliance and the overlays the
    description leaves out (decision 0106)"""
    facts, problem = facts_of(document)
    if facts is None:
        console.msgbox(TITLE, problem, autosize=True)
        return
    mode = mode_of(document)
    answers = ask(console, asked(facts, mode, declared_overlays(document)),
                  mode)
    problem, result = record(path, document, facts, mode, answers,
                             kept=True)
    if not problem:
        pending(False)
    console.msgbox(TITLE, applied_text(path, mode, problem, result),
                   autosize=True)


def pending(on: bool) -> None:
    """Set or clear the mark of a mode step left to keel-init"""
    try:
        if on:
            os.makedirs(os.path.dirname(PENDING), exist_ok=True)
            with open(PENDING, "w") as fob:
                fob.write("keel-init writes the appliance and the overlays\n")
        else:
            os.remove(PENDING)
    except FileNotFoundError:
        pass
    except OSError as error:
        say(f"{PENDING}: {error.strerror or error}")


def held(console, path: str, document: dict, facts: Facts) -> None:
    """keel-init on a node with a mode: shown, and the one move offered"""
    mode = mode_of(document)
    if mode != CLOUD_SIMPLE or CLOUD_ADVANCED not in facts.modes:
        text = HELD.format(label=LABEL[mode])
        if not complete(document, facts):
            text += NOT_NAMED
        console.msgbox(TITLE, text, autosize=True)
        return
    code, choice = console.menu(TITLE, MOVE_TEXT, MOVE_CHOICES,
                                default_item=KEEP)
    if code != OK or choice == KEEP:
        return
    if save(console, path, document, facts, CLOUD_ADVANCED):
        console.msgbox(TITLE, MOVE_NEXT, autosize=True)
