"""Command line entry points. Exit codes: 0 allow or ok, 3 deny or refused, 2 invalid input or missing dependency."""
from __future__ import annotations

import json
import sys

from .bootstrap import ensure_pydantic

MISSING = {
    "allow": False,
    "ok": False,
    "reasons": ["pydantic is not installed: run pip install -r requirements-runtime.txt from the plugin folder, or apply skills/job-gates/references/gate-rules.md by hand"],
}


def gates_main(argv: list[str]) -> int:
    if not ensure_pydantic():
        print(json.dumps(MISSING))
        return 2
    from pydantic import ValidationError

    from .gates import GATES

    if len(argv) != 2 or argv[1] not in GATES:
        print(json.dumps({"allow": False, "reasons": ["usage: jobhunt_gates.py " + "|".join(GATES)]}))
        return 2
    model, fn = GATES[argv[1]]
    try:
        decision = fn(model.model_validate_json(sys.stdin.read()))
    except ValidationError as e:
        print(json.dumps({"allow": False, "reasons": [f"invalid input: {x['loc']} {x['msg']}" for x in e.errors()]}))
        return 2
    print(decision.model_dump_json())
    return 0 if decision.allow else 3


def workflow_main(argv: list[str]) -> int:
    if not ensure_pydantic():
        print(json.dumps(MISSING))
        return 2
    from pydantic import ValidationError

    from .workflow import (BudgetInput, CatchUpInput, ConfirmInput, Evidence, RouteInput, routes, ExpireInput, HandoverInput, InviteInput, PlanInput, RecoverInput, Ticket,
                           advance, budget, catch_up, confirm, expire, handover, invites, plan, recover)

    if len(argv) != 2 or argv[1] not in ("advance", "plan", "catchup", "budget", "recover", "handover", "expire", "confirm", "pace", "routes", "invites", "lock"):
        print("usage: jobhunt_workflow.py advance|plan|catchup|budget|recover|handover|expire|confirm|pace|routes|invites|lock < input.json", file=sys.stderr)
        return 2
    try:
        data = json.load(sys.stdin)
        if argv[1] == "plan":
            print(plan(PlanInput(**data)).model_dump_json())
            return 0
        if argv[1] == "budget":
            print(budget(BudgetInput(**data)).model_dump_json())
            return 0
        if argv[1] == "recover":
            print(recover(RecoverInput(**data)).model_dump_json())
            return 0
        if argv[1] == "expire":
            print(expire(ExpireInput(**data)).model_dump_json())
            return 0
        if argv[1] == "routes":
            print(routes(RouteInput(**data)).model_dump_json())
            return 0
        if argv[1] == "pace":
            from .pace import PaceInput, pace
            print(pace(PaceInput(**data)).model_dump_json())
            return 0
        if argv[1] == "invites":
            print(invites(InviteInput(**data)).model_dump_json())
            return 0
        if argv[1] == "lock":
            from .lock import LockInput, decide
            print(decide(LockInput(**data)).model_dump_json())
            return 0
        if argv[1] == "confirm":
            print(confirm(ConfirmInput(**data)).model_dump_json())
            return 0
        if argv[1] == "handover":
            print(handover(HandoverInput(**data)).model_dump_json())
            return 0
        if argv[1] == "catchup":
            print(catch_up(CatchUpInput(**data)).model_dump_json())
            return 0
        res = advance(Ticket(**data["ticket"]), Evidence(**data["evidence"]))
    except (ValidationError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)[:500]}))
        return 2
    print(res.model_dump_json())
    return 0 if res.ok else 3
