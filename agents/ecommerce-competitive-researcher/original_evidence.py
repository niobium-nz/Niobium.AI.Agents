"""Offline prepublication equality check, in addition to input and artifact schemas."""
from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path

JOB_KEYS = ("job_id", "source_country", "target_country", "keyword")


class EvidenceMismatch(ValueError):
    def __init__(self, path):
        super().__init__("original_evidence_mismatch")
        self.path = path


def _strict(data: bytes):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("Duplicate JSON key")
            obj[key] = value
        return obj

    def reject(_):
        raise ValueError("Non-JSON number")

    # Keep exact integer and decimal values. Never compare via binary floats.
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique,
                      parse_float=Decimal, parse_constant=reject)


def _equal(original, actual, path):
    if type(original) is not type(actual):
        raise EvidenceMismatch(path)
    if isinstance(original, dict):
        if original.keys() != actual.keys():
            raise EvidenceMismatch(path)
        for key, value in original.items():
            token = key.replace("~", "~0").replace("/", "~1")
            _equal(value, actual[key], path + "/" + token)
    elif isinstance(original, list):
        if len(original) != len(actual):
            raise EvidenceMismatch(path)
        for index, (left, right) in enumerate(zip(original, actual)):
            _equal(left, right, f"{path}/{index}")
    elif original != actual:
        raise EvidenceMismatch(path)


def verify(original_bytes: bytes, input_sha256: str, candidate_bytes: bytes) -> str:
    """Bind the exact pending bytes to an independently frozen, validated input."""
    if sha256(original_bytes).hexdigest() != input_sha256:
        raise EvidenceMismatch("/input")
    source = _strict(original_bytes)
    candidate = _strict(candidate_bytes)
    if not isinstance(source, dict) or not isinstance(candidate, dict):
        raise EvidenceMismatch("")
    job = source.get("job")
    if not isinstance(job, dict) or set(job) != set(JOB_KEYS):
        raise EvidenceMismatch("/job")
    for key in JOB_KEYS:
        if key not in candidate:
            raise EvidenceMismatch("/job/" + key)
        _equal(job[key], candidate[key], "/job/" + key)
    for key in ("product", "ads"):
        if key not in source or key not in candidate:
            raise EvidenceMismatch("/" + key)
        _equal(source[key], candidate[key], "/" + key)
    return sha256(candidate_bytes).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--input-sha256", required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    args = parser.parse_args()
    try:
        digest = verify(args.input.read_bytes(), args.input_sha256, args.candidate.read_bytes())
    except EvidenceMismatch as error:
        print(json.dumps({"code": str(error), "path": error.path}))
        return 1
    except (OSError, ValueError, InvalidOperation, RecursionError):
        print(json.dumps({"code": "original_evidence_unverifiable"}))
        return 1
    print(json.dumps({"artifact_sha256": digest}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
