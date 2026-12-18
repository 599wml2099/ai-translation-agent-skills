---
name: subtitle-ppt-localization-qa
description: >-
  Pre-delivery QA and OOXML repair for course localization: SRT subtitles,
  monolingual PowerPoint, and bilingual Word handouts or exercises. Use before
  packaging a course delivery. PPT formulas and symbols override ASR subtitle
  text. Fixes known Word packaging traps and verifies PPT text, media hashes,
  slide render, and SHA-256 manifests.
---

# Subtitle, PowerPoint, and handout QA

Check a course package before it is called a delivery. The package is an SRT, a monolingual PPTX, and bilingual DOCX handouts or exercises. Work on copies. The source package is read-only.

Do not send the deck, the audio, or the handout to a cloud OCR service or a cloud office converter.

## Source of truth

Use this order when a formula, symbol, number, proper noun, or technical term disagrees:

1. The course PPT: formulas, symbols, notation, and the terms printed on the slide. This overrides ASR subtitle text.
2. The frozen glossary, when it explicitly locks a term. The glossary overrides both the slide wording and the subtitle for that locked term.
3. The subtitle is a timing scaffold and a wording draft. It is not the authority for numbers, formulas, proper nouns, or technical terms.
4. A reviewer comment that disagrees with the slide is a claim. Check it with `../verify-user-feedback/SKILL.md`. The slide, or the textbook the comment actually cites, stands until the claim is confirmed.
5. A spoken aside that never appears on the slide may stay in the subtitle when it matches the audio. Numbers and terms in that aside still follow the slide and the glossary.

Build a `segments.tsv` of the disagreements and run `../deterministic-translation-checks/SKILL.md`. Do not "remember" that the numbers matched.

## What to flag

Flag these. A flag is a question until you verify it, except where a script exit code already means the files differ.

- A number, formula, symbol, or glossary term in the SRT that disagrees with the PPT.
- Cue overlap, zero or negative duration, a broken index, or a timestamp that is not SubRip.
- Reading speed or line length above the threshold printed in the SRT report. The defaults below are starting points, not a house style. A project spec replaces them.
- More lines in a cue than the project allows (default 2).
- Leftover source-language sentences in a monolingual target deck or handout.
- A Word trap below that you can see in the layout, or a media file whose hash changed and is not named in the change log.
- A deliverable whose bytes changed after the SHA-256 manifest was written.

Default SRT thresholds, printed on every run: Latin cues over 17 characters per second or 42 characters on a line; CJK cues (any Han character) over 9 characters per second or 18 characters on a line. The speed count ignores whitespace. A millisecond separator of `.` is a low finding; SubRip uses `,`.

```bash
python3 scripts/srt_checks.py course.srt
```

The script reports. It does not rewrite the SRT. Exit `1` means a high or medium finding. Exit `2` means the file could not be read. Exit `0` can still include a low finding. Read the report.

## What to ignore

Do not "fix" these, and do not fill the report with them:

- ASR fillers (`uh`, `um`) that are already absent, unless the slide prints them.
- A line break that does not change the text, the timing, or push a line over the cap.
- Punctuation width that the frozen style sheet already allows.
- Theme placeholders that are not visible on a delivered slide. Confirm they are invisible before you ignore them.
- A `keepLines` audit count of zero. That is not a defect.
- A zip timestamp that changed inside an entry after `repack`, when the uncompressed XML and media bytes still match and the manifest was hashed after the repack.

## Word OOXML traps

Audit first. Repair on a copy. Re-audit. Then repack.

```bash
python3 scripts/ooxml_delivery.py audit handout.docx
```

The report keys, for `word/document.xml` and for `word/styles.xml` when that part exists:

