"""Synthetic snapshots only. These tests never call ChatGPT or execute an AGENT.md."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sync


def fixture(source):
    slug = source["slug"]
    variables = {name: f"example {name}" for key in ("title", "prompt", "schedule")
                 for name in sync.VARIABLE.findall(source[key])}
    if "private_title" in variables:
        variables["private_title"] = f"Example {slug}"
    if "private_start" in variables:
        variables["private_start"] = "20250101T090000"
    if "recent_owner_decisions" in variables:
        variables["recent_owner_decisions"] = "Example first line\n\nSecond line with 中文 and a \\."
    task = dict(sync.render(source, variables), id=f"task-{slug}", conversation_id=f"chat-{slug}",
                schedule_status="finished" if source["policy"] == "archive" else "paused",
                environment_selection="inherited", environments=None)
    return task, variables


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.sources = sync.load_sources()
        self.live = {}
        for source in self.sources.values():
            task, _ = fixture(source)
            self.live[task["id"]] = task
        self.agent = self.sources["review-email"]
        self.bound = sync.adopt(self.agent, self.live)
        self.task = self.live[self.bound["id"]]

    def test_all_templates_round_trip_and_only_deployable_jobs_plan(self):
        for slug, source in self.sources.items():
            with self.subTest(slug=slug):
                bound = sync.adopt(source, self.live)
                self.assertEqual(bound["values"], fixture(source)[1])
                if source["policy"] in sync.DEPLOYABLE:
                    self.assertEqual(sync.plan_update(source, bound, self.live), {})
                else:
                    with self.assertRaises(ValueError):
                        sync.plan_update(source, bound, self.live)

    def test_changed_prompt_only_then_idempotent_readback(self):
        changed = dict(self.agent, prompt=self.agent["prompt"] + "\nUse bullet points.")
        patch = sync.plan_update(changed, self.bound, self.live)
        self.assertEqual(patch, {"jawbone_id": self.task["id"],
                                 "prompt": self.task["prompt"] + "\nUse bullet points."})
        self.task["prompt"] = patch["prompt"]
        self.assertEqual(sync.plan_update(changed, self.bound, self.live), {})
        rebound = sync.adopt(changed, self.live)
        self.assertEqual(sync.plan_update(dict(changed, title="New title"), rebound, self.live),
                         {"jawbone_id": self.task["id"], "title": "New title"})

    def test_schedule_patch_preserves_zone_and_mode(self):
        new = self.agent["schedule"].replace("T190000", "T180000").replace("BYHOUR=19", "BYHOUR=18")
        patch = sync.plan_update(dict(self.agent, schedule=new), self.bound, self.live)
        self.assertEqual(patch, {"jawbone_id": self.task["id"], "schedule": new,
                                 "default_timezone": "Pacific/Auckland", "timing_mode": "exact_schedule"})

    def test_no_fallback_on_missing_drift_finished_or_changed_context(self):
        for overrides in (None, {"prompt": "Manual change"}, {"schedule_status": "finished"},
                          {"conversation_id": "different"}, {"environment_selection": "none"},
                          {"is_enabled": True, "schedule_status": "active"}):
            with self.subTest(change=overrides), self.assertRaises(ValueError):
                tasks = {} if overrides is None else {self.task["id"]: dict(self.task, **overrides)}
                sync.plan_update(self.agent, self.bound, tasks)

    def test_changed_private_scope_blocks_public_reply_update(self):
        source = self.sources["service-recovery"]
        binding = sync.adopt(source, self.live)
        binding["values"]["verified_locations"] = "different scope"
        with self.assertRaises(ValueError):
            sync.plan_update(source, binding, self.live)

    def test_ambiguous_adoption_and_mismatched_repeated_slot(self):
        self.live["copy"] = dict(self.task, id="copy", prompt="Different prompt")
        with self.assertRaises(ValueError):
            sync.adopt(self.agent, self.live)
        del self.live["copy"]
        self.task["prompt"] = self.task["prompt"].replace("example gmail_work", "inconsistent", 1)
        with self.assertRaises(ValueError):
            sync.adopt(self.agent, self.live)

    def test_no_duplicate_destination_titles(self):
        names = ["review-email", "creative-lab"]
        bindings = {s: sync.adopt(self.sources[s], self.live) for s in names}
        sources = {s: dict(self.sources[s], title="Same new title") for s in names}
        with self.assertRaises(ValueError):
            sync.plan_updates(sources, bindings, self.live)

    def test_active_install_only_for_new_managed_task(self):
        for source in self.sources.values():
            _, values = fixture(source)
            with self.assertRaises(ValueError):
                sync.plan_install(source, values, {})
            if source["policy"] != "managed":
                with self.assertRaises(ValueError):
                    sync.plan_install(dict(source, is_enabled=True), values, {})
        fresh = dict(self.sources["local-visibility"], is_enabled=True)
        expected, values = fixture(fresh)
        with self.assertRaises(ValueError):
            sync.plan_install(fresh, values, self.live)
        created = sync.plan_install(fresh, values, {})
        self.assertEqual(created, {k: expected[k] for k in sync.FIELDS if k != "is_enabled"})

    def test_reject_partial_or_failed_snapshot(self):
        for extra in ({}, {"cursor": "next"}, {"cursor": None, "status": "ERROR"},
                      {"cursor": None, "success": False}, {"cursor": None, "has_more": True}):
            with self.assertRaises(ValueError):
                sync.index_tasks({"automations": [], **extra})

    def test_reject_invalid_schedules(self):
        for schedule in ("BEGIN:VEVENT\nEND:VEVENT", self.agent["schedule"].replace("BYHOUR=19", "BYHOUR=25"),
                         self.agent["schedule"].replace("T190000", "T240000"),
                         self.agent["schedule"].replace("FREQ=DAILY", "FREQ=DAILY;FREQ=HOURLY")):
            with self.assertRaises(ValueError):
                sync.validate_schedule(dict(self.agent, schedule=schedule))

    def test_cli_private_files_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            live, bindings, changes = (Path(tmp) / name for name in ("live", "bindings", "changes"))
            live.write_text(json.dumps({"automations": list(self.live.values()), "cursor": None}))
            command = [sys.executable, "-B", str(sync.ROOT / "sync.py")]
            subprocess.run([*command, "adopt", "--live", live, "--out", bindings],
                           check=True, capture_output=True)
            self.assertEqual(bindings.stat().st_mode & 0o777, 0o600)
            run = subprocess.run([*command, "plan", "--live", live, "--bindings", bindings,
                                  "--out", changes], check=True, capture_output=True, text=True)
            self.assertEqual(run.stdout.count("unchanged"), 7)
            self.assertNotIn("example gmail", run.stdout)
            self.assertEqual(json.loads(changes.read_text()), {})
            with self.assertRaises(FileExistsError):
                sync.save_private(bindings, {})
            with self.assertRaises(ValueError):
                sync.save_private(sync.ROOT / "unsafe.json", {})
