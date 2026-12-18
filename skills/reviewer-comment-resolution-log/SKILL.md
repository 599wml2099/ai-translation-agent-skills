---
name: reviewer-comment-resolution-log
description: >-
  Resolve reviewer or client comments and tracked changes one by one. Use when
  a document comes back with comments, suggestions, or redlines. Verify each
  item against the source and primary references before editing, choose Accept,
  Accept modified, Decline with reason, or Needs info, and return a numbered
  Markdown resolution log with counts.
---

# Reviewer comment resolution log

Handle every comment and every tracked change as its own item. Number them, verify them, decide, then edit. Do not apply a batch of comments because the reviewer was confident.

## When this applies

Use this skill for comments and tracked changes in a document, slide deck, spreadsheet, or a pasted list that quotes the file. "Reviewer" here means whoever wrote the note. Copy the label already stored in the file. Do not add a person's name that is not in the comment.

## Collect, then decide, then edit

Do the steps in this order. Do not edit during collection. A later comment may refer to the wording you would have already changed.

1. Collect every comment and every tracked insertion or deletion. Give each item a number in document order, starting at 1. A tracked change is an item even when it has no comment text.
2. Record the anchor: comment id if there is one, location (page, segment, slide, cell, or cue), the comment text, and the current target span.
3. If a second source (a comment pane and an email) repeats the same anchor, keep one item and quote both wordings when they differ. Do not drop either wording.
4. If the only order you have is the order of a paste, number that paste and say so in the log. Do not pretend it is document order.
5. Verify every item before any edit. Then decide. Then apply only `Accept` and `Accept modified`, in document order, relocating anchors by comment id.
6. If an applied edit sits under a later comment, note that on both rows. Do not drop the later comment.
7. Fill `Status` only after you have checked the file. A decision without an edit is not `applied`.

Do not renumber items after decisions. A late arrival gets the next number.

## Verify before applying

For each item, quote:

- the comment
- the current target span
- the aligned source span

Then check, in this order, and stop at the first place that actually contains the answer:

1. The aligned span in the original source file.
2. The frozen glossary and the frozen style sheet, by exact lookup.
3. A primary reference the comment cites (a standard clause, a datasheet, a textbook), opened, not remembered.

A comment is not evidence for its own claim. "As discussed" is not a source. If the item asserts a fact, follow `../verify-user-feedback/SKILL.md` and put the verdict in the Verification cell.

If the source file or the cited reference cannot be opened, the decision is `Needs info`. Do not guess, and do not apply.

## Decisions

Use exactly one of these four strings:

| Decision | When |
| --- | --- |
| `Accept` | The comment matches the source and the references, and the proposed wording does not break the glossary or the style sheet. |
| `Accept modified` | The issue is real, but the proposed wording contradicts the glossary, the grammar of the target, or the source. The log states the modification. |
| `Decline with reason` | The comment contradicts the source or a primary reference. The Verification cell quotes that evidence. |
| `Needs info` | The comment is ambiguous, the source segment is missing, or the claim has no source you can open. |

Mapping from a fact-check verdict:

- `Confirmed`, and the proposed wording matches the glossary and style → `Accept`
- `Confirmed`, but the proposed wording breaks the glossary, style, or grammar → `Accept modified`
- `Not confirmed` → `Decline with reason`
- The claim cannot be checked → `Needs info`

Never silently apply an unsourced claim. "The English should say X" with no support in the source or a reference is `Needs info` or `Decline with reason`, not `Accept`.

A preference where both wordings match the source is not a factual error. Follow the frozen style sheet. If no style rule covers it, use `Needs info` and do not edit. Do not call a preference a confirmed defect.

Do not update the glossary from a comment inside this skill. A glossary change is a separate decision and needs the same verification.

## Resolution log

Return Markdown in this shape. The header row is fixed.

```text
| # | Location | Comment | Verification | Decision | Change made | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | p.4 / seg 18 | Change 25 N·m to 40 N·m | Not confirmed — source p.4: "Tightening torque: 25 N·m" | Decline with reason | — | not applied |
```

- `Decision` is one of the four strings above.
- `Change made` quotes the before and after for that span, or `applied reviewer wording verbatim`. It is `—` when nothing was edited. An `Accept` row with an empty change is an unfinished log.
- `Status` is `applied`, `not applied`, or `blocked`.
- `applied` means the file now contains the change.
- `not applied` means the decision was `Decline with reason`, or an `Accept` that was not edited.
- `blocked` means `Needs info`, or verification could not be finished.

Keep snippets short. Escape `|` inside cells. Do not paste a personal path or a person's name that was not already in the comment.

End the log with counts. These numbers must add up:

```text
Total: N
Accept: a
Accept modified: b
Decline with reason: c
Needs info: d
applied: x
not applied: y
blocked: z
```

`a + b + c + d = N` and `x + y + z = N`. If they do not, the log is incomplete. Do not ship it.

## Where to read comments

- DOCX: `word/comments.xml` plus `w:commentRangeStart` / `w:commentRangeEnd`, and `w:ins` / `w:del` for tracked changes. Match on the comment id.
- PPTX: comment parts under `ppt/comments/`.
- SRT or a CAT export: one item per note, in file order.
- A scanned handwritten note is not readable by this skill. Ask for an export. Do not send the page to a cloud OCR service.

## 中文规则

审校意见和修订痕迹逐条处理。先编号并核对，再决定，最后才改文件。

- 决定只能是 `Accept`、`Accept modified`、`Decline with reason`、`Needs info` 四者之一。
- 没有原文或一级资料支持的说法，不能默默采纳。评论本身不是证据。
- 核对顺序：对齐后的原文、冻结的词表和风格、评论点名的标准或数据表。打不开就标 `Needs info`，不要猜。
- 两种译法都忠实于原文时，按冻结的风格执行；没有风格条款就标 `Needs info`，不要把偏好写成事实错误。
- 不要在本技能里用一条评论改词表。
- 日志表头固定为 `# | Location | Comment | Verification | Decision | Change made | Status`。文末给出各类计数，并且两类计数都等于总条数。

## Related

- Factual claims use `../verify-user-feedback/SKILL.md`.
- After accepted edits, re-run `../deterministic-translation-checks/SKILL.md` on the touched segments.
