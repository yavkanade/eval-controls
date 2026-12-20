"""Generate the token fixture using two small, lossless byte tokenizers."""
import json
from hashlib import sha256
def encode(text, merges):
    out = []
    while text:
        for i, piece in enumerate(merges):
            if text.startswith(piece):
                out.append(256 + i)
                text = text[len(piece):]
                break
        else:
            out.append(text[0])
            text = text[1:]
    return out
def rows():
    for name, merges in [("bytes", []), ("merged", [b" 4", b"bc"])]:
        for item, prompt, answer in [("boundary", b"14 + 28 = ", b"42"), ("window", b"!", b"abcde"),
                                     ("control", b"!", b"xyz")]:
            raw = prompt + answer
            ids = encode(raw, merges)
            prefix = encode(prompt, merges)
            stop = len(raw)
            if item == "window":
                ids = ids[:len(prefix)+3]
                stop = sum(1 if i < 256 else len(merges[i-256]) for i in ids)
            yield {"run": name, "item": item, "prompt_ids": prefix, "full_ids": ids,
                   "span": {"sha256": sha256(raw).hexdigest(), "source_bytes": len(raw),
                            "start": len(prompt), "stop": stop}}
if __name__ == "__main__":
    print(json.dumps({"runs": ["bytes", "merged"], "rows": list(rows())}, indent=2))
