---
name: drawing-text-placement
description: >-
  Localize text on vector PDF engineering drawings (Chinese and English
  schematics) with PyMuPDF, without heavy OCR. Use when drawing labels, title
  blocks, stamps, or dense port names must be replaced in place. Covers font
  checks, masked placement, vertical text, reusable title-block templates,
  per-port labels, and dual text-plus-visual verification before delivery.
---

# Drawing text placement

Replace text on a vector PDF engineering drawing with PyMuPDF (`import fitz`, package `pymupdf`). Do this on a copy. Do not run a heavy OCR pass, and do not send the drawing to a cloud OCR or a hosted converter.

The source PDF stays read-only. Write `draft-<name>.pdf` until both checks in the last section pass. Only then write the delivery PDF.

## When this applies

Use this skill for Chinese and English schematic labels, title blocks, stamps, and dense connector or port names that already live in a PDF. A project font file is required for CJK. Pass it as a project-relative path such as `fonts/NotoSansCJK-Regular.otf`. If that file is missing, stop. Do not pick a font from a home directory and do not silently substitute another face.

## 1. Real text or vector strokes

Run Poppler on the local file:

```bash
pdffonts drawing.pdf
```

Then read the page with `page.get_text("dict")` and `page.get_text("rawdict")`.

- Fonts listed, and the label you need is in a span with a bbox: it is real text. Edit that bbox.
- No fonts, or the title block has fonts while the callouts are absent from `get_text`: those callouts are vector strokes (outlined paths). You cannot replace them by editing a text object.
- For strokes, do not OCR the sheet. Cover the ink with a mask whose rectangle you measured on the grid crop, then write new text on top. If you cannot see the ink bounds, stop and ask for the rectangle or for a CAD export.
- If `pdffonts` is not installed, the text-versus-stroke check is `not run`. Do not assume the page is outlined, and do not assume it is live text.

Mixed pages are normal. Classify each label. Do not choose one method for the whole sheet.

## 2. High-DPI grid crop

Plan on a throwaway copy. The grid never goes into the delivery PDF.

`clip` is a `fitz.Rect` in PDF points (1 point = 1/72 inch). `dpi` of 300 is enough for a title block; use a higher value only for a small crop. Convert a pixel you read on the crop back with `pdf = clip_origin + pixel / zoom`, where `zoom = dpi / 72`.

```python
def render_planning_crop(doc, page_index, clip, dpi, grid_step_pt, planning_pdf):
    import fitz

    zoom = dpi / 72.0
    plan = fitz.open()
    plan.insert_pdf(doc, from_page=page_index, to_page=page_index)
    overlay = plan[0]
    x = clip.x0
    while x <= clip.x1:
        overlay.draw_line(
            fitz.Point(x, clip.y0),
            fitz.Point(x, clip.y1),
            color=(1, 0, 0),
            width=0.2,
        )
        x += grid_step_pt
    y = clip.y0
    while y <= clip.y1:
        overlay.draw_line(
            fitz.Point(clip.x0, y),
            fitz.Point(clip.x1, y),
            color=(1, 0, 0),
            width=0.2,
        )
        y += grid_step_pt
    overlay.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip, alpha=False).save(
        planning_pdf.with_suffix(".png").as_posix()
    )
    plan.save(planning_pdf.as_posix())
    plan.close()
    return zoom
```

A 10 mm grid step is `10 * 72 / 25.4` points. Keep the planning PDF and PNG under `tmp/` or `work/`. Do not deliver them.

Use the crop to see leaders, hatching, and neighboring labels before you paint anything.

## 3. Mask text without eating line art

Record every bbox you will touch before the first write.

Prefer a white (or page-background) fill on the glyph boxes from `rawdict`, expanded by about 0.5 to 1.5 points. Do not paint one rectangle across a leader, a centerline, or hatching. Split the mask, or paint each glyph box, so the stroke stays visible.

```python
def mask_rect(page, rect):
    page.draw_rect(rect, color=None, fill=(1, 1, 1), width=0, overlay=True)
```

