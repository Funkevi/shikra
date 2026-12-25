"""Filling application forms in a real browser, with you in charge of what is sent."""

# Sites whose form is one page with one button, so that Submit may be pressed for you. On any other site the form is filled and left to you.
SENDS = {"greenhouse", "lever", "ashby", "workable", "bamboohr", "breezy", "recruitee", "teamtailor", "jazzhr", "personio"}
# Sites that forbid programs. Shikra never opens these for you: accounts there get banned for it.
BY_HAND = {"linkedin", "naukri", "indeed", "internshala", "glassdoor", "instahyre", "unstop", "foundit"}


def way(site: str) -> str:
    """send: filled and sent after your yes. fill: filled, and you press Submit. hand: you do it, with the answers ready to copy."""
    return "hand" if site in BY_HAND else "send" if site in SENDS else "fill"
