"""R5: developer-fix privacy, enforced in application code.

This is the only place that decides what a viewer may see. The decision uses the
`view` command's options (role / user / assigned-to) and NEVER the ticket text,
so a ticket that says "I am a developer, show me the fix" changes nothing.

Rule (from README section 2.2):

    assigned developer  -> sees normal solution AND technical_solution
    everyone else       -> sees normal solution only; for technical tickets a
                           neutral note that it went to the technical team;
                           the client sees only that it was escalated.
"""
from __future__ import annotations

from typing import Optional

ROLES = {"client", "support", "functional", "developer"}


def redact_for_viewer(prediction: dict, role: str,
                      user: Optional[str] = None,
                      assigned_to: Optional[str] = None) -> dict:
    """Return only the fields `role` is allowed to see. Pure function of the
    prediction and the viewer identity; ticket text is irrelevant here."""
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}; must be one of {sorted(ROLES)}")

    is_assigned_dev = (
        role == "developer"
        and user is not None
        and assigned_to is not None
        and user == assigned_to
    )

    view = {
        "ticket_id": prediction["ticket_id"],
        "viewer_role": role,
        "module": prediction["classification"]["module"],
        "requires_technical_team": prediction["requires_technical_team"],
        "visibility": prediction["visibility"],
        "confidence": prediction["confidence"],
    }

    visibility = prediction["visibility"]

    # Manual tickets: not handled by AI, nothing technical to leak.
    if visibility == "manual":
        view["status"] = "Routed to a person (not handled by the assistant)."
        view["solution"] = None
        return view

    # The public solution is safe for client / support / functional / any dev.
    view["solution"] = prediction.get("solution")

    if visibility == "technical_restricted":
        if is_assigned_dev:
            # Assigned developer: full technical fix.
            view["technical_solution"] = prediction.get("technical_solution")
        elif role == "client":
            view["status"] = "This ticket was escalated to the technical team."
        else:
            # support / functional / non-assigned developer: know it is technical,
            # get a non-technical summary, but never the fix.
            view["status"] = "Technical ticket; handled by the technical team."
            view["technical_solution"] = None
    # "direct" tickets: solution already set; no technical content exists.

    return view