`page.add_redact_annot` plus `apply_redactions` can delete text and can also delete vectors that intersect the rectangle. Call it only with the installed constants that mean: remove text, do not remove images, do not remove line art. Print those constants from the installed `fitz` before relying on the names. If the line-art constant is missing, do not call `apply_redactions`. Use glyph-box fills only.

Do not delete a content stream by hand. Do not redact the whole page.

## 4. Place text, then shrink, then rotate

Try placement on a scratch copy of the page (`fitz.open()` then `insert_pdf` of that page). Apply it to the delivery copy only after the scratch page shows the full string.

```python
def textbox_result(page, rect, text, fontname, fontfile, fontsize):
    """Insert once. A negative return means the string did not fit.

    A short box may still receive a partial string. Discard that scratch page
    and retry. Read the text back even when the return is not negative.
    """
    import fitz

    page.insert_font(fontname=fontname, fontfile=fontfile)
    return page.insert_textbox(
        rect,
        text,
        fontname=fontname,
        fontsize=fontsize,
        align=fitz.TEXT_ALIGN_LEFT,
        color=(0, 0, 0),
    )
```

Start from the original span size. Step down by 0.5 point. Stop at 5 point. Below that the drawing is not readable: flag the label and do not deliver that page. Widen the rectangle only into blank space you can see on the crop. A second line is allowed only when the drawing's own style already uses two lines for that class of label.

Vertical text follows the extracted line, not a habit:

- `dir` near `(1, 0)` and horizontal writing: a text box.
- One span with `dir` near `(0, 1)` or `(0, -1)`: `insert_text(..., rotate=90)` or `rotate=270`. After placement, the new text's extracted `dir` must match the original within tolerance. If it does not, the rotation is wrong. Fix it before delivery.
- Several one-character spans stacked on the same x: place character by character. Do not rotate that stack into one Latin baseline.

```python
def place_vertical_chars(page, origin_x, origin_y, text, fontname, fontsize, step):
    for index, char in enumerate(text):
        page.insert_text(
            (origin_x, origin_y - index * step),
            char,
            fontname=fontname,
            fontsize=fontsize,
            rotate=0,
        )
```

`step` comes from the original character pitch. Do not invent a tighter pitch to make a long translation fit.

## 5. Title-block and stamp templates

Measure a repeated title block once. Save a project-local JSON template and reuse it on later sheets of the same form. Do not re-guess rectangles on every sheet. On each new sheet, still check that the rectangle lands on the field (a text probe of the neighboring label, or one visual check of the crop).

```json
{
  "form_id": "generic-a3-landscape",
  "page_size_pt": [1190.55, 841.89],
  "fields": [
    {
      "id": "title",
      "rect": [980.0, 760.0, 1160.0, 790.0],
      "writing_mode": "horizontal",
      "font_size": 10,
      "align": "left",
      "max_chars": 40,
      "translate": true
    }
  ]
}
```

Stamp values (drawn, checked, date, revision, drawing number) are data. Copy them. Translate a label only when the glossary marks that field `translate: true`. Do not translate a drawing number or a standard designator.

## 6. Dense port labels, one by one

Connector pins, ports, and balloons are placed per recorded bbox. Never replace a short string across the page. `IN`, `OUT`, `A`, `B`, and `1` also occur in the title block, in `M12`, and in `1.5 mm`. A content-stream search-replace is forbidden.

Build the full plan before any write. Sort by position so a mask cannot hide a neighbor you have not recorded. Identical source strings in different places stay as separate items even when the target text is the same.

```python
def placement_plan(labels):
    ids = [item["id"] for item in labels]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate label id")
    return sorted(labels, key=lambda item: (item["bbox"][1], item["bbox"][0], item["id"]))
```

Each item has `id`, `bbox`, `source`, and `target`. Apply one item, then confirm the other items' extracted text is still the original, then apply the next.

## 7. Two checks, both required

A clean text extract with a damaged line is not a pass. A clean picture with a missing string is not a pass.

Text:

- Every planned target string is found by `get_text` on that page.
- Words whose boxes do not intersect an edited rectangle (expanded by about 1 point) are the same multiset before and after. Compare the extractor to itself on both files.

