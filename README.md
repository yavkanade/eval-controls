# Evaluation controls

**Irek** · Work in progress · Python 3.11+ · Standard library only

Two small checks for model comparisons. Did both runs score the same bytes? Did they spend the same energy?

| Check | What the supplied example catches |
|---|---|
| [Token boundaries and coverage](#token-boundaries-and-coverage) | A space merges into the first answer token. In another item, three tokens cover three bytes in one run and four in the other. |
| [Energy at a checkpoint](#energy-at-a-checkpoint) | A run labelled 8,000 J costs 8,300 J once its setup is counted. The highest common measurement is at 5,000 J. |

The examples are synthetic. These checks inspect saved records. They make no performance or energy-saving claim about any model.

## Run both examples

From the repository root, run

~~~sh
python token_audit.py examples/tokens.json
python energy_audit.py examples/energy.json
python -m unittest discover -s tests -v
~~~

Each command reads a local file and prints JSON, except the test command. Both fixtures deliberately produce `"ok": false`. Add `--strict` to exit with status 1 on findings. Invalid input exits with status 2. No network, GPU, model weights or API key are needed.

## Token boundaries and coverage

The intended prompt ends with a space. The answer is `42`.

~~~text
Prompt alone      … [=] [ ]
Prompt + answer   … [=] [ 4] [2]
~~~

If scoring starts at the separately tokenized prompt length, it skips the token containing the first digit. The merged token crosses the answer boundary. A prefix mismatch flags the need to check the scoring convention. It cannot determine which convention the task intended.

[The fixture generator](examples/make_tokens.py) uses one raw-byte tokenizer and one with two extra pieces, `" 4"` and `"bc"`. Recreate its inputs with `python examples/make_tokens.py`. Two of three items are flagged. The control passes.

| Item | Finding |
|---|---|
| `boundary` | Only nine IDs are shared between the merged prompt and the start of the joint encoding. |
| `window` | With the same three-token limit, one run scores `abc` and the other scores `abcd`. |
| `control` | Both runs score `xyz` on the same source. |

### Check your own records

[Input example](examples/tokens.json) · [Source](token_audit.py)

~~~python
from token_audit import boundary, span
print(boundary([61, 32], [61, 256, 50]))
print(span(b"!abcde", 1, 4))
~~~

Supply two distinct names in `runs`. For each run and item, record a row with the following fields.

- `run` and `item` identify the run and the common example. Use the same item ID in both runs.
- `prompt_ids` and `full_ids` are the token IDs for the prompt alone and the actual prompt-plus-target window. Use the same tokenizer settings within a run. Remove automatic terminal tokens consistently. IDs are compared within each run only.
- `span` is the result of `span(original_bytes, start, stop)`. Use zero-based byte offsets with an exclusive end. Record the bytes actually scored after truncation, excluding context. For multiple noncontiguous windows, give each window its own matched ID.

The audit compares source digests, lengths, offsets and item coverage. It trusts the reported offsets and cannot reconstruct a loss mask from IDs. A crossing token requires a deliberate boundary policy before assigning bytes to it. A pass leaves context length, normalization, decoding and loss calculation unchecked. Use a byte-level trace if the tokenizer normalizes input.

## Energy at a checkpoint

[Input example](examples/energy.json) · [Source](energy_audit.py)

A checkpoint costs `setup_j + train_j`. For each seed, the audit compares two ways of choosing a checkpoint. It never uses the loss to select a point.

| Seed | Last measurement within 8,000 J, probe / direct | Highest equal spend | Probe minus direct at equal spend |
|---|---|---|---|
| 1 | 5,000 / 8,000 J | 5,000 J | +0.05 bits/byte |
| 2 | 7,900 / 8,000 J | No shared point | Unavailable |

On seed 1 the probe reaches 2.30 bits/byte at 8,300 J. Comparing it to 2.40 at 8,000 J would favor the probe. At the common 5,000 J checkpoint the losses are 2.50 and 2.45. The comparison at exactly 8,000 J remains unknown.

### Check your own records

Provide a positive `cap_j`, two distinct `methods` in comparison order, and a list of `rows`. Each row holds a method, integer seed, cumulative training joules, setup joules allocated to that run and held-out loss in bits per byte. Include the setup cost once in each cumulative checkpoint. Use zero if training measurements already include it. Fix how shared setup is allocated before comparing methods. Use the same meter boundary and evaluation data throughout.

`latest_under_cap` selects the largest observed total within the cap for each method. `highest_equal_spend` selects the largest identical recorded total within the cap. Missing comparisons are `null`. The sign is first method minus second, so a negative difference means lower loss for the first method. JSON decimal values are compared exactly before rendering the results as numbers.

Strict mode flags any supplied overrun, missing side or unequal latest spend. An older equal checkpoint can coexist with a flag. Duplicate totals for a method and seed are rejected. Seeds absent from both runs cannot be detected. Meter uncertainty, interpolation, whole-system energy and uncertainty in loss estimates are outside the check. Identical logged totals do not establish identical physical energy.

## Related checks

If the questions and scoring windows agree, [Benchmark Key Audit](https://github.com/yavkanade/benchmark-key-audit) checks whether the answer key changed. If a correction changes model selection, [Reselect Audit](https://github.com/yavkanade/reselect-audit) replays selection on held-out items.

AI was heavily used in the development of these tools, examples and tests. [MIT license](LICENSE).
