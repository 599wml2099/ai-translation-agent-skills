---
name: deterministic-translation-checks
description: >-
  Run local, deterministic checks between a source text and its translation:
  segment or row counts, numbers and units, glossary hits and term consistency,
  leftover source characters or tags, whitespace and punctuation, length limits,
  and alignment sanity. Use when a translation must be checked without model
  judgment. Report only. Never send client text to an external service.
---

# Deterministic translation checks

Use a script. Do not decide by model judgment whether a number, unit, tag, glossary term, or row count "looks right."

## When this applies

Use this skill before delivery, after a merge, or any time source and target can be aligned into rows. It covers bilingual tables, XLIFF exports, SRT cues, and plain segments once they are in the TSV contract below.

## When this does not apply

Do not use it to choose wording, resolve a reviewer comment, or place text on a drawing. Those are separate skills. This skill does not rewrite files.

## Rules

1. Report only. Do not "fix" the target while checking. A later edit is a separate, explicit request.
2. Do not send source text, target text, or the glossary to an external service, web page, online spreadsheet, or any API that stores the text off the machine. A hosted model may see these instructions. It must not see the client segments. The human runs the script locally.
3. A finding is a question until a person, or a second run of the same script, verifies it. Do not write "the translation is wrong."
4. If an input for a check is missing, say `not run` and why. `not run` is not a pass.
5. Do not invent glossary rows, unit conversions, or a thousands-separator locale. Percent is not a decimal. `25%` is not `0.25` and not `25`.
6. The `file` column is a project-relative name. Do not write an absolute path, a home directory, or a user name into the report or the TSV.

## Segment table

Build `segments.tsv` locally. Header, tab-separated:

```text
file	location	source	target
```

- One row per aligned segment. `location` is a stable id (row number, trans-unit id, cue index).
- If a source segment has no target, or the reverse, keep the row and leave the other cell empty. Do not drop it.
- `file` is a relative path such as `chapter-02.txt`.

Optional local inputs, same rule for paths:

| File | Header | Check it unlocks |
| --- | --- | --- |
| `counts.tsv` | `file`, `source_count`, `target_count` | `segment-count` |
| `glossary.tsv` | `source`, `target`, `match`, `case`, optional `forbidden` | `glossary-hit` |
| `lengths.tsv` | `file`, `location`, `max_chars` | `length-limit` |
| `allowlist.txt` | one token per line, `#` comments | exceptions for leftover-script |
| `unit-aliases.tsv` | `from`, `to` | extra unit equivalences |

Glossary `match` is `token` (ASCII word boundaries) or `substring`. Use `substring` for terms that contain Han characters. `case` is `sensitive` or `insensitive` (ASCII case only). Put forbidden variants in `forbidden`, separated by `|`. Do not put a single character there unless every occurrence is wrong. Duplicate `source` values are a checker error, not a choice.

Count segments before alignment drops anything. The counts file is how `segment-count` sees a missing row that never made it into the TSV.

## Checks

The reference script emits these `check` ids. Do not rename them.

| Check | What the script compares | Default severity |
| --- | --- | --- |
| `segment-count` | `source_count` against `target_count` for one file | high when they differ |
| `number-unit` | numbers and units in order, after tags are removed | high when the value or unit differs; medium when only spelling or spacing differs |
| `glossary-hit` | each glossary hit in the source must appear as the approved target, and not as a forbidden variant | high |
| `term-consistency` | the same source string, across the whole TSV, must not have two targets | medium |
| `leftover-source` | Han runs in a Latin target, or Latin words of 4+ letters in a Han target | high for Han left in Latin; medium for Latin words left in Han |
| `tag-placeholder` | `{{…}}`, `{…}`, printf conversions, `%%`, and angle-bracket tags, in order | high |
| `whitespace` | leading and trailing spaces or tabs; doubled spaces; a tab added on the target | medium for edges; low for an added double space or tab |
| `punctuation` | `,.;:?!` against `，。；：？！` outside numbers | medium when a mode is set and violated; low for a mixed file when no mode is set |
| `length-limit` | code points of the tag-stripped target against `max_chars` | high when over the limit |
| `alignment` | empty side; target identical to source when the script should have changed; length ratio | high for an empty side; medium for identical prose; low for ratio |
| `portable-path` | absolute paths, or a relative path whose first part is `home` or `Users` | high, and the path is not copied into the report |

