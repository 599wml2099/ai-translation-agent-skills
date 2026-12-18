---
name: verify-user-feedback
description: >-
  Fact-first check whenever a user or reviewer proposes an edit, a correction,
  or a keep/change-to-X instruction. Use before applying that suggestion.
  Extract verifiable claims, check the primary source or authoritative
  reference first, and return Confirmed, Not confirmed, or Partially confirmed
  with evidence. Do not agree without checking.
---

# Verify user feedback

When someone proposes an edit, a correction, or a "keep X" / "change to X" instruction, check the source before you agree and before you edit.

Politeness is not confirmation. "You're right" does not go in the reply until the verdict is written.

## When this applies

Use this skill for feedback from a user, a reviewer, or a note in a file. Trigger wordings include:

- "change to X"
- "keep X"
- "this should be X"
- "you missed X"
- "use the term X"

A confident tone, a repeated request, or "as we discussed" does not skip the check.

## When this does not apply

Do not use this skill as a substitute for a mechanical number or tag check. Run `../deterministic-translation-checks/SKILL.md` for those. Do not use it to place drawing text.

## Extract claims

Split a compound comment into verifiable claims before you judge it.

"Change the torque to 40 N·m and use the term 扭矩" is two claims:

- The source value is 40 N·m.
- The approved term is 扭矩.

Label each claim:

- `source` — what the original file says
- `reference` — what a glossary, style sheet, standard, or datasheet says
- `preference` — a wording choice that does not claim the source differs

## Check this way

For each claim, stop at the first authority that actually contains the answer:

1. The aligned span in the original file: page, segment id, slide, cell, or cue. Quote it. If the user attached the file, cite that file and the location, not a paraphrase from the chat.
2. The project glossary or style sheet, by exact lookup, not from memory.
3. The cited primary reference (standard clause, datasheet, textbook, official documentation). Open it. Quote the line or the clause.

Rules for evidence:

- The reviewer's sentence is not evidence for the reviewer's claim.
- A remembered value is not evidence. If you cannot open the source, the verdict is `Not confirmed` and the evidence is `source file was not available`.
- Cite a URL only when you opened it in this turn. If it does not load, say the link was not available. Do not treat the link title as the quote.
- Do not search the web for a friendlier number and then call that the source.

## Verdicts

Use exactly one of these for each claim:

| Verdict | Meaning |
| --- | --- |
| `Confirmed` | The claim matches the primary source or the cited reference. Evidence quotes the page, segment, or URL and the words. |
| `Not confirmed` | The source or the reference contradicts the claim, or the cited support is not in the document. Evidence quotes what is actually there. |
| `Partially confirmed` | One claim could not be split cleanly, and the evidence covers only part of it. Say which part. |

Prefer splitting so each claim is `Confirmed` or `Not confirmed`. Use `Partially confirmed` only when the wording cannot be split without changing what was asked.

A pure preference ("I like Y more") that does not claim the source says Y:

- Type: `preference`
- Verdict: `Not confirmed` as a factual correction
- Evidence: quote the source showing the current wording is faithful, and quote the style sheet if it locks one wording
- Follow-through: do not change the file unless the frozen style sheet selects that wording

"Keep X" is still a claim. Confirm that X is what the source supports and that the current target is X. If the source contradicts X, the verdict is `Not confirmed`. Do not keep X only because someone said "keep."

## Reply shape

One block per claim:

```text
Claim: The source tightening torque is 40 N·m.
Type: source
Verdict: Not confirmed
Evidence: source p.4 — "Tightening torque: 25 N·m"
Follow-through: do not apply
```

`Follow-through` is `apply`, `do not apply`, or `apply only: …`.

This skill verifies. It does not edit by itself. An edit happens only when the user asked for an edit and the follow-through says `apply` or `apply only`.

## Examples

Change 25 N·m to 40 N·m. The source page says `Tightening torque: 25 N·m`.

```text
Claim: The source value is 40 N·m.
Type: source
Verdict: Not confirmed
Evidence: source p.4 — "Tightening torque: 25 N·m"
Follow-through: do not apply
```

Use 扭矩, and write 25.0. The glossary locks `torque` → `扭矩`. The source digits are `25`.

```text
Claim: The approved term is 扭矩.
Type: reference
Verdict: Confirmed
Evidence: glossary row torque — 扭矩
Follow-through: apply only: the term

Claim: The source digits are 25.0.
Type: source
Verdict: Not confirmed
Evidence: source p.4 — "25 N·m"
Follow-through: do not apply
```

Do not merge those two claims into one `Confirmed`.

## 中文规则

用户或审校说“改成 X”“保留 X”“这里应该是 X”时，先核对，再回答。先同意再去翻原文，不算核对。

- 把一句话拆成可以核对的主张。数字主张和术语主张分开写。
- 核对顺序：原文对应位置、冻结词表或风格、评论点名的标准或数据表。评论本身不是证据。记忆中的数字不是证据。
- 结论只能是 `Confirmed`、`Not confirmed`、`Partially confirmed`。证据要写页码、句段号或链接，并引用原文。打不开的文件或链接，结论是 `Not confirmed`，不要猜。
- 两种说法都忠实于原文时，这是偏好，不是已经证实的错误。没有风格条款就不要改。
- “保留 X”同样要核对。原文不是 X，就不能因为对方说保留而留下 X。
- 本技能只给出结论。只有对方要求修改，并且 Follow-through 写了 `apply` 或 `apply only`，才进入改稿。

## Related

- A full comment log consumes these verdicts: `../reviewer-comment-resolution-log/SKILL.md`.
- Numbers and tags still go through `../deterministic-translation-checks/SKILL.md`.
