"""Check prompt boundaries and compared byte ranges in saved tokenizer evaluations."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
def _ids(ids, name):
    if isinstance(ids, (str, bytes, dict)):
        raise ValueError(f"{name} must be a sequence of integer IDs")
    ids = list(ids)
    if any(type(t) is not int or t < 0 for t in ids):
        raise ValueError(f"{name} must contain nonnegative integer token IDs")
    return ids
def boundary(prompt_ids, full_ids):
    """Both inputs must use the same tokenizer and special-token policy."""
    prompt = _ids(prompt_ids, "prompt_ids")
    full = _ids(full_ids, "full_ids")
    common = next((i for i, (a, b) in enumerate(zip(prompt, full)) if a != b),
                  min(len(prompt), len(full)))
    if common != len(prompt):
        return {"ok": False, "issue": "prompt_is_not_prefix", "shared_tokens": common}
    if common == len(full):
        return {"ok": False, "issue": "empty_target", "shared_tokens": common}
    return {"ok": True, "target_start_token": common, "target_tokens": len(full) - common}
def span(source, start, stop):
    """Return an identity for the contiguous scored bytes [start, stop)."""
    if not isinstance(source, bytes):
        raise ValueError("pass the original bytes, before tokenization")
    if not (type(start) is int and type(stop) is int and 0 <= start < stop <= len(source)):
        raise ValueError("invalid or empty scored byte range")
    return {"sha256": sha256(source).hexdigest(), "source_bytes": len(source),
            "start": start, "stop": stop}
def _span_key(s):
    if not isinstance(s, dict):
        raise ValueError("span must be an object")
    digest = s["sha256"]
    n, a, b = s["source_bytes"], s["start"], s["stop"]
    if not isinstance(digest, str) or len(digest) != 64 or any(x not in "0123456789abcdef" for x in digest):
        raise ValueError("expected a lowercase SHA-256 digest")
    if not all(type(x) is int for x in (n, a, b)) or not 0 <= a < b <= n:
        raise ValueError("invalid or empty scored byte range")
    return digest, n, a, b
def audit(data):
    """Compare the entire item roster and each target span between two named runs."""
    names = data["runs"]
    if not isinstance(names, list) or len(names) != 2 or not all(isinstance(v, str) and v.strip() for v in names) or names[0] == names[1]:
        raise ValueError("supply two distinct run names")
    if not isinstance(data["rows"], list) or not data["rows"]:
        raise ValueError("no rows to audit")
    items, issues = {}, []
    for row in data["rows"]:
        run, item = row["run"], row["item"]
        if run not in names or not isinstance(item, str) or not item.strip():
            raise ValueError("unexpected run or invalid item ID")
        seen = items.setdefault(item, {})
        if run in seen:
            raise ValueError(f"duplicate row for {run}/{item}")
        seen[run] = _span_key(row["span"])
        result = boundary(row["prompt_ids"], row["full_ids"])
        if not result["ok"]:
            issues.append({"run": run, "item": item, "issue": result["issue"],
                           "shared_tokens": result["shared_tokens"]})
    for item, pair in sorted(items.items()):
        if len(pair) != 2:
            issues.append({"item": item, "issue": "missing_run", "run": next(n for n in names if n not in pair)})
            continue
        a, b = (pair[n] for n in names)
        if a[:2] != b[:2]:
            issues.append({"item": item, "issue": "different_source"})
        elif a[2:] != b[2:]:
            issues.append({"item": item, "issue": "different_target_bytes",
                           "ranges": {n: list(pair[n][2:]) for n in names}})
    return {"ok": not issues, "items": len(items), "flagged_items": len({x["item"] for x in issues}),
            "issues": issues}
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--strict", action="store_true", help="exit 1 on an audit finding")
    args = parser.parse_args()
    try:
        report = audit(json.loads(args.file.read_text(encoding="utf-8-sig")))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(f"invalid input: {exc}")
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return int(args.strict and not report["ok"])
if __name__ == "__main__":
    raise SystemExit(main())