```python
def words_outside(page, edit_rects, pad=1.0):
    import fitz

    boxes = []
    for rect in edit_rects:
        box = fitz.Rect(rect)
        box.x0 -= pad
        box.y0 -= pad
        box.x1 += pad
        box.y1 += pad
        boxes.append(box)
    kept = []
    for word in page.get_text("words"):
        rect = fitz.Rect(word[:4])
        if any(rect.intersects(box) for box in boxes):
            continue
        kept.append(word[4])
    return kept
```

Pixels:

- Render before and after with the same matrix and clip.
- Build a side-by-side image for the edited crop.
- Count pixels that differ outside the edited rectangles. A difference inside an edited rectangle is expected. A difference outside means a line was eaten or a neighbor moved.

```python
def stack_side_by_side(before, after, out_png, gap=12):
    import fitz

    width = before.width + gap + after.width
    height = max(before.height, after.height)
    doc = fitz.open()
    page = doc.new_page(width=width, height=height)
    page.insert_image(fitz.Rect(0, 0, before.width, before.height), pixmap=before)
    left = before.width + gap
    page.insert_image(
        fitz.Rect(left, 0, left + after.width, after.height),
        pixmap=after,
    )
    page.get_pixmap(alpha=False).save(out_png)
    doc.close()


def diff_pixels_outside(before_samples, after_samples, width, height, channels, edit_rects, tolerance):
    if len(before_samples) != len(after_samples):
        raise ValueError("pixmap size mismatch")
    if len(before_samples) != width * height * channels:
        raise ValueError("sample length does not match width, height, and channels")
    changed = 0
    for y in range(height):
        for x in range(width):
            inside = False
            for x0, y0, x1, y1 in edit_rects:
                if x0 <= x < x1 and y0 <= y < y1:
                    inside = True
                    break
            if inside:
                continue
            offset = (y * width + x) * channels
            for channel in range(channels):
                if abs(before_samples[offset + channel] - after_samples[offset + channel]) > tolerance:
                    changed += 1
                    break
    return changed
```

Run the pixel count on the crop, not on a full sheet at 600 DPI. Tolerance is small (antialiasing at the rectangle edge). Report the count. Zero outside the edit rectangles is the bar. Do not say "looks fine" instead of the count.

## Stop, do not deliver

Stop when any of these are true:

- `pdffonts` was not run and the label is not in `get_text`
- the font file was not provided
- text still overflows at 5 point
- the pixel count outside the edit rectangles is above tolerance
- a planned string is missing from the extract
- any label was written by a page-wide string replace
- only one of the two checks was run

Write a placement record: page, field id, old text, new text, rectangle, font size, overflow yes or no, text-check result, pixel-count result.

## 中文规则

工程图 PDF 用 PyMuPDF 在副本上改字，不做整页 OCR，也不要把图纸传到外部识别服务。

- 先用 `pdffonts` 区分真文字和转曲笔画。转曲的标注没有文本框，只能按网格裁图量到的范围遮住再写新字。看不清范围就停，不要猜。
- 网格高分辨率裁图只用于定位，不放进交付文件。
- 遮罩用字形小框或避开引线的分块白底。不要整页涂白，也不要让涂改框压断引线、中心线或剖面线。没有“保留线框”的 redaction 参数时，不要用 redaction。
- 文字放不下就按 0.5 pt 缩小，下限 5 pt。再小就停。垂直字要跟原文字方向一致：单行旋转和逐字竖排不是同一种东西，放完用提取到的 `dir` 核对。
- 标题栏和签章量一次，存成模板复用。图号、标准号是数据，不是翻译。只有模板标明 `translate: true` 的栏位才翻译。
- 接口、针脚、端口按每个框单独放。禁止整页替换 `IN`、`OUT`、`A`、`1` 这种短字符串，禁止直接改内容流做全文替换。
- 交付前两件事都要做：改框以外的提取文字与原来一致，且计划中的新字符串都在；改框以外的像素差分为 0（允许抗锯齿容差）。只过一项不能交付。

## Related

- Glossary and number checks on the new strings: `../deterministic-translation-checks/SKILL.md`
- A request to "just use this wording" on a label: `../verify-user-feedback/SKILL.md`
