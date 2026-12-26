import json
import tempfile
import unittest
from pathlib import Path

from camaleon.core import Candidate, RegistryError, load_registry, select


def candidate_row(**overrides):
    row = {
        "id": "local",
        "label": "Local",
        "provider": "local",
        "adapter": "local.command",
        "capabilities": ["file.inspect", "code.test"],
        "availability": "healthy",
        "cost": "none",
        "requires_auth": False,
        "auth_verified": False,
        "risk": "low",
    }
    row.update(overrides)
    return row


def make_candidate(**overrides):
    row = candidate_row(**overrides)
    row["capabilities"] = frozenset(row["capabilities"])
    return Candidate(**row)


class RegistryTests(unittest.TestCase):
    def test_load_valid_registry(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registry.json"
            path.write_text(json.dumps({"version": 1, "providers": [candidate_row()]}))
            loaded = load_registry(path)
        self.assertEqual(loaded[0].id, "local")
        self.assertIn("file.inspect", loaded[0].capabilities)

    def test_reject_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registry.json"
            path.write_text(json.dumps({
                "version": 1,
                "providers": [candidate_row(), candidate_row()],
            }))
            with self.assertRaisesRegex(RegistryError, "Duplicate"):
                load_registry(path)


class SelectionTests(unittest.TestCase):
    def test_selects_local_free_candidate_under_no_paid_policy(self):
        rows = [
            make_candidate(id="external", provider="external", adapter="http.api",
                           cost="paid", requires_auth=True, auth_verified=True, risk="external"),
            make_candidate(id="local"),
        ]
        result = select(rows, {"file.inspect"}, "no_paid")
        self.assertEqual(result.selected.id, "local")
        self.assertEqual(result.rejected[0]["reason"], "paid_or_unknown_cost")

    def test_unknown_cost_is_not_treated_as_free(self):
        rows = [make_candidate(cost="unknown")]
        result = select(rows, {"file.inspect"}, "no_paid")
        self.assertIsNone(result.selected)

    def test_declared_is_not_healthy(self):
        rows = [make_candidate(availability="declared")]
        result = select(rows, {"file.inspect"}, require_verified_health=True)
        self.assertIsNone(result.selected)
        self.assertEqual(result.rejected[0]["reason"], "health_not_verified")

    def test_requires_all_capabilities(self):
        rows = [make_candidate()]
        result = select(rows, {"file.inspect", "video.generate"})
        self.assertIsNone(result.selected)
        self.assertEqual(result.rejected[0]["reason"], "missing_capabilities")

    def test_external_can_be_blocked(self):
        rows = [make_candidate(provider="external", risk="low")]
        result = select(rows, {"file.inspect"}, allow_external=False)
        self.assertIsNone(result.selected)
        self.assertEqual(result.rejected[0]["reason"], "external_execution_blocked")

    def test_unverified_auth_is_rejected(self):
        rows = [make_candidate(requires_auth=True, auth_verified=False)]
        result = select(rows, {"file.inspect"})
        self.assertIsNone(result.selected)
        self.assertEqual(result.rejected[0]["reason"], "authentication_not_verified")

    def test_empty_requirements_rejected(self):
        with self.assertRaisesRegex(ValueError, "At least one"):
            select([make_candidate()], set())


class DestructiveRiskTests(unittest.TestCase):
    def test_destructive_candidate_is_rejected_by_default(self):
        dangerous = make_candidate(
            id="dangerous", provider="external", adapter="http.execute",
            capabilities=["repository.write"], availability="healthy",
            cost="free", risk="destructive",
        )
        result = select([dangerous], {"repository.write"})
        self.assertIsNone(result.selected)
        self.assertEqual(result.rejected[0]["reason"], "destructive_action_blocked")

    def test_destructive_candidate_can_be_selected_only_with_explicit_opt_in(self):
        dangerous = make_candidate(
            id="dangerous", provider="external", adapter="http.execute",
            capabilities=["repository.write"], availability="healthy",
            cost="free", risk="destructive",
        )
        result = select([dangerous], {"repository.write"}, allow_destructive=True)
        self.assertEqual(result.selected.id, "dangerous")


if __name__ == "__main__":
    unittest.main()
