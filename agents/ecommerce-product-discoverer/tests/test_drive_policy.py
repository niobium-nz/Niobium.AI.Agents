"""Unknown provider metadata must not hide real denials or failed persistence."""
import warnings
import unittest
from drive_checks import check_collision, check_folder, check_saved_file
from contract_checks import ROOT, load, validate_result


class DrivePolicyTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(warnings.catch_warnings())
        warnings.simplefilter("error", RuntimeWarning)
        self.folder = {"id": "fixture_folder", "name": "discovery",
                       "mimeType": "application/vnd.google-apps.folder"}
        self.file = {"id": "fixture_file", "name": "job.json", "mimeType": "application/json",
                     "parents": ["fixture_folder"]}

    def test_unknown_flags_are_silent_without_claiming_permission(self):
        for flags in ({}, {"trashed": None, "capabilities": {"canAddChildren": None}},
                      {"trashed": "false", "capabilities": {"canAddChildren": "true"}},
                      {"capabilities": {"canShare": True, "canEdit": True}}):
            with self.subTest(flags=flags):
                self.assertEqual(check_folder(dict(self.folder, **flags), "fixture_folder"),
                                 [])

    def test_explicit_denial_overrides_other_unknown_fields(self):
        for flags in ({"trashed": True}, {"capabilities": {"canAddChildren": False}}):
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                check_folder(dict(self.folder, **flags), "fixture_folder")

    def test_positive_flags_have_no_warning(self):
        self.assertEqual(check_folder(dict(self.folder, trashed=False,
                         capabilities={"canAddChildren": True}), "fixture_folder"), [])

    def test_identity_remains_required(self):
        for field, value in (("id", "other"), ("name", "other"), ("mimeType", "application/vnd.google-apps.shortcut")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_folder(dict(self.folder, **{field: value}), "fixture_folder")
        with self.assertRaises(ValueError):
            check_folder({}, "fixture_folder")

    def test_observed_empty_connector_response_does_not_need_completion_flag(self):
        # Actual all-type connector response shape, without private folder/job IDs.
        reply = {"results": []}
        self.assertEqual(check_collision(reply['results'], reply.get('complete')), ('continue', []))
        self.assertEqual(check_collision([], True), ('continue', []))

    def test_observed_collisions_and_known_incomplete_lookups_still_stop(self):
        for state in (True, None, False):
            self.assertEqual(check_collision(['existing-file'], state), ('stopped', []))
        for matches, state in (([], False), (None, None), ([None], None), ([], 'true')):
            with self.assertRaises(ValueError): check_collision(matches, state)

    def verify(self, metadata=None, raw=b"[]", matches=None, complete=True):
        return check_saved_file(self.file if metadata is None else metadata,
                                "fixture_file", "fixture_folder", "job.json", b"[]", raw,
                                ["fixture_file"] if matches is None else matches, complete)

    def test_missing_trash_flag_does_not_mask_verified_bytes(self):
        self.assertEqual(self.verify(), [])
        self.assertEqual(self.verify(metadata=dict(self.file, trashed=False)), [])
        with self.assertRaises(ValueError):
            self.verify(metadata=dict(self.file, trashed=True))

    def test_bytes_parent_and_known_lookup_failures_remain_mandatory(self):
        for change in ({"raw": None}, {"raw": b"["}, {"raw": "[]"},
                       {"matches": ["other"]}, {"matches": ["fixture_file", "other"]},
                       {"complete": False}, {"metadata": dict(self.file, parents=["other"])}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify(**change)

    def test_verified_new_file_uses_id_and_bytes_when_search_evidence_is_limited(self):
        self.assertEqual(self.verify(complete=None), [])
        self.assertEqual(self.verify(matches=[], complete=None), ['drive_created_file_not_listed'])
        with self.assertRaises(ValueError): self.verify(matches=[], complete=None, raw=b'wrong')

    def test_denied_upload_cannot_report_artifact(self):
        result = load(ROOT / "examples/result.json")
        result.update(status="failed", errors=[{"code": "upload_failed", "message": "Permission denied", "details": {}}])
        from jsonschema import ValidationError
        with self.assertRaises(ValidationError):
            validate_result(result)
        result["artifact"] = None
        result["warnings"] = []
        validate_result(result)

    def test_unknowns_do_not_request_extra_actions_or_warnings(self):
        for path in ("AGENT.md", "references/tool-bindings.md", "references/contracts.md",
                     "adapters/chatgpt-workspace-agent.md", "adapters/claude-cowork.md"):
            text = (ROOT / path).read_text()
            for code in ("drive_metadata_unavailable", "drive_lookup_completeness_unavailable"):
                with self.subTest(path=path, code=code):
                    self.assertNotIn(code, text)
        binding = (ROOT / "references/tool-bindings.md").read_text()
        self.assertIn("`id,name,mimeType`", binding)
        self.assertIn("`id,name,mimeType,parents,size,sha256Checksum,md5Checksum`", binding)
        self.assertIn("trashed = false", binding)
