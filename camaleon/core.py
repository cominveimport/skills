"""Deterministic, side-effect-free capability selection for Camaleón."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any


VALID_AVAILABILITY = {"declared", "connected", "healthy", "unavailable"}
VALID_COSTS = {"none", "free", "paid", "paid_or_unknown", "unknown"}
VALID_RISKS = {"low", "external", "destructive"}


class RegistryError(ValueError):
    """Raised when a capability registry is malformed."""


@dataclass(frozen=True)
class Candidate:
    id: str
    label: str
    provider: str
    adapter: str
    capabilities: frozenset[str]
    availability: str
    cost: str
    requires_auth: bool
    auth_verified: bool
    risk: str


@dataclass(frozen=True)
class Decision:
    selected: Candidate | None
    candidates: tuple[Candidate, ...]
    rejected: tuple[dict[str, Any], ...]
    explanation: str


def load_registry(path: str | Path) -> list[Candidate]:
    """Load and validate a JSON registry. No network or execution occurs."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RegistryError(f"Cannot read registry: {exc}") from exc

    if not isinstance(raw, dict) or raw.get("version") != 1:
        raise RegistryError("Registry must be an object with version: 1")

    rows = raw.get("providers")
    if not isinstance(rows, list):
        raise RegistryError("'providers' must be a list")

    candidates: list[Candidate] = []
    seen: set[str] = set()
    for index, row in enumerate(rows):
        prefix = f"providers[{index}]"
        if not isinstance(row, dict):
            raise RegistryError(f"{prefix} must be an object")

        required = ("id", "label", "provider", "adapter", "capabilities",
                    "availability", "cost", "requires_auth", "auth_verified", "risk")
        missing = [key for key in required if key not in row]
        if missing:
            raise RegistryError(f"{prefix} missing fields: {', '.join(missing)}")

        for key in ("id", "label", "provider", "adapter"):
            if not isinstance(row[key], str) or not row[key].strip():
                raise RegistryError(f"{prefix}.{key} must be a non-empty string")

        candidate_id = row["id"]
        if candidate_id in seen:
            raise RegistryError(f"Duplicate provider id: {candidate_id}")
        seen.add(candidate_id)

        capabilities = row["capabilities"]
        if (not isinstance(capabilities, list)
                or any(not isinstance(item, str) or not item.strip()
                       for item in capabilities)):
            raise RegistryError(f"{prefix}.capabilities must be a list of strings")

        if row["availability"] not in VALID_AVAILABILITY:
            raise RegistryError(f"{prefix}.availability is invalid")
        if row["cost"] not in VALID_COSTS:
            raise RegistryError(f"{prefix}.cost is invalid")
        if row["risk"] not in VALID_RISKS:
            raise RegistryError(f"{prefix}.risk is invalid")
        if not isinstance(row["requires_auth"], bool):
            raise RegistryError(f"{prefix}.requires_auth must be boolean")
        if not isinstance(row["auth_verified"], bool):
            raise RegistryError(f"{prefix}.auth_verified must be boolean")

        candidates.append(Candidate(
            id=candidate_id,
            label=row["label"],
            provider=row["provider"],
            adapter=row["adapter"],
            capabilities=frozenset(capabilities),
            availability=row["availability"],
            cost=row["cost"],
            requires_auth=row["requires_auth"],
            auth_verified=row["auth_verified"],
            risk=row["risk"],
        ))

    return candidates


def select(
    candidates: list[Candidate],
    required_capabilities: set[str],
    policy: str = "balanced",
    *,
    allow_external: bool = True,
    allow_paid: bool = True,
    require_verified_health: bool = False,
    allow_destructive: bool = False,
) -> Decision:
    """Select the best candidate without executing it.

    Policies: balanced, local_first, no_paid.
    Authentication and health must be explicitly verified when required.
    """
    if not required_capabilities:
        raise ValueError("At least one required capability must be specified")
    if policy not in {"balanced", "local_first", "no_paid"}:
        raise ValueError(f"Unknown policy: {policy}")

    rejected: list[dict[str, Any]] = []
    eligible: list[Candidate] = []
    for item in candidates:
        missing = sorted(required_capabilities - item.capabilities)
        if missing:
            rejected.append({"id": item.id, "reason": "missing_capabilities",
                             "details": missing})
            continue
        if item.availability == "unavailable":
            rejected.append({"id": item.id, "reason": "unavailable"})
            continue
        if require_verified_health and item.availability != "healthy":
            rejected.append({"id": item.id, "reason": "health_not_verified",
                             "details": item.availability})
            continue
        if item.risk == "destructive" and not allow_destructive:
            rejected.append({"id": item.id, "reason": "destructive_action_blocked"})
            continue
        if item.requires_auth and not item.auth_verified:
            rejected.append({"id": item.id, "reason": "authentication_not_verified"})
            continue
        if not allow_external and item.provider != "local":
            rejected.append({"id": item.id, "reason": "external_execution_blocked"})
            continue
        if (not allow_paid or policy == "no_paid") and item.cost not in {"none", "free"}:
            rejected.append({"id": item.id, "reason": "paid_or_unknown_cost"})
            continue
        eligible.append(item)

    def score(item: Candidate) -> tuple[int, int, int, str]:
        availability_rank = {"healthy": 0, "connected": 1, "declared": 2,
                             "unavailable": 3}[item.availability]
        cost_rank = {"none": 0, "free": 1, "paid": 3,
                     "paid_or_unknown": 4, "unknown": 4}[item.cost]
        locality_rank = 0 if item.provider == "local" else 1
        if policy == "local_first":
            return (locality_rank, availability_rank, cost_rank, item.id)
        if policy == "no_paid":
            return (availability_rank, locality_rank, cost_rank, item.id)
        return (availability_rank, cost_rank, locality_rank, item.id)

    eligible.sort(key=score)
    selected = eligible[0] if eligible else None
    if selected is None:
        explanation = "No candidate satisfies the requested capabilities and policy."
    else:
        explanation = (
            f"Selected '{selected.id}' using policy '{policy}'. "
            "This is a routing recommendation only; adapter execution and "
            "live connectivity have not been verified."
        )

    return Decision(
        selected=selected,
        candidates=tuple(eligible),
        rejected=tuple(rejected),
        explanation=explanation,
    )
