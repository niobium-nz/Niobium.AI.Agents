"""Automatic sync must leave every start and pause decision with the account owner."""
import unittest
from unittest.mock import patch

from test_sync import fixture, sync


class AutomaticSyncTests(unittest.TestCase):
    def setUp(self):
        self.sources = sync.load_sources()
        self.tasks = {}
        for source in self.sources.values():
            task, _ = fixture(source)
            self.tasks[task["id"]] = task
        self.source = self.sources["review-email"]
        self.task = self.tasks["task-review-email"]

    def test_mixed_states_and_source_changes_then_idempotent_readback(self):
        self.task.update(is_enabled=True, schedule_status="active")
        old = {name: self.sources[name]
               for name in ("review-email", "local-visibility", "review-operations")}
        bindings = {name: sync.adopt(source, self.tasks, preserve_state=True)
                    for name, source in old.items()}
        new = dict(old)
        new["review-email"] = dict(self.source, prompt=self.source["prompt"] + "\nUse bullet points.")
        local = old["local-visibility"]
        schedule = local["schedule"].replace("T200000", "T210000").replace("BYHOUR=20", "BYHOUR=21")
        new["local-visibility"] = dict(local, schedule=schedule, is_enabled=True)
        new["review-operations"] = dict(old["review-operations"], is_enabled=True)

        changes = sync.plan_updates(new, bindings, self.tasks, preserve_state=True)
        self.assertEqual(changes, {
            "review-email": {"jawbone_id": self.task["id"],
                             "prompt": self.task["prompt"] + "\nUse bullet points."},
            "local-visibility": {"jawbone_id": "task-local-visibility", "schedule": schedule,
                                 "timing_mode": local["timing_mode"],
                                 "default_timezone": local["default_timezone"]},
        })
        for patch in changes.values():
            task = self.tasks[patch["jawbone_id"]]
            task.update({k: v for k, v in patch.items() if k != "jawbone_id"})
        self.assertEqual(sync.plan_updates(new, bindings, self.tasks, preserve_state=True), {})

    def test_pause_or_resume_since_adoption_does_not_block_title_update(self):
        for enabled in (True, False):
            with self.subTest(enabled=enabled):
                self.task.update(is_enabled=enabled, schedule_status="active" if enabled else "paused")
                source = dict(self.source, is_enabled=not enabled)
                bound = sync.adopt(source, self.tasks, preserve_state=True)
                self.task.update(is_enabled=not enabled, schedule_status="paused" if enabled else "active")
                edited = dict(source, title="New title", is_enabled=enabled)
                self.assertEqual(sync.plan_update(edited, bound, self.tasks, preserve_state=True),
                                 {"jawbone_id": self.task["id"], "title": "New title"})

    def test_preserving_state_does_not_mask_drift_or_lifecycle_errors(self):
        bound = sync.adopt(self.source, self.tasks, preserve_state=True)
        active = dict(self.task, is_enabled=True, schedule_status="active")
        for changes in ({"conversation_id": "moved"}, {"thread_mode": "new_chat"},
                        {"environment_selection": "none"}, {"prompt": "Manual edit"},
                        {"title": "Renamed"}, {"timing_mode": "condition_watch"},
                        {"schedule_status": "finished"}, {"schedule_status": "paused"}):
            tasks = {active["id"]: dict(active, **changes)}
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                sync.plan_update(self.source, bound, tasks, preserve_state=True)

    def test_automatic_binding_stays_protected_if_flag_omitted(self):
        bound = sync.adopt(self.source, self.tasks, preserve_state=True)
        changed = dict(self.source, is_enabled=True)
        self.assertEqual(sync.plan_update(changed, bound, self.tasks), {})
        self.task.update(is_enabled=True, schedule_status="active")
        self.assertEqual(sync.plan_update(self.source, bound, self.tasks), {})

    def test_cannot_change_private_scope(self):
        source = self.sources["service-recovery"]
        bound = sync.adopt(source, self.tasks, preserve_state=True)
        bound["values"]["verified_locations"] = "Different scope"
        with self.assertRaises(ValueError):
            sync.plan_update(source, bound, self.tasks, preserve_state=True)

    def test_automatic_update_cannot_change_deployment_policy(self):
        source = self.sources["service-recovery"]
        bound = sync.adopt(source, self.tasks, preserve_state=True)
        for policy in ("managed", "unknown"):
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                sync.plan_update(dict(source, policy=policy), bound, self.tasks, preserve_state=True)

    def test_revision_reader_loads_only_data_from_a_full_commit(self):
        sha = "a" * 40

        def read_blob(command, **options):
            self.assertEqual(command[:3], ["git", "cat-file", "blob"])
            prefix = f"{sha}:agents/scheduled/"
            self.assertTrue(command[3].startswith(prefix))
            name = command[3][len(prefix):]
            self.assertTrue(name == "catalog.json" or name.endswith("/AGENT.md"))
            data = (sync.ROOT / name).read_bytes()
            if name == "review-email/AGENT.md":
                data += b"Changed by a merge.\n"
            return sync.subprocess.CompletedProcess(command, 0, stdout=data)

        with patch.object(sync.subprocess, "run", side_effect=read_blob) as run:
            with self.assertRaises(ValueError):
                sync.load_sources("main")
            run.assert_not_called()
            candidate = sync.load_sources(sha)
        self.assertEqual(candidate["review-email"]["prompt"],
                         self.source["prompt"] + "\nChanged by a merge.")