| Key | What it counts |
| --- | --- |
| `black_square_chars` | `■`, `▪`, and the Wingdings private-use bullets U+F0A7 and U+F0B7 |
| `keepNext` / `keepLines` | those paragraph flags, ignoring an explicit `w:val="0"` or `false` |
| `negative_run_spacing` | `w:rPr/w:spacing` with a negative `w:val` |
| `condensed_run_scale` | `w:rPr/w:w` below 100 |
| `cjk_runs_missing_eastAsia` | a run that contains Han and has no `w:eastAsia` on `w:rFonts` |
| `two_column_sections` | `w:cols` with `w:num="2"` |
| `floating_anchors` | `wp:anchor` |
| `vml_lines` / `vml_polylines` | `v:line` and `v:polyline` |

A non-zero count is a question. It is not, by itself, a visible defect. The audit does not change the file. A zero audit is not a visual proof.

Repairs, each on a copy, each followed by another audit:

1. **Black squares and keep flags.** Check the four causes in order. A literal box character (`black_square_chars`). A symbol font whose bytes were turned into Unicode without the symbol map. Body paragraphs that a CAT export marked `w:keepNext` or `w:keepLines`, especially together with a missing `w:eastAsia` font. A run at size 0. Remove `w:keepNext` or `w:keepLines` only on a body paragraph that shows a square and whose style is not required to stay with the next paragraph. Do not strip those flags from headings or from a "keep with next" style the handout actually uses. Confirm the squares are gone and the headings still keep.
2. **CJK compression.** Negative run spacing and `w:w` under 100 squeeze Han glyphs until strokes overlap. When the layout shows that squeeze:

```bash
python3 scripts/ooxml_delivery.py clear-compression handout.docx -o work/handout-2.docx
```

The command removes those run properties only. It does not remove paragraph `w:spacing w:before` / `w:after`. It does not change `w:w` of 100 or more. If the squeeze lives in `word/styles.xml`, pass `--part word/styles.xml` on a further copy. The part path must stay inside `word/` and must not contain `..`.

3. **Missing `w:eastAsia`.** Han runs need `w:eastAsia` on the run or on the style it uses. A missing face becomes a box. Set the project font by name, for example `Noto Sans CJK SC`. Do not point this at a font file under a home directory.

```bash
python3 scripts/ooxml_delivery.py ensure-east-asia work/handout-2.docx \
  -o work/handout-3.docx --font "Noto Sans CJK SC"
```

Also check PPT runs. DrawingML uses `a:ea`, `a:latin`, and `a:cs`. A Han run with no `a:ea` typeface is the same defect. Fix the slide XML on a copy; do not restyle the whole deck.

4. **Unintended two columns.** `<w:cols w:num="2"/>` makes a newspaper layout. Compare with the source handout:

```bash
python3 scripts/ooxml_delivery.py fix-cols work/handout-3.docx \
  --source source-handout.docx -o work/handout-4.docx
```

If the source document has any two-column section, the command changes nothing. It does not guess which section was intentional. It only rewrites `w:cols`, so a `w:num="2"` on some other element stays. Section properties outside `word/document.xml` are not scanned. If a later file stores them elsewhere, extend the scan; do not assume they are absent.

5. **Floating radical bars.** A short horizontal line over a character (a radical bar, a tone bar, an exercise mark) is often a floating `wp:anchor`, `v:line`, or `v:polyline`. After the paragraph reflows, the bar drifts onto the wrong glyph. Do not auto-nudge it by an EMU offset. Map it to the character it marks, re-anchor that one drawing, and look at the page. If you cannot map the bar to a character, the item is blocked. XML that is well-formed is not a pass. If the bar only duplicates a Unicode radical, keep the character and remove the floating drawing.

6. **Zip entry order.** `[Content_Types].xml` is the first entry in the delivery zip, and `_rels/.rels` is the second. Some Word and LMS readers repair or reject a package when the content-types part comes later. Directory iteration order is not a safe write order. Do not copy the source entry's data-descriptor flag into the new zip.

```bash
python3 scripts/ooxml_delivery.py repack work/handout-4.docx -o delivery/handout.docx
```

`repack` changes entry order only. Other parts stay byte-identical. Run it after the XML repairs, not before, or you will hash the unrepaired file.

## PowerPoint checks

