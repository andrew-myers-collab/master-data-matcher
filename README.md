# master-data-matcher

[![ci](https://github.com/andrew-myers-collab/master-data-matcher/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/master-data-matcher/actions/workflows/ci.yml)

## Problem

Two customer or item lists often describe the same real entities with different spelling, address format, and phone format. An ERP migration or a master data cleanup must find these pairs before it can merge them. This tool normalizes both lists, finds candidate pairs with blocking, scores each pair from 0 to 100, sorts each pair into AUTO match, REVIEW, or NONMATCH, and writes a merge plan with survivorship rules. It can also find duplicates inside one list. It uses only the Python 3 standard library.

## Quick start

```
git clone <this repo>
cd master-data-matcher
python -m master_data_matcher demo
python -m unittest discover -s tests -t .
```

The demo writes all files to `demo_out/`. Other commands:

```
python -m master_data_matcher generate-sample --out samples/customer --seed 11 --kind customer
python -m master_data_matcher match --a samples/customer/customers_a.csv --b samples/customer/customers_b.csv --kind customer --out out
python -m master_data_matcher match --a samples/customer/customers_a.csv --kind customer --out out_dedupe
python -m master_data_matcher resolve --out out --decisions decisions.csv
python -m master_data_matcher evaluate --out out --truth samples/customer/truth.csv
python -m master_data_matcher demo --extended
```

`demo --extended` adds a Canadian sample (seed 21) and runs the Round 1 options below. Plain `demo` is unchanged.

Exit code 0 means OK. Exit code 2 means an input error: a missing file or column, a duplicate id, or a bad option.

## Sample output

From `python -m master_data_matcher demo` (seed 11):

```
== 2. match A to B
mode two-list, kind customer: A=266 rows, B=230 rows
candidates 882, reduction ratio 0.9856, blocks skipped 0
AUTO 81, REVIEW 69, NONMATCH 732, clusters 81
sample AUTO pairs:
  P000001  A-0001 ~ B-0132  score 100.0  PHONE_POSTAL
  P000002  A-0008 ~ B-0201  score 100.0  TAXID_EQUAL
top REVIEW pairs:
  P000082  A-0211 ~ B-0079  score  92.5  PHONE_POSTAL;NAME_GUARD
  P000083  A-0003 ~ B-0097  score  91.4  PHONE_POSTAL
auto precision 1.0000, recall (AUTO+REVIEW) 1.0000, review rate 0.4600

== 3. match A to itself (dedupe)
candidates 441, reduction ratio 0.9875, blocks skipped 0
AUTO 18, REVIEW 0, NONMATCH 423, clusters 14
dedupe groups found 14 of 14, false merges 0
```

## Scoring

Every field is normalized first (accent fold, case fold, `&` to `and`, punctuation removed, abbreviations expanded, legal suffixes such as `Inc` and `LLC` removed, suite numbers removed, phone reduced to 10 digits, ZIP reduced to 5 digits). The raw values stay in the output.

| Component | Weight | Similarity (0 to 1) | Exists when |
|---|---|---|---|
| Name | 0.50 | `0.6 * SequenceMatcher ratio + 0.4 * token Jaccard` | always |
| Address | 0.35 | `0.60 * street + 0.15 * city + 0.25 * postal`, halved when states differ | both street values are set |
| Phone | 0.15 | 1.0 equal, 0.6 same last 7 digits, else 0 | both phones are valid |

`S = 100 * weighted sum / sum of the weights of the existing components`, rounded half up to 1 decimal.

| Rule | Effect |
|---|---|
| FLR1 `PHONE_POSTAL` | phone and ZIP equal: S is at least 75 |
| FLR2 `TAXID_EQUAL` | tax ids equal: S is at least 75 |
| VET1 `TAXID_CONFLICT` | tax ids differ: S is at most 60, never AUTO |
| AUTO | `S >= 92`, name_sim >= 0.85, 2 or more components, no veto |
| REVIEW | `S >= 75` and not AUTO (`NAME_GUARD` or `FEW_COMPONENTS` tells why AUTO failed) |
| NONMATCH | all other pairs; kept in `scored_pairs.csv` when S >= 50 |

Thresholds are options (`--auto`, `--review`). They were not tuned to the sample.

Item lists use a small profile: description similarity (weight 0.50, the `name_sim` column) and manufacturer part number (weight 0.50, the `addr_sim` column; 1.0 when equal, the ratio when it is 0.9 or more, else 0). An item pair with no part number on one side has one component, so it is REVIEW at most.

## Blocking

Scoring every pair is `nA * nB` work. Blocking scores only pairs that share at least one key:

- BLK1: ZIP5 + first 4 characters of the name key
- BLK2: last 7 digits of a valid phone
- BLK3: Soundex of the first name token + state
- Items: first 4 characters of the part number; Soundex of the first description token + unit of measure

A block with more than `--max-block-pairs` pairs (default 5000) is skipped and counted as `blocks_skipped` in `stats.json`. The reduction ratio is `1 - candidates / (nA * nB)`, or `1 - candidates / (n * (n - 1) / 2)` for dedupe. On the sample, blocking keeps 882 of 61,180 pairs (ratio 0.9856) and still finds all 150 true matches.

## Review queue and merge plan

- `scored_pairs.csv`: every candidate with S >= 50; `pair_id` is `P` + row number after sorting by score desc, id_a, id_b.
- `matches.csv`: AUTO pairs. In two-list mode each record is used once; a pair that loses gets `LOST_ASSIGNMENT` and goes to REVIEW.
- `review_queue.csv`: REVIEW pairs, best score first, with reasons.
- `merge_plan.csv`: one row per record in each cluster (`KEEP` for the survivor, `MERGE` for the others). Clusters come from union-find over AUTO pairs only, so no merge chains through a REVIEW pair. The survivor has the most filled fields, then the earliest `created`, then the lowest id. `fields_taken_from_others` lists the empty survivor fields that other members can fill (most common value, ties to the smallest string).
- `stats.json`: counts, reduction ratio, skipped blocks, thresholds, and input paths.

A steward writes `decisions.csv` (`pair_id,decision` with `accept` or `reject`). `resolve` treats each accepted pair as AUTO and rewrites `matches.csv` and `merge_plan.csv`. A pair id that is not in the review queue gives exit code 2. The input files are never written.

## Round 1 options

All four options are off by default. With none of them, the output is byte-identical to earlier versions. A `stats.json` file gets an `options` key only when one of them is used.

| Option | What it does |
|---|---|
| `match --dotted-suffix` | Before tokenizing, each run of two or more single letters that end in a period (`\b(?:[A-Za-z]\.){2,}`) loses its periods. `ACME, L.L.C.` becomes `acme`, and `A.B.C. Supply Inc.` becomes `abc supply`. Side effect: `J.P. Morgan` becomes `jp morgan`. A single `St.` is not joined. |
| `match --blank-city legacy\|exclude` | `legacy` (default) keeps the old rule: two blank cities score 1.0. `exclude` drops the city term when either city is blank and renormalizes: `sim = (0.60 * street + 0.25 * postal) / 0.85`. The state halving rule still applies after that. With both cities filled, both modes agree. |
| `match --allow-shared-ids` | Records are keyed by (list, id), so `X-1` may appear in A and in B. A duplicate id inside one list is still an error (exit 2). `merge_plan.csv` gets a `list` column (`A` or `B`) after `member_id`. The other CSV files keep their columns. `resolve` and `evaluate` read the option from `stats.json`. The option has no effect in dedupe mode. |
| `match --country us\|ca` | `ca` reads the postal code as `A1A 1A1`, upper-case, space removed (6 characters). The key goes in the same field as the ZIP5, so postal similarity (1.0 equal, 0.5 for the same first 3 characters) and blocking work as before. The state field takes the 2-letter province code. A value that does not fit the form gives an empty key. Phones stay 10-digit NANP. |

Worked example for `--blank-city`: street 0.8, postal 1.0, both cities blank. `legacy` gives 0.48 + 0.15 + 0.25 = 0.88. `exclude` gives 0.73 / 0.85 = 0.8588.

From `python -m master_data_matcher demo --extended`:

```
default options: error: ids must be unique across both lists, e.g. K-0001
shared ids + country ca    AUTO  18, REVIEW  12, precision 1.0000, recall 1.0000
+ dotted suffix            AUTO  30, REVIEW   0, precision 1.0000, recall 1.0000
+ blank city exclude       AUTO  29, REVIEW   1, precision 1.0000, recall 1.0000
```

The sample files are in `samples/round1/` (`generate-sample --kind round1 --seed 21`). The `exclude` row shows one pair that `legacy` sent to AUTO because the two blank cities counted as a match.

## Results on the sample

The generator plants 150 true matches in five categories (C1 case and suffix, C2 abbreviations, C3 typos, C4 moved address, C5 new name), 30 hard negatives (H1 tax id conflict, H2 same building, H3 same name in another state), and 14 duplicate groups inside list A.

| Measure | Result | Target |
|---|---|---|
| Auto precision | 1.000 (81 of 81) | >= 0.98 |
| Recall, AUTO + REVIEW | 1.000 (150 of 150) | >= 0.95 |
| Blocking pair completeness | 1.000 | >= 0.98 |
| Hard negatives sent to AUTO | 0 of 30 | 0 |
| Dedupe groups found | 14 of 14, no false merge | 14, none |
| Review rate (REVIEW / (AUTO + REVIEW)) | 0.46 | - |

These numbers are on synthetic data with known noise. Real data will score lower.

## Design notes

- Fixed weights, not learned ones. The three outcomes follow Fellegi and Sunter, "A Theory of Record Linkage", JASA 64(328), 1969; the weights are set by hand.
- `difflib.SequenceMatcher` with `autojunk=False` and `unicodedata` NFKD are from the Python standard library. Soundex is the American Soundex as the U.S. National Archives describes it.
- Output is deterministic: sorted pairs, `\n` line ends, sorted JSON keys. Two runs with the same seed give byte-identical files.

## Limits

- US and Canadian formats only: 5-digit ZIP (or, with `--country ca`, a 6-character postal code), 10-digit NANP phone, 2-letter state or province. `--country` applies to the whole run. No other countries. The Canadian check tests the pattern letter-digit-letter-digit-letter-digit, not the letters that Canada Post reserves, and it does not check that a province code exists.
- No transliteration beyond ASCII folding. No geocoding. No machine learning. No web UI.
- `L.L.C.` with periods splits into single letters and is not removed as a suffix, unless you use `--dotted-suffix` (which also turns `J.P.` into `jp`).
- Two blank city values count as a city match (ratio of two empty strings is 1.0), unless you use `--blank-city exclude`.
- In two-list mode the ids must be unique across both lists, unless you use `--allow-shared-ids`.
- The tool does not write to any system. The merge plan is a proposal for a person to review.

All data is synthetic. Names, streets, cities, tax ids, and part numbers are invented; phone numbers use the fictional 555-01xx range.

## License

MIT. See [LICENSE](LICENSE).
