"""Mail Relay: where Postfix sends the mail of this node (keel 0092)"""

import mailscreen
from mailcli import TITLE  # noqa: F401 (the title the menu tests read)


def run():
    mailscreen.run(console)
