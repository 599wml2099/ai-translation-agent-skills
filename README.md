# AI translation agent skills

Portable, model-agnostic [Agent Skills](https://agentskills.io) for technical translation and localization QA. Each skill is a `SKILL.md` file with YAML frontmatter (`name`, `description`) and a procedure an agent can follow.

The collection covers four jobs that show up on real delivery days:

- mechanical, source-to-target checks that a script can decide
- parallel localization of independent batches that still share one glossary
- in-place text on vector PDF engineering drawings
- fact-first review: comments, course files, and “change this to X” notes

The skills tell an agent how to check and how to edit a **local copy**. They do not call a translation API, and they do not upload client text.

## 中文概览

这是一套可移植、与具体模型无关的 AI Agent Skills（`SKILL.md`），用于技术翻译和本地化验收：确定性对照检查、共享词表的并行批次、工程图文字落位，以及先核对事实再改稿。复制到任何能读取 `SKILL.md` 的 agent，或放进项目的 `skills/` 目录即可。技能只规定本机流程，不把客户原文发到外部服务。

| 技能 | 用途 |
| --- | --- |
| `deterministic-translation-checks` | 用脚本核对句段、数字、术语、标签和长度 |
| `parallel-batch-with-shared-glossary` | 独立大批次拆开翻译，合并时再查术语和数字 |
| `reviewer-comment-resolution-log` | 逐条处理审校意见和修订，并写出决议日志 |
| `drawing-text-placement` | 用 PyMuPDF 在矢量工程图上落位中英文 |
| `subtitle-ppt-localization-qa` | 课件字幕、PPT、Word 讲义的交付前检查和 OOXML 修复 |
| `verify-user-feedback` | 对“改成 X / 保留 X”先查原文，再给结论 |

## Skills

| Skill | Trigger / use case | Language | Path |
| --- | --- | --- | --- |
| `deterministic-translation-checks` | Scripted checks between source and target: counts, numbers, units, glossary, tags, whitespace, length, alignment | English, with 中文规则 | `skills/deterministic-translation-checks/SKILL.md` |
| `parallel-batch-with-shared-glossary` | Split a large independent batch across workers, then merge for terminology and number consistency | English, with 中文规则 | `skills/parallel-batch-with-shared-glossary/SKILL.md` |
| `reviewer-comment-resolution-log` | Resolve comments and tracked changes one by one into a decision log | English, with 中文规则 | `skills/reviewer-comment-resolution-log/SKILL.md` |
| `drawing-text-placement` | Place Chinese or English labels on a vector PDF drawing without heavy OCR | English, with 中文规则 | `skills/drawing-text-placement/SKILL.md` |
| `subtitle-ppt-localization-qa` | Pre-delivery QA for SRT, monolingual PPTX, and bilingual DOCX handouts | English, with 中文规则 | `skills/subtitle-ppt-localization-qa/SKILL.md` |
| `verify-user-feedback` | Verify a proposed edit or “keep / change to X” against the source before agreeing | English, with 中文规则 | `skills/verify-user-feedback/SKILL.md` |

Frontmatter `description` is English so an agent can match a request. The body states the procedure in English and restates the non-negotiable rules in Chinese.

## Install

These files are instructions plus local Python scripts. They do not depend on a vendor SDK.

1. Copy the skill directory you need, or copy all of `skills/`, into the skills folder your agent already reads. Two common layouts are `skills/<skill-name>/SKILL.md` and `.cursor/skills/<skill-name>/SKILL.md`.
2. Keep the directory name identical to `name` in the frontmatter. Do not rename one of them.
3. Ask for the job in plain language, for example “run the deterministic checks”, “resolve these comments into a log”, or “place the drawing labels”. An agent that loads skills by description should pick the matching file. You can also point it at the `SKILL.md` path.
4. From this repository, check that every skill still parses:

```bash
python3 scripts/validate_skills.py && python3 -m unittest discover -s tests -v
```

Reference scripts (Python standard library only):

| Script | Role |
| --- | --- |
| `scripts/validate_skills.py` | Frontmatter and body checks for `skills/*/SKILL.md` |
| `scripts/check_segments.py` | Report-only source/target checks |
| `scripts/srt_checks.py` | Report-only SRT timing, index, and reading-speed checks |
| `scripts/ooxml_delivery.py` | DOCX trap audit, targeted repairs, PPT text, media hashes, zip order |
| `scripts/sha256_manifest.py` | Relative-path SHA-256 manifest for a delivery folder |

Extra local tools, only when you use that skill:

- Drawing placement: Python package `pymupdf` (`import fitz`) and Poppler `pdffonts`.
- Slide render check: a local LibreOffice (`soffice --headless`). If it is missing, that check is not run, and the subtitle skill says not to deliver.

## Safety

- A finding in a check report is a question until someone verifies it.
- Client source, drafts, and delivery files stay on the machine that is doing the job. Do not commit them. `.gitignore` ignores `draft/`, `tmp/`, and `work/` to make that mistake less likely.
- Reports and manifests use project-relative paths. The checkers omit absolute paths and paths that start with `home/` or `Users/` instead of copying them into the report.
- Parallel batches stay in `draft/` and are marked `DRAFT` or `DRAFT-blocked`. They are not a delivery.

## Layout

```text
skills/<skill-name>/SKILL.md
scripts/
tests/
```

## License

MIT. See [LICENSE](LICENSE).
