"""Offline adapter for ChatGPT Scheduled. Never executes prompts or calls connectors."""
import argparse
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
FIELDS = ("title", "prompt", "schedule", "default_timezone", "timing_mode",
          "thread_mode", "is_enabled")
VARIABLE = re.compile(r"{{([a-z][a-z0-9_]*)}}")
DEPLOYABLE = {"managed", "existing_only"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_schedule(agent):
    """The VEVENT subset used here. Preserve floating, UTC and TZID starts verbatim."""
    zone = agent["default_timezone"]
    ZoneInfo(zone)
    lines = agent["schedule"].split("\n")
    require(len(lines) in (3, 4) and lines[0] == "BEGIN:VEVENT" and lines[-1] == "END:VEVENT",
            "Expected one VEVENT with DTSTART and optional RRULE")
    prefix, _, start = lines[1].partition(":")
    require(prefix in ("DTSTART", "DTSTART;TZID=" + zone), "Unexpected DTSTART zone")
    if agent["policy"] == "archive":
        require(start == "{{private_start}}" and len(lines) == 3, "Expected private one-shot")
        return
    require(re.fullmatch(r"\d{8}T\d{6}Z?", start) and
            (not start.endswith("Z") or prefix == "DTSTART"), "Invalid local or UTC start")
    datetime.strptime(start.removesuffix("Z"), "%Y%m%dT%H%M%S")
    if len(lines) == 3:
        require(agent["policy"] == "continuation" and agent["timing_mode"] != "condition_watch",
                "Expected a recurrence")
        return
    require(lines[2].startswith("RRULE:"), "Expected RRULE")
    parts = lines[2][6:].split(";")
    rule = dict(part.split("=") for part in parts)
    require(len(parts) == len(rule) and rule.get("FREQ") in ("HOURLY", "DAILY", "WEEKLY"),
            "Invalid or duplicate RRULE fields")
    for key, value in rule.items():
        if key == "FREQ":
            continue
        if key == "BYDAY":
            require(re.fullmatch(r"(MO|TU|WE|TH|FR|SA|SU)(,(MO|TU|WE|TH|FR|SA|SU))*", value),
                    "Invalid BYDAY")
        elif key in ("COUNT", "INTERVAL"):
            require(value.isdecimal() and int(value) > 0, "Invalid count or interval")
        else:
            limits = {"BYHOUR": 23, "BYMINUTE": 59, "BYSECOND": 59}
            require(key in limits and value.isdecimal() and int(value) <= limits[key],
                    "Unsupported or invalid recurrence field")


def load_sources(revision=None):
    def read_source(path):
        if revision is None:
            return (ROOT / path).read_text(encoding="utf-8")
        # Only read blobs. Never import or run a script from the candidate merge.
        require(re.fullmatch("[0-9a-f]{40}", revision), "Use a full commit SHA")
        result = subprocess.run(["git", "cat-file", "blob", f"{revision}:agents/scheduled/{path}"],
                                cwd=ROOT, capture_output=True, check=False)
        require(result.returncode == 0, f"Cannot read scheduled source at revision: {path}")
        return result.stdout.decode("utf-8").replace("\r\n", "\n")

    sources = {}
    for item in json.loads(read_source("catalog.json"))["agents"]:
        slug = item["slug"]
        require(re.fullmatch("[a-z][a-z0-9-]*", slug) and slug not in sources, "Bad or duplicate slug")
        prompt = read_source(f"{slug}/AGENT.md")
        item["prompt"] = prompt if item.pop("prompt_final_newline", False) else prompt.removesuffix("\n")
        require(set(item) == {*FIELDS, "policy", "slug"}, "Unexpected or missing source fields")
        require(item["policy"] in DEPLOYABLE | {"continuation", "archive"}, "Unknown policy")
        require(type(item["is_enabled"]) is bool and
                (not item["is_enabled"] or item["policy"] in DEPLOYABLE), "Invalid enabled state")
        require(item["thread_mode"] == "existing_chat" and
                item["timing_mode"] in ("exact_schedule", "flexible_schedule", "condition_watch"),
                "Unsupported thread or timing mode")
        validate_schedule(item)
        for field in ("title", "prompt", "schedule"):
            template = item[field]
            literal = VARIABLE.sub("", template)
            require(template.strip() and "{{" not in literal and "}}" not in literal
                    and "}}{{" not in template, "Malformed or adjacent variables")
        require(set(VARIABLE.findall(item["title"])) <= {"private_title"} and
                not {"private_title", "private_start"}.intersection(VARIABLE.findall(item["prompt"])),
                "Private variables must remain in their original fields")
        sources[slug] = item
    return sources


def capture(template, text, values):
    """Bind slots by literal delimiters, including multiline values. Never evaluate them."""
    prefix, *parts = VARIABLE.split(template)
    require(text.startswith(prefix), "Source prefix differs")
    rest = text[len(prefix):]
    for key, delimiter in zip(parts[::2], parts[1::2]):
        if delimiter:
            value, found, rest = rest.partition(delimiter)
            require(found, "Source delimiter differs")
        else:
            value, rest = rest, ""
        require(values.setdefault(key, value) == value, "Repeated slot differs")
    require(not rest, "Unexpected prompt or schedule suffix")


def render(source, values):
    fields = {key: source[key] for key in FIELDS}
    slots = {key for name in ("title", "prompt", "schedule") for key in VARIABLE.findall(fields[name])}
    require(slots == values.keys(), "Private slot names differ from source")
    for value in values.values():
        require(isinstance(value, str) and value.strip() and "{{" not in value and "}}" not in value,
                "Invalid or unresolved private value")
    for key in ("title", "prompt", "schedule"):
        fields[key] = VARIABLE.sub(lambda match: values[match[1]], fields[key])
    return fields


def index_tasks(snapshot):
    require(snapshot.get("success") is not False and snapshot.get("status") != "ERROR"
            and not snapshot.get("error_code"), "Failed inventory")
    require("cursor" in snapshot and snapshot["cursor"] is None and not snapshot.get("has_more"),
            "Incomplete inventory")
    tasks = snapshot["automations"]
    index = {t["id"]: t for t in tasks}
    require(len(index) == len(tasks) and all(isinstance(key, str) and key for key in index),
            "Missing or duplicate task ID")
    return index


def context(task):
    # An inherited cloud instance can change while its saved configuration stays the same.
    return {**{key: task.get(key) for key in ("conversation_id", "thread_id", "team_id",
                                             "environment_selection", "thread_mode")},
            "environments": [e.get("environmentConfigId") or e.get("computerRef") or e.get("environmentId")
                             for e in task.get("environments") or []]}


def fingerprint(slug, binding, fields):
    # Private consistency check, not an authorization mechanism.
    state = {key: value for key, value in binding.items() if key != "baseline"}
    return hashlib.sha256(json.dumps([slug, state, fields], sort_keys=True).encode()).hexdigest()


def adopt(source, tasks, *, preserve_state=False):
    """One exact match in a complete inventory. A title alone never selects a task."""
    matches = []
    for task in tasks.values():
        values = {}
        try:
            for key in ("title", "schedule", "prompt"):
                capture(source[key], task[key], values)
            fields = render(source, values)
        except ValueError:
            continue
        if preserve_state and source["policy"] in DEPLOYABLE:
            fields["is_enabled"] = task["is_enabled"]
        if type(task["is_enabled"]) is bool and all(task[key] == fields[key] for key in FIELDS):
            matches.append((task, fields, values))
    slug = source["slug"]
    require(len(matches) == 1, f"{slug}: expected exactly one full match")
    task, fields, values = matches[0]
    require(sum(t["title"] == task["title"] for t in tasks.values()) == 1, f"{slug}: duplicate title")
    status = "finished" if source["policy"] == "archive" else "active" if fields["is_enabled"] else "paused"
    require(task["schedule_status"] == status, f"{slug}: unexpected lifecycle")
    identity = context(task)
    require(not identity["team_id"] and (identity["thread_id"] or identity["conversation_id"]),
            f"{slug}: expected an identifiable personal task")
    binding = {"id": task["id"], "context": identity, "policy": source["policy"], "values": values}
    if preserve_state:
        binding["preserve_state"] = True
    binding["baseline"] = fingerprint(slug, binding, fields)
    return binding


def plan_update(source, binding, tasks, *, preserve_state=False):
    # Carry the restriction forward if a later invocation omits the CLI flag.
    preserve_state = preserve_state or binding.get("preserve_state") is True
    slug = source["slug"]
    require(source["policy"] in DEPLOYABLE and source["policy"] == binding["policy"],
            f"{slug}: excluded policy or changed deployment boundary")
    task = tasks.get(binding["id"])
    require(task and context(task) == binding["context"], f"{slug}: task missing or context changed")
    require(type(task["is_enabled"]) is bool and
            task["schedule_status"] == ("active" if task["is_enabled"] else "paused"),
            f"{slug}: unexpected lifecycle")
    desired = render(source, binding["values"])
    if preserve_state:
        desired["is_enabled"] = task["is_enabled"]
    require(not any(t["title"] == desired["title"] and t["id"] != task["id"] for t in tasks.values()),
            f"{slug}: title collision")
    current = {key: task[key] for key in FIELDS}
    if current == desired:
        return {}
    # Allow a manual pause or resume since adoption, but no other baseline drift.
    baselines = [current]
    if preserve_state:
        baselines.append(dict(current, is_enabled=not current["is_enabled"]))
    require(any(fingerprint(slug, binding, b) == binding["baseline"] for b in baselines),
            f"{slug}: live task or private binding changed, reconcile first")
    require(current["thread_mode"] == desired["thread_mode"], "Cannot rebind a conversation")
    changes = {key: value for key, value in desired.items() if current[key] != value}
    if "schedule" in changes:
        changes["default_timezone"] = desired["default_timezone"]
        changes["timing_mode"] = desired["timing_mode"]
    if preserve_state:
        require(changes.keys() <= {"title", "prompt", "schedule", "default_timezone", "timing_mode"},
                "Automatic update contains an unsupported field")
    return {"jawbone_id": task["id"], **changes}


def plan_updates(sources, bindings, tasks, *, preserve_state=False):
    require(bindings and len({b["id"] for b in bindings.values()}) == len(bindings),
            "Expected distinct bound tasks")
    patches = {}
    new_titles = set()
    for slug, binding in bindings.items():
        patch = plan_update(sources[slug], binding, tasks, preserve_state=preserve_state)
        if "title" in patch:
            require(patch["title"] not in new_titles, "Duplicate proposed title")
            new_titles.add(patch["title"])
        if patch:
            patches[slug] = patch
    return patches


def plan_install(source, values, tasks):
    require(source["policy"] == "managed", "Cannot install this policy")
    require(source["is_enabled"], "Create cannot provision a paused task")
    fields = render(source, values)
    require(not any(t["title"] == fields["title"] or t["prompt"] == fields["prompt"]
                    for t in tasks.values()), "Possible existing task, reconcile first")
    del fields["is_enabled"]
    return fields


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_private(path, data):
    require(not path.resolve().is_relative_to(ROOT.parents[1]), "Choose a path outside this repository")
    with open(path, "x", encoding="utf-8", opener=lambda name, flags: os.open(name, flags, 0o600)) as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("check")
    for mode in ("adopt", "plan", "install"):
        cmd = modes.add_parser(mode)
        cmd.add_argument("--live", type=Path, required=True)
        cmd.add_argument("--out", type=Path, required=(mode == "adopt"))
        if mode in ("adopt", "plan"):
            cmd.add_argument("--preserve-state", action="store_true",
                             help="Keep the live enabled/paused state. Required for automatic sync.")
            cmd.add_argument("--source-revision", help="Read source data at a local Git commit SHA")
        if mode == "plan":
            cmd.add_argument("--bindings", type=Path, required=True)
        else:
            cmd.add_argument("--slug", required=(mode == "install"))
        if mode == "install":
            cmd.add_argument("--values", type=Path, required=True)
    args = parser.parse_args()
    sources = load_sources(getattr(args, "source_revision", None))
    if args.mode == "check":
        print(f"{len(sources)} scheduled sources validated")
        return
    tasks = index_tasks(read_json(args.live))
    if args.mode == "adopt":
        names = [args.slug] if args.slug else [s for s in sources if sources[s]["policy"] in DEPLOYABLE]
        data = {name: adopt(sources[name], tasks, preserve_state=args.preserve_state) for name in names}
        require(len({b["id"] for b in data.values()}) == len(data), "Overlapping matches")
        print(f"Matched {len(data)} source(s). Review private values before use.")
    elif args.mode == "plan":
        bindings = read_json(args.bindings)
        data = plan_updates(sources, bindings, tasks, preserve_state=args.preserve_state)
        for slug in bindings:
            changed = sorted(data.get(slug, {}).keys() - {"jawbone_id"})
            print(slug, "update " + ", ".join(changed) if changed else "unchanged")
    else:
        data = plan_install(sources[args.slug], read_json(args.values), tasks)
        print(args.slug, "create active task")
    if args.out:
        save_private(args.out, data)


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, AttributeError):
        raise SystemExit("Missing or invalid source, snapshot or binding. No plan generated.") from None
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from None
