"""Regression checks on the public sources only. No account access is needed."""
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
POLICIES = {
    "managed": "review-email review-operations local-visibility advertising-health "
               "creative-lab search-terms",
    "existing_only": "service-recovery",
    "continuation": "deployment-recovery project-continuation delivery-continuation",
    "archive": "call-reminder",
}


class ScheduledSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = (ROOT / "catalog.json").read_text(encoding="utf-8")
        cls.entries = json.loads(cls.catalog)["agents"]
        cls.prompts = {p.parent.name: p.read_text(encoding="utf-8")
                       for p in ROOT.glob("*/AGENT.md")}

    def test_inventory_and_deployment_boundaries(self):
        expected = {slug: policy for policy, names in POLICIES.items() for slug in names.split()}
        self.assertCountEqual([a["slug"] for a in self.entries], expected.keys())
        self.assertEqual(set(self.prompts), set(expected))
        for agent in self.entries:
            slug = agent["slug"]
            with self.subTest(slug=slug):
                self.assertEqual(agent["policy"], expected[slug])
                self.assertIs(agent["is_enabled"], False)
                self.assertEqual(agent["thread_mode"], "existing_chat")
                self.assertEqual(agent["default_timezone"], "Pacific/Auckland")
                self.assertTrue(self.prompts[slug].strip())
                if agent["policy"] in {"archive", "continuation"}:
                    self.assertEqual(agent["title"], "{{private_title}}")
                if agent["policy"] == "archive":
                    self.assertIn("{{private_start}}", agent["schedule"])

    def test_recurrence_anchors_and_modes(self):
        schedules = {a["slug"]: a["schedule"] for a in self.entries}
        for agent in self.entries:
            slug = agent["slug"]
            with self.subTest(slug=slug):
                lines = schedules[slug].splitlines()
                self.assertEqual((lines[0], lines[-1]), ("BEGIN:VEVENT", "END:VEVENT"))
                if agent["policy"] == "archive" or slug == "project-continuation":
                    self.assertNotIn("RRULE", schedules[slug])
                else:
                    self.assertTrue(lines[2].startswith("RRULE:"))
                if slug in ("deployment-recovery", "delivery-continuation"):
                    self.assertEqual(agent["timing_mode"], "condition_watch")
                elif slug in ("review-email", "project-continuation", "call-reminder"):
                    self.assertEqual(agent["timing_mode"], "exact_schedule")
                else:
                    self.assertEqual(agent["timing_mode"], "flexible_schedule")
        self.assertIn("DTSTART;TZID=Pacific/Auckland:20261106T200000\n"
                      "RRULE:FREQ=WEEKLY;INTERVAL=2;BYDAY=FR;", schedules["review-operations"])
        self.assertIn("DTSTART;TZID=Pacific/Auckland:20261106T200000\n"
                      "RRULE:FREQ=WEEKLY;BYDAY=FR;BYHOUR=20;", schedules["local-visibility"])
        self.assertIn("DTSTART:{{private_start}}\n", schedules["call-reminder"])
        self.assertIn("DTSTART:20261111T204900Z\nRRULE:FREQ=HOURLY;COUNT=6\n",
                      schedules["deployment-recovery"])

    def test_operating_limits(self):
        limits = {
            "review-email": ("unread", "read-only", "do not reply"),
            "service-recovery": ("{{owner_grant}}", "{{activation_boundary}}", "4 or 5 stars",
                                 "never overwrite", "awaiting approval", "never publish automatically"),
            "review-operations": ("read-only", "five-day exclusion"),
            "local-visibility": ("read-only", "five-day exclusion"),
            "creative-lab": ("read-only and draft-only", "five-day exclusion"),
            "advertising-health": ("read-only and recommendation-only", "seven completed"),
            "search-terms": ("read-only", "do not add/remove keywords or negatives"),
        }
        for slug, instructions in limits.items():
            for instruction in instructions:
                with self.subTest(slug=slug, instruction=instruction):
                    self.assertTrue(instruction in self.prompts[slug].lower())

    def test_no_obvious_account_identifiers(self):
        private = re.compile(
            r"[\w.+-]+@[\w.-]+\.\w+|(?:link_|act_|locations/)\d[\da-f]+|"
            r"\b\d{3}-\d{3}-\d{4}\b|\b\d{10,}\b|[0-9a-f]{32,}|"
            r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I)
        for name, value in {"catalog": self.catalog, **self.prompts}.items():
            self.assertIsNone(private.search(value), f"Check {name} for private identifiers")
