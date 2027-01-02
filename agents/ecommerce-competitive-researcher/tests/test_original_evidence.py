"""Synthetic provider extensions and URL value regressions. No connected actions."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
from runpy import run_path
import sys
import tempfile
import unittest
from unittest.mock import patch

import reference_model as model


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def url(n):
    host = f"scontent-test-{n % 3}.xx"
    return f"https://{host}.fbcdn.net/image-{n}?a=%2F&_nc_ht={host}&a=1+2#frag"


class OriginalEvidenceTests(unittest.TestCase):
    def setUp(self):
        f = model.load(model.ROOT / "examples/fixtures.json")
        self.source = f["input"]
        self.fixture = f
        template = self.source["ads"][0]
        self.source["ads"] = []
        for n in range(3):
            ad = deepcopy(template)
            ad["ad_archive_id"] = f"fixture-{n}"
            ad["snapshot"].update(
                page_profile_picture_url=url(13*n),
                cards=[dict(original_image_url=url(13*n+2*i+1),
                            resized_image_url=url(13*n+2*i+2)) for i in range(6)])
            self.source["ads"].append(ad)
        self.source["product"]["ad_archive_ids"] = [a["ad_archive_id"] for a in self.source["ads"]]
        model.validate_input(self.source)
        self.raw = encode(self.source)
        self.pin = sha256(self.raw).hexdigest()
        self.candidate = model.artifact(self.source, [f["competition_report"]], f["score"], [],
                                        f["artifact"]["signal_id"])

    def test_exact_query_values_survive_projection_and_publication(self):
        scoring = model.scoring_input(self.source, [self.fixture["competition_report"]])
        for before, after in zip(self.source["ads"], scoring["ads"], strict=True):
            for key in ("cards", "page_profile_picture_url"):
                self.assertEqual(before["snapshot"][key], after["snapshot"][key])
        scoring["ads"][0]["snapshot"]["cards"].clear()
        self.assertEqual(self.raw, encode(self.source))
        data = json.dumps(self.candidate, indent=2, sort_keys=True).replace("/", "\\/").encode()
        self.assertEqual(model.verify_evidence(self.raw, self.pin, data), sha256(data).hexdigest())

    def test_each_of_39_host_expansions_fails_despite_valid_schema(self):
        original = encode(self.candidate)
        self.assertEqual(original.count(b"_nc_ht="), 39)
        for n in range(39):
            with self.subTest(index=n):
                changed = original.replace(url(n).encode(), url(n).replace("&a=1", ".fbcdn.net&a=1").encode())
                self.assertEqual(len(changed), len(original) + 10)
                model.check(json.loads(changed), "artifact")
                with self.assertRaisesRegex(ValueError, "original_evidence_mismatch"):
                    model.verify_evidence(self.raw, self.pin, changed)

    def test_all_original_fields_and_order(self):
        for mutate in (
            lambda c: c.update(keyword="different"),
            lambda c: c["product"]["known_features"].append("changed"),
            lambda c: c["ads"].reverse(),
            lambda c: c["ads"][0]["snapshot"]["cards"].reverse(),
            lambda c: c["ads"][0].pop("provider_extra"),
            lambda c: c["ads"][0].update(added=False),
            lambda c: c["ads"][0].update(is_active=1),
            lambda c: c["ads"][0]["provider_extra"].update(observed_count=9007199254740992),
        ):
            pending = deepcopy(self.candidate)
            mutate(pending)
            with self.assertRaisesRegex(ValueError, "original_evidence_mismatch"):
                model.verify_evidence(self.raw, self.pin, encode(pending))
        changed = self.raw.replace(b".xx&", b".xx.fbcdn.net&")
        with self.assertRaisesRegex(ValueError, "original_evidence_mismatch"):
            model.verify_evidence(changed, self.pin, encode(self.candidate).replace(b".xx&", b".xx.fbcdn.net&"))

    def test_invalid_json_and_precision(self):
        candidate = encode(self.candidate)
        for raw in (b'{"ads":null,' + candidate[1:], candidate.replace(b'true', b'NaN'), candidate[:-4]):
            with self.assertRaises(ValueError):
                model.verify_evidence(self.raw, self.pin, raw)
        source = self.raw.replace(b'9007199254740993', b'1.00000000000000001')
        rounded = candidate.replace(b'9007199254740993', b'1.00000000000000002')
        with self.assertRaisesRegex(ValueError, "original_evidence_mismatch"):
            model.verify_evidence(source, sha256(source).hexdigest(), rounded)

    def test_guard_precedes_writes_and_releases_only_owned_claims(self):
        assemble = model.artifact

        def corrupted(*args):
            result = assemble(*args)
            result["ads"][0]["snapshot"]["page_profile_picture_url"] = "changed"
            return result
        f = self.fixture
        history = {"elsewhere": "processed"}
        for override in (False, True):
            with self.subTest(override=override), patch.object(model, "artifact", corrupted):
                result, saved, claims, events = model.run_mock(
                    dict(self.source, override_duplicate_check=override), f["normalization"],
                    [(0, f["competition_report"])], f["score"], history)
                self.assertEqual(result["errors"][-1]["code"], "original_evidence_mismatch")
                self.assertEqual(result["errors"][-1]["details"]["path"], "/ads/0/snapshot/page_profile_picture_url")
                self.assertEqual(result["status"], "failed")
                self.assertFalse(result["published"] or result["registry_updated"])
                self.assertIsNone(saved)
                self.assertFalse({"prepare_publication", "publish", "write_records"} & set(events))
                self.assertEqual("release_claim" in events, not override)
                self.assertEqual(history, claims)

    def test_deployed_cli_rejects_mismatch_without_echoing_url(self):
        with tempfile.TemporaryDirectory() as d:
            src, dest = Path(d) / "input.json", Path(d) / "candidate.json"
            src.write_bytes(self.raw)
            script = str(model.ROOT / "original_evidence.py")
            args = [script, "--input", str(src), "--input-sha256", self.pin, "--candidate", str(dest)]

            def run():
                with patch.object(sys, "argv", args), redirect_stdout(StringIO()) as log:
                    status = run_path(script)["main"]()
                    return status, json.loads(log.getvalue())

            dest.write_bytes(encode(self.candidate))
            self.assertEqual(run(), (0, {"artifact_sha256": sha256(dest.read_bytes()).hexdigest()}))
            dest.write_bytes(dest.read_bytes().replace(b".xx&", b".xx.fbcdn.net&"))
            self.assertEqual(run(), (1, {"code": "original_evidence_mismatch",
                                         "path": "/ads/0/snapshot/page_profile_picture_url"}))
