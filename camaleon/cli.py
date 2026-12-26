"""Command-line interface for Camaleón's dry-run selector."""

from __future__ import annotations

import argparse
import json
import sys

from .core import RegistryError, load_registry, select


def main() -> int:
    parser = argparse.ArgumentParser(description="Camaleón capability router (dry-run only)")
    parser.add_argument("--registry", required=True, help="Path to a JSON capability registry")
    parser.add_argument("--capability", action="append", dest="capabilities", required=True,
                        help="Required capability; repeat for multiple requirements")
    parser.add_argument("--policy", choices=("balanced", "local_first", "no_paid"),
                        default="balanced")
    parser.add_argument("--no-external", action="store_true",
                        help="Reject external adapters")
    parser.add_argument("--no-paid", action="store_true",
                        help="Reject paid and unknown-cost adapters")
    parser.add_argument("--require-healthy", action="store_true",
                        help="Only accept providers marked healthy by a trusted health check")
    parser.add_argument("--allow-destructive", action="store_true",
                        help="Allow selection of destructive-risk adapters (does not execute them)")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable decision")
    args = parser.parse_args()

    try:
        registry = load_registry(args.registry)
        decision = select(
            registry,
            set(args.capabilities),
            args.policy,
            allow_external=not args.no_external,
            allow_paid=not args.no_paid,
            require_verified_health=args.require_healthy,
            allow_destructive=args.allow_destructive,
        )
    except (RegistryError, ValueError) as exc:
        print(f"camaleon: {exc}", file=sys.stderr)
        return 2

    if args.json:
        payload = {
            "selected": decision.selected.id if decision.selected else None,
            "adapter": decision.selected.adapter if decision.selected else None,
            "availability": decision.selected.availability if decision.selected else None,
            "explanation": decision.explanation,
            "eligible": [item.id for item in decision.candidates],
            "rejected": list(decision.rejected),
            "execution_performed": False,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(decision.explanation)
        print("Eligible:", ", ".join(item.id for item in decision.candidates) or "(none)")
        for item in decision.rejected:
            print(f"Rejected {item['id']}: {item['reason']}")

    return 0 if decision.selected else 2


if __name__ == "__main__":
    raise SystemExit(main())
