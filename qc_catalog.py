"""Download the official model mappings and retain versioned local snapshots."""

import csv
import hashlib
import io
import json
import os
import re
import tempfile
import unicodedata
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
if os.environ.get("QC_DATA_DIR"):
    DATA = Path(os.environ["QC_DATA_DIR"]).expanduser().resolve()
elif (ROOT / "pyproject.toml").exists():
    DATA = ROOT / "data"
elif os.name == "nt":
    DATA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "QuadCortexUSB"
elif os.sys.platform == "darwin":
    DATA = Path.home() / "Library" / "Application Support" / "QuadCortexUSB"
else:
    DATA = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "quadcortex-usb"
SOURCE_URL = "https://neuraldsp.com/device-list"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_json(path, value):
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class NextDataParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("id") == "__NEXT_DATA__":
            self.active = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.active = False

    def handle_data(self, data):
        if self.active:
            self.parts.append(data)


def parse_official(html):
    parser = NextDataParser()
    parser.feed(html)
    payload = json.loads("".join(parser.parts))
    props = payload["props"]["pageProps"]
    required = {"groups", "neuralCapturesV1List", "neuralCapturesV2List", "notReleased", "deviceList"}
    if not required.issubset(props):
        raise ValueError("Official page structure changed. Cached catalog has been retained.")
    records = []

    def append(entries, kind, category=""):
        for item in entries:
            name = item.get("name") or item.get("deviceName")
            if not name:
                raise ValueError("Official record has no name")
            records.append({
                "kind": kind,
                "category": item.get("deviceCategory") or category,
                "name": name,
                "based_on": item.get("basedOn", ""),
                "added_in_coros": item.get("addedInCorOs", ""),
                "updated_in_coros": item.get("updatedInCorOs", ""),
                "previous_name": item.get("previousName", ""),
                "replaces": item.get("replaces", ""),
                "required_plugin": item.get("requiredPlugin", ""),
                "source_url": SOURCE_URL,
                "plugin_url": item.get("url", ""),
            })

    for group in props["groups"]:
        append(group["list"], "model", group["groupName"])
    append(props["neuralCapturesV1List"], "capture_v1")
    append(props["neuralCapturesV2List"], "capture_v2")
    append(props["deviceList"], "plugin")
    append(props["notReleased"], "unreleased")
    if not props["groups"] or len(records) < 100:
        raise ValueError("Official page returned an incomplete catalog")
    records.sort(key=record_key)
    keys = [record_key(record) for record in records]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate official record identities require parser review")
    return records


def record_key(record):
    return (record["kind"], record["category"], record["name"], record["required_plugin"])


def changes_between(previous, current):
    old = {record_key(record): record for record in previous}
    new = {record_key(record): record for record in current}
    return {
        "added": [new[key] for key in sorted(new.keys() - old.keys())],
        "removed": [old[key] for key in sorted(old.keys() - new.keys())],
        "changed": [{"before": old[key], "after": new[key]}
                    for key in sorted(old.keys() & new.keys()) if old[key] != new[key]],
    }


def export_csv(snapshot):
    stream = io.StringIO(newline="")
    fields = list(snapshot["records"][0])
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    writer.writerows(snapshot["records"])
    atomic_write(DATA / "official-devices.csv", "\ufeff" + stream.getvalue())


def sync_official(offline=False):
    path = DATA / "official-devices.json"
    previous = read_json(path)
    if offline:
        if previous is None:
            bundled = ROOT / "quadcortex" / "data" / "official-devices.json"
            previous = read_json(bundled)
        if previous is None:
            raise RuntimeError("No local catalog. Run sync once with network access.")
        return previous
    request = Request(SOURCE_URL, headers={"User-Agent": "QuadCortexLocalCatalog/1.0"})
    with urlopen(request, timeout=40) as response:
        html = response.read().decode("utf-8")
    records = parse_official(html)
    content_hash = digest(records)
    versions = [r[field] for r in records for field in ("added_in_coros", "updated_in_coros")
                if re.fullmatch(r"\d+\.\d+\.\d+", r[field])]
    snapshot = {
        "schema_version": 1,
        "source_url": SOURCE_URL,
        "checked_at": now(),
        "content_sha256": content_hash,
        "latest_listed_coros": max(versions, key=lambda value: tuple(map(int, value.split(".")))),
        "version_note": "Latest version referenced by a record, not a page version or firmware upgrade instruction.",
        "records": records,
    }
    changed = previous is None or previous["content_sha256"] != content_hash
    if changed:
        difference = changes_between(previous["records"] if previous else [], records)
        snapshot["last_changed_at"] = snapshot["checked_at"]
        history = DATA / "history" / content_hash
        write_json(history / "official-devices.json", snapshot)
        atomic_write(history / "source.html", html)
        write_json(history / "changes.json", difference)
        write_json(DATA / "latest-changes.json", difference)
    else:
        snapshot["last_changed_at"] = previous["last_changed_at"]
    write_json(path, snapshot)
    export_csv(snapshot)
    print(f"Official catalog {'updated' if changed else 'unchanged'} | {len(records)} records | latest listed CorOS {snapshot['latest_listed_coros']}", flush=True)
    return snapshot


def normalize_name(name):
    value = unicodedata.normalize("NFKC", name).casefold()
    value = re.sub(r"\s*\((?:m|st)\)\s*$", "", value)
    return "".join(character for character in value if character.isalnum())


def match_models(models, official):
    index = {}
    for record in official["records"]:
        if record["kind"] not in {"model", "plugin"}:
            continue
        for name in {record["name"], record["previous_name"]} - {""}:
            index.setdefault(normalize_name(name), []).append(record)
    joined = []
    for model in models:
        matches = index.get(normalize_name(model["name"]), [])
        joined.append({
            "model_id": model["id"],
            "name": model["name"],
            "category": model["category"],
            "device_based_on": model["based_on"],
            "is_factory": model["is_factory"],
            "official_matches": matches,
            "match_method": "normalized name or published previous name" if matches else "unmatched",
        })
    return joined


def search_catalog(snapshot, query):
    query = query.casefold()
    return [record for record in snapshot["records"]
            if query in " ".join(str(value) for value in record.values()).casefold()]