Text, including notes:

```bash
python3 scripts/ooxml_delivery.py ppt-text deck.pptx
```

This prints every `a:t` in `ppt/slides/slideN.xml` and in `ppt/notesSlides/notesSlideN.xml`. A formula stored as an image does not appear. Those images are media, and they must be hashed. Speaker notes are in scope when the part exists. If the project excludes notes, say that in the change log after you have seen the extract. Do not skip the extract.

Media:

```bash
python3 scripts/ooxml_delivery.py media-diff source.pptx target.pptx
```

Exit `1` means a `ppt/media/` file is changed, missing, or extra. An intentional replacement is allowed only when the change log names that file. Anything else stops delivery. Unchanged media is a count, not a license to skip the diff.

Render, locally: convert with LibreOffice in headless mode to PDF, then render pages to images. Check overflow, overlap, text off the slide, and contrast on those images. If LibreOffice is not installed, the render check is `not run`, and you do not deliver. Do not replace it with "the XML is valid."

## SHA-256 manifest

Hash the files you will actually hand over, after the last repack and the last export. Do not hash a temp copy and then edit it.

```bash
python3 scripts/sha256_manifest.py -o delivery/sha256.tsv delivery/handout.docx delivery/deck.pptx delivery/course.srt
```

Columns are `filename`, `bytes`, and `sha256`. Names are project-relative. The script refuses to embed an absolute path. If a file changes after this write, the old manifest is void. Recompute it. Do not claim a file was verified at a hash it no longer has.

The manifest does not include its own row. Keep it next to the files it names.

## 中文规则

课件交付前核对字幕、单语 PPT 和双语 Word 讲义。PPT 上的公式、符号和术语优先于语音识别字幕。冻结词表锁定的术语优先于两者。

- 字幕里的数字、公式、专名以幻灯片为准，再用 `scripts/check_segments.py` 做机械对照，不要凭印象说“数字没问题”。
- 要标出的是：与幻灯片不一致的数字或术语、时间轴重叠或坏时间码、超过本次报告所写阈值的阅读速度和行宽、单语稿里整句残留的源语言、看得见的版式损坏、以及未在变更说明里点名的媒体哈希变化。
- 不要当作问题去改的是：已经删掉的口头语、没有超限的换行、风格表允许的标点、确认看不见的母版占位符，以及 `repack` 之后仅时间戳变化而解压内容不变的压缩包差异。
- Word 黑方块先看是不是字面量方块、符号字体错码、正文被导出成 `w:keepNext` / `w:keepLines`，或缺少 `w:eastAsia`。只删除确实出现方块、且样式并不要求“与下段同页”的正文段落上的 keep 标记。
- 负的 `w:spacing` 和低于 100 的 `w:w` 会把汉字压变形。用 `clear-compression` 只改 run 属性。缺 `w:eastAsia` 时用项目指定的字体名补上，不要写个人目录里的字体路径。
- 源文件不是双栏时，目标里的 `w:cols w:num="2"` 用 `fix-cols` 改回单栏。源文件本身有双栏则不要猜着改。
- 部首横线、注音横线一类浮动 `wp:anchor` / `v:line` / `v:polyline` 不要按旧坐标自动挪。对上那个字再重新锚定，并对着页面看。对不上就标阻塞。
- 交付包里 `[Content_Types].xml` 必须是压缩包的第一个条目。用 `repack`，不要按目录遍历顺序自己重打 zip。
- PPT 要提取幻灯片和备注里的 `a:t`，比对 `ppt/media` 的 SHA-256，并在本机渲染后看是否溢出。LibreOffice 不可用时，渲染检查是 `not run`，不能交付。
- 最后对即将交出的文件做 SHA-256 清单。清单生成后又改过的文件，原清单作废。

## Related

- Number and glossary rows: `../deterministic-translation-checks/SKILL.md`
- A reviewer note on a cue or a slide: `../verify-user-feedback/SKILL.md` and `../reviewer-comment-resolution-log/SKILL.md`
