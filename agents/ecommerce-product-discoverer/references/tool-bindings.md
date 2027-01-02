# Host capability bindings

Inspect the actual connected schemas at deployment and runtime. Logical names
in agent.yaml are not callable tools or a universal MCP schema. Missing semantics
must fail preflight, before paid search. Do not invent connector actions.

## ScrapeCreators

The authoring-session action was v1_facebook_adLibrary_search_ads, provider route
/v1/facebook/adLibrary/search/ads. Host prefixes may differ. The inspected schema
accepts query, sort_by, search_type, ad_type, country, status, media_type,
end_date and cursor. Use AGENT.md's eight page-one fields and only add a cursor
for permitted pagination. Do not use the unrelated Meta Ads account connector.

The provider defines request `start_date` and `end_date` as the lower and upper
bounds for **impressions**. A lower bound can include new launches and miss older
ads. Use only `end_date` set to the frozen local cutoff in YYYY-MM-DD form. Check
for this argument before spending. Preserve it on every page. Keep ACTIVE and
exact-phrase matching. Neither the provider's boundary timezone nor age enforcement
is guaranteed. Verify `is_active` and the actual returned `start_date` and
`start_date_string` under the independent gate. Ignore the record's `end_date`
for this decision. Count actual searchResults items, even when the provider's
summary differs. Three attempts is a ceiling, with no retry or pricing guarantee.

[ScrapeCreators keyword search](https://docs.scrapecreators.com/v1/facebook/adlibrary/search/ads/)

## Google Drive

Example bindings exposed during authoring; verify their full semantics per host:

| Capability | Example action | Requirements |
| --- | --- | --- |
| Metadata | get_file_metadata | ID-based name and MIME, plus parent and checksum for saved files |
| Exact child lookup | search | Exact parent/name, all MIME types, no viewed-only restriction; follow exposed pagination |
| Raw upload | upload_file | File bytes, explicit parent, exact filename, application/json |
| Complete readback | fetch raw-file mode | Full bytes, not a bounded text excerpt |

Example Drive-v3 filter:

```text
'<configured_folder_id>' in parents and name = '<job_id>.json' and trashed = false
```

For the current Google Drive MCP use `id,name,mimeType` on the configured
folder. For the uploaded file request `id,name,mimeType,parents,size,sha256Checksum,md5Checksum`.
Map returned aliases such as title, mime_type, parent_ids and sha256_checksum.
Compare every supplied checksum and size with the upload bytes. A mismatch
fails verification. If no usable checksum is available, compare all bytes.

This binding omits `trashed` and `capabilities.canAddChildren`. Do not request
those fields, run separate capability or completeness checks, probe-write, or
warn about missing, null or nonboolean optional values. Apply this in setup,
preflight, pre-upload, verification and reconciliation. If any supported response
explicitly shows trash or add denial, stop. Never infer permission from canShare,
canEdit or ownership. Report any actual upload failure without retrying it.

Keep the server-side non-trashed search filter when supported. A broader complete
lookup that includes trashed children is safe but conservative: any exact-name
match still blocks a new write. Never drop a match because its trash flag is absent.
The exception for optional metadata does not permit known incomplete collision searches,
missing parent/identity, unreadable content or unverified uploads.

Escape query literals using connector rules; do not interpolate ad-controlled
values. The inspected search wrapper exposes special_filter_query_str. Use an
empty keyword query, best_effort_fetch false and require_viewed_by_user false.
Do not impose a document/image/folder type filter; any same-named child blocks a
write. Follow actual opaque page tokens. Missing completeness information is
different from a known incomplete result; use the policy below.

### Exact-name search evidence

The connected all-type search was observed returning `{"results": []}` with no
pagination/completeness fields. Its typed image/document/folder mode exposes
pagination but does not cover all possible colliding file types. Do not switch to
a typed mode, fabricate item_type="all", invent a cursor or demand a complete=true
field. Use the real all-type search with the exact parent/name filter.

- Successful scoped lookup with completeness unreported: use the observed matches
  silently. Do not request additional evidence of completeness.
- An observed pre-upload match: stop without writing, regardless of completeness.
- Follow every actual continuation token, even on an empty page. A repeated,
  rejected or unusable token, an explicit incomplete/truncated result, a transport
  or authorization error, or malformed/missing results is a real failure.
- A documented provider terminal page establishes completion without an invented
  boolean flag. A wrapper omitting that evidence remains unreported, not true or false.

This is a deliberate best-effort lookup policy, not a claim of exhaustive absence
or global uniqueness. It is paired with a fresh UUID filename, create-only upload,
no overwrites or blind retries, and direct verification of the returned file ID
and complete bytes. Apply it at initial lookup, immediately before creation, after
creation and during read-only reconciliation. If a verified newly created file is
not yet returned by search, warn `drive_created_file_not_listed`; an observed other
ID is still a conflict. When an uncertain upload returned no ID, require one observed
matching file and verify it fully; an empty search never permits a second upload.

The inspected upload_file accepts file_uri, parent_folder_id, file_name and
mime_type. Create real local UTF-8 bytes and pass the actual file reference the
host requires. Never put JSON text/base64 in file_uri. Native create_file for
Docs/Sheets/Slides is not a raw JSON writer. Do not substitute a Google Doc.

Before raw readback, inspect metadata and actual fetch schema. Use its raw-file
option and authenticated full-file reference, not best-effort text. Retrieve
only this job's output or the matching file being reconciled after an uncertain
write. Reuse the verification metadata above. Do not make
another metadata call just to seek a checksum that the wrapper omitted.
Do not synthesize unobserved webViewLink values.

Drive names are not unique and lookup-then-upload is not atomic. UUIDs reduce
collision risk but do not create an atomic lock. Reconcile uncertain uploads
read-only without retrying, reservation files or cleanup. No folder creation,
sharing, delete, move or update_file capability is needed. Constrain writes to
the configured discovery folder wherever the host supports enforceable limits.

API references:
https://developers.google.com/workspace/drive/api/reference/rest/v3/files
https://developers.google.com/workspace/drive/api/guides/search-files
https://developers.google.com/workspace/drive/api/guides/manage-uploads

## Utilities and resource access

Require a real clock, IANA timezone conversion, UUIDv4 generation, lossless JSON,
local bytes/equivalent raw upload, and all host-selected skill resources. A real
Draft 2020-12 validator with date/date-time format checks and local reference
resolution is required for JSON Schema checks; JSON parsing is insufficient.
Python is one supported implementation, not a platform requirement. Installation
kits include an offline Python validator with its dependencies for the documented
Linux targets. Another host may supply an equivalent validator and run the same
valid/invalid fixtures. Do not attempt online dependency installation in the host.
`tests/contract_checks.py` is an offline reference, not a production connector
client or replacement for the clustering skill. See `skill-binding.md` for
resource resolution and `validation.md` for evidence levels and setup checks.
