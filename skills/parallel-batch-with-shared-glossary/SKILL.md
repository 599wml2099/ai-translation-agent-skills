---
name: parallel-batch-with-shared-glossary
description: >-
  Split a large, independent localization batch across parallel workers without
  terminology drift. Use when a job is too big for one context and the files or
  ranges do not depend on each other. Freeze the plan, glossary, and style
  rules before splitting, narrow each worker's context, then run a mandatory
  merge and cross-part consistency pass. Draft only.
---

# Parallel batch with a shared glossary

Split only independent work. Freeze the shared rules before the first worker starts. Merge is mandatory. The output of this skill is a draft.

## When splitting is worth it

Split only when all of these are true:

- The parts do not need each other's sentences. No continued procedure step, no "see the previous section," no title block that is still being measured, no comment thread that refers to another file in the same batch.
- The cut is a file boundary, a worksheet, a heading, or a cue-index range. It is never mid-segment and never inside a tag pair.
- At least two parts remain after that cut.
- One part plus the frozen glossary and style sheet still fits in a worker context, and the whole batch does not. If you cannot keep the frozen glossary in the prompt without dropping source lines, you are already past a single worker.
- The glossary and the style rules are already frozen. If either is still being negotiated, do not split.

Do not split when any of these are true:

- A handful of files still fit in one pass together with the glossary.
- The batch is one drawing set that shares a title-block template you have not finished measuring (`../drawing-text-placement/SKILL.md`).
- The work is a review log. Comments are handled in order, one at a time (`../reviewer-comment-resolution-log/SKILL.md`).
- The only way to divide the file is to break a sentence or a placeholder pair.

## Freeze first

Write these files before assigning any part. Workers read the files. They do not receive a paraphrased glossary in the prompt.

| File | Contents |
| --- | --- |
| `plan.md` | language pair, audience, deliverable format, in-scope files, out-of-scope items, part ids |
| `glossary.tsv` | the contract in `../deterministic-translation-checks/SKILL.md` |
| `style.md` | punctuation width, thousands separators, unit spacing, voice, do-not-translate list, length limits |
| `parts.tsv` | `part_id`, `files_or_range`, `segment_count` |

Record hashes before the split:

```bash
python3 scripts/sha256_manifest.py -o freeze.sha256 plan.md glossary.tsv style.md parts.tsv
```

The manifest stores project-relative names. Do not put an absolute path or a home directory in `plan.md`.

Changing the glossary or the style sheet after this point means you stop the workers, write a new freeze, and start again. A worker does not edit those files.

## Narrow each worker

Each worker receives only:

- `plan.md`, `glossary.tsv`, `style.md`, and the freeze manifest
- the source slice named on its `parts.tsv` row
- the output schema below

Each worker does not receive other slices, other drafts, earlier project chats, or an unfrozen glossary.

Worker instruction, filled with the frozen values:

```text
You are worker {part_id}.
Read only plan.md, glossary.tsv, style.md, and this part's source: {files_or_range}.
The freeze SHA-256 manifest is {paste the manifest rows}. If the files you read do not match, stop.
Write only draft/{part_id}/... and draft/{part_id}/part-report.md.
Do not edit the glossary, the style file, the plan, or another part.
Do not mark anything final, delivered, or approved.
If a term is missing from the glossary, write [[TERM? {source}]] in the target and list it in the part report.
Do not invent a glossary row.
```

`part-report.md` states the segment count, every `[[TERM?]]` marker, and any check that could not be run. It repeats the glossary hash the worker actually read.

Workers write drafts. They do not run the cross-part pass. They cannot see the other parts.

## Mandatory merge

One merger runs after every part has returned. Skipping this pass is a failed job, not a time saving.

1. Check that every `parts.tsv` row has exactly one draft and that the part report's glossary hash matches `freeze.sha256`.
2. Reject a part whose hash differs. Do not "mostly accept" it.
3. Concatenate in `parts.tsv` order into a new folder `draft/merged/`. Do not overwrite the part drafts. They are the audit trail.
4. Build one `segments.tsv` for the merged draft and run `../deterministic-translation-checks/SKILL.md` on it, with the frozen glossary, counts, and style settings (`--punctuation`, `--thousands`, `--target-script`).
5. Terminology: for every glossary source term, the set of target realizations across parts must have size 1. Drift is a defect even when each part was internally consistent.
6. Numbers: the same source snippet must carry the same target numbers and units in every part. Use the merged `number-unit` findings. Do not average them.
7. Style: punctuation width and unit spacing follow `style.md` in every part.
8. `[[TERM?]]` must be zero before the draft can be offered for review. Each remaining marker is a blocked item, not a guess to delete.
9. Write `draft/merged/MERGE-REPORT.md` with the checker report, the hash check, and the counts below.

## Draft-only safety

- Do not overwrite source files.
- Do not copy the merge into a `final/` or `delivery/` path.
- Do not label the result `final`, `delivered`, `approved`, `终稿`, or `交付`.
- The status line in `MERGE-REPORT.md` is exactly one of `DRAFT` or `DRAFT-blocked`.
- `DRAFT-blocked` is required when any high or medium checker finding remains, any `[[TERM?]]` remains, any part hash mismatched, or any part is missing.
- Do not commit client source, drafts, or the glossary of a client job to a public remote. This repository's `.gitignore` ignores `draft/`, `tmp/`, and `work/` so a local trial is less likely to be added by mistake. That ignore file is not a substitute for checking `git status`.

## 中文规则

只有互相独立的文件或完整句段区间才拆开。先冻结计划、词表和风格，再分给并行工作者。

- 工作者只读冻结文件和自己的那一份原文，不读其他部分，也不改词表。
- 词表里没有的术语写成 `[[TERM? 原文]]`，禁止自行补进词表。
- 全部回来之后必须合并，并做跨部分的术语和数字一致性检查。各部分内部一致，不能代替跨部分一致。
- 合并结果只放在 `draft/merged/`。状态只能是 `DRAFT` 或 `DRAFT-blocked`。不要写成终稿或交付。
- 冻结文件的 SHA-256 对不上，就退回该部分，不要“大体采纳”。

## Related

- The merge check is `../deterministic-translation-checks/SKILL.md`.
- A dispute about one merged term is `../verify-user-feedback/SKILL.md`, not a silent glossary edit.
