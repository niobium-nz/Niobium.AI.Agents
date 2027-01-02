"""Pure Drive policy examples for offline tests; no connector or production runner.

Adapters map their actual response fields to these Drive-v3 names. Missing optional
flags remain unknown. Unreported lookup completeness differs from a known partial
listing. Identity, correctly scoped searches and complete bytes remain mandatory.
"""
from __future__ import annotations
from metadata_policy import lookup_completeness, optional_metadata


def check_collision(exact_matches, listing_complete):
    """An observed collision stops even when enumeration is incomplete."""
    if not isinstance(exact_matches, list) or any(not isinstance(x, str) or not x for x in exact_matches):
        raise ValueError('Malformed exact-name results')
    if exact_matches:
        return 'stopped', []
    return 'continue', lookup_completeness(listing_complete, warn_unknown=False)


def check_folder(metadata, folder_id):
    if (not folder_id or folder_id == "root" or metadata.get("id") != folder_id
            or metadata.get("name") != "discovery"
            or metadata.get("mimeType") != "application/vnd.google-apps.folder"):
        raise ValueError("Folder identity mismatch")
    optional_metadata(metadata, require_add=True, warn_unknown=False)
    return []


def check_saved_file(metadata, file_id, folder_id, filename, expected_bytes,
                     actual_bytes, exact_matches, listing_complete):
    if (not file_id or metadata.get("id") != file_id or metadata.get("name") != filename
            or metadata.get("mimeType") != "application/json"
            or metadata.get("parents") != [folder_id]):
        raise ValueError("Artifact identity mismatch")
    optional_metadata(metadata, warn_unknown=False)
    if (not isinstance(expected_bytes, bytes) or not isinstance(actual_bytes, bytes)
            or actual_bytes != expected_bytes):
        raise ValueError("Unverified complete bytes")
    if not isinstance(exact_matches, list) or exact_matches not in ([], [file_id]):
        raise ValueError("Conflicting or malformed exact-name results")
    lookup_completeness(listing_complete, warn_unknown=False)
    return [] if exact_matches else ['drive_created_file_not_listed']
