"""Audit a pair of checkpoint traces against a total energy cap in joules."""
import argparse
import json
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
def _number(value, label):
    if type(value) not in (int, float, str):
        raise ValueError(f"{label} must be a finite nonnegative number")
    try:
        d = Decimal(str(value))
        if not d.is_finite() or d < 0 or abs(d.adjusted()) > 100 or abs(d.as_tuple().exponent) > 200:
            raise ValueError
        x = Fraction(d)
    except (ValueError, InvalidOperation, OverflowError):
        raise ValueError(f"invalid {label}") from None
    return x
def audit(data):
    """Select by measured spending alone, then report losses and coverage."""
    names = data["methods"]
    if not isinstance(names, list) or len(names) != 2 or not all(isinstance(v, str) and v.strip() for v in names) or names[0] == names[1]:
        raise ValueError("supply two distinct method names")
    cap = _number(data["cap_j"], "cap_j")
    if cap <= 0 or not isinstance(data["rows"], list) or not data["rows"]:
        raise ValueError("need a positive cap and at least one checkpoint")
    pairs, over = {}, []
    for r in data["rows"]:
        method, seed = r["method"], r["seed"]
        if method not in names or type(seed) is not int:
            raise ValueError("unexpected method or noninteger seed")
        train, setup, loss = (_number(r[k], k) for k in ("train_j", "setup_j", "loss_bpb"))
        total = train + setup
        trace = pairs.setdefault(seed, {n: {} for n in names})[method]
        if total in trace:
            raise ValueError(f"ambiguous total for {method}, seed {seed}")
        trace[total] = loss
        if total > cap:
            over.append({"seed": seed, "method": method, "total_j": float(total),
                         "excess_j": float(total - cap)})
    def compare(traces, costs):
        delta = traces[names[0]][costs[0]] - traces[names[1]][costs[1]]
        return {"total_j": list(map(float, costs)),
                "loss_bpb": [float(traces[n][t]) for n, t in zip(names, costs)],
                "first_minus_second_bpb": float(delta)}
    details = []
    for seed, traces in sorted(pairs.items()):
        available = [{x for x in traces[n] if x <= cap} for n in names]
        common = available[0] & available[1]
        latest = compare(traces, [max(s) for s in available]) if all(available) else None
        matched = compare(traces, [max(common)] * 2) if common else None
        equal = bool(latest) and max(available[0]) == max(available[1])
        details.append({"seed": seed, "latest_under_cap": latest, "latest_spend_equal": equal,
                        "highest_equal_spend": matched,
                        "missing_under_cap": [n for n, s in zip(names, available) if not s]})
    paired = sum(d["latest_under_cap"] is not None for d in details)
    matched = sum(d["highest_equal_spend"] is not None for d in details)
    return {"ok": not over and all(d["latest_spend_equal"] for d in details),
            "methods": names, "cap_j": float(cap),
            "seeds": len(details), "paired_under_cap": paired, "paired_equal_spend": matched,
            "over_cap": over, "comparisons": details}
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--strict", action="store_true", help="exit 1 on an audit finding")
    args = parser.parse_args()
    try:
        data = json.loads(args.file.read_text(encoding="utf-8-sig"), parse_float=str)
        result = audit(data)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(f"invalid input: {exc}")
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(args.strict and not result["ok"])
if __name__ == "__main__":
    raise SystemExit(main())