Number rules the script actually implements:

- With no `--thousands` value, do not guess whether `.` or `,` is a decimal mark. `1,000` versus `1000`, and `1 000` versus `1000`, are medium. `25` versus `25.0` and `1e-3` versus `0.001` are medium. Anything else that does not fold to the same token is high. `1.234` is not read as one thousand two hundred thirty-four.
- `--thousands comma`, `dot`, or `space` parses only well-formed grouping for that mode. The same value with different spelling is medium. A different value is high. A token that does not fit the mode is high, unless both sides fold to the same text.
- Units are a fixed list (including `mm`, `N·m`, `MPa`, `°C`, `%`, and the other engineering units in the script). Default aliases are only `℃` = `°C`, `µm` / `um` = `μm`, `N⋅m` = `N·m`, and `mm2` = `mm²`. Add further aliases in `unit-aliases.tsv`. Do not convert `mm` to `cm` or `in` to `mm`.
- Measures are masked before the leftover-script scan, so `25 mm` does not look like leftover Latin.

Glossary hits use the longest term first and do not also require a shorter term inside that span. `torque wrench` does not also require the row for `torque`.

Identical source and target is an `alignment` finding only when `--target-script han` and the source is Latin prose, or `--target-script latn` and the source contains Han. A segment that is only a code (`CN12`, `M8x1.25`, a file name) is not that finding.

Length ratio uses code points of tag-stripped text. The default band is `0.15..5.0`, and only when the source length is at least 20. It is low because Chinese and English lengths differ. Say the band in the report. Do not raise it to high.

## Report

Stdout is Markdown. Keep this shape:

```text
## Summary
findings: N (high=… medium=… low=…)
note: a finding is a question until verified. This report does not change files.

## Settings
## Not run
## Findings
| file | location | check | source snippet | target snippet | severity |
```

Snippets are one line, truncated (default 80 code points), with `|` escaped. An empty snippet is `∅`.

Exit codes:

- `0` — no high or medium finding. Low findings can still be present. Read them.
- `1` — at least one high or medium finding. This is not a confirmed defect.
- `2` — the checker failed (missing file, bad header, duplicate glossary source).

## Reference script

From this repository:

```bash
python3 scripts/check_segments.py segments.tsv \
  --glossary glossary.tsv \
  --counts counts.tsv \
  --lengths lengths.tsv \
  --allowlist allowlist.txt \
  --target-script han \
  --punctuation fullwidth \
  --thousands comma
```

`--target-script` is `han`, `latn`, or `any`. `--punctuation` is `fullwidth` or `halfwidth`. Omit a flag when that input does not exist; do not point it at an empty invented file.

The script is the check. Do not re-implement a looser version in the model and call that the result. An extractor for XLIFF, CSV, or SRT may be added locally if it only writes the TSV contract and still feeds this script.

## 中文规则

用本地脚本做机械对照，不用模型判断数字、标签或术语是否“差不多”。

- 只出报告，不在本技能里改稿。
- 不把原文、译文或词表发给外部服务、网页、在线表格，或任何会把正文留在机器之外的接口。托管模型只能看到本说明，不能看到客户句段。句段表在本机运行 `scripts/check_segments.py`。
- 每一条命中都是待核实的问题，不是已确认的错误。报告里的 `note` 必须保留。
- 缺少词表、计数、长度表或文字方向时，对应检查写 `not run` 和原因。`not run` 不是通过。
- 没有明确的千分位规则时，不要把 `1.234` 当成 `1234`，也不要把 `25%` 当成 `0.25` 或 `25`。
- `file` 列只用项目内相对路径。绝对路径，或以 `home/`、`Users/` 开头的路径，只记为 `portable-path`，路径本身不写入报告。
- 表头固定为 `file | location | check | source snippet | target snippet | severity`。严重度只用 `high`、`medium`、`low`。
- 退出码 `0` 表示没有 high/medium；`1` 表示有待核实项；`2` 表示检查器失败。不要把退出码 1 写成“译文已确认有错”。

## Related

- After a parallel merge, run this skill on the merged TSV: `../parallel-batch-with-shared-glossary/SKILL.md`
- A finding that a person disputes is a claim to verify, not a reason to delete the row: `../verify-user-feedback/SKILL.md`
