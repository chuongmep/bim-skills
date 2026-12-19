---
name: presentation-deck
description: "Plans and builds PowerPoint presentations (.pptx) on an organisation's own template - status and progress reports, proposals and pitches, recommendations for a decision, training and reviews - starting from the company or client template and brand guide, with one message per slide, consistent layouts, charts and tables that read at a glance, accessibility, and a template and visual check before handover. Use when the user asks for slides, a deck, a presentation or a PowerPoint, especially for a company, client, board or tender. Not for Word documents (document-writer), a diagram on its own (diagrams) or translating a deck (translation-glossary)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; deck_render.py also needs LibreOffice and poppler."
---

# Presentation deck

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## Step 0: template gate

If the deck is for an organisation, a client or a tender, it must look like that
organisation's decks. **Ask in one message** (full list in
[assets/brand-intake.md](assets/brand-intake.md)):

1. The PowerPoint template (`.potx`/`.pptx`), or a recent approved deck.
2. The brand guide, if the template does not cover it: colours, fonts, logo rules,
   footer and confidentiality marking.
3. Audience and purpose: who is in the room and what decision or reaction you want.
4. Length (slides or minutes), language, date and presenter.

| Answer | Do this |
|---|---|
| Template given | Use only its layouts. No restyling, recolouring or font changes |
| Brand guide only | Build a clean deck using only the guide's colours and fonts. Say so in the handover |
| Nothing, and the user confirms | Use a neutral, simple design. Write "not on organisation template" in the handover |
| Personal draft | Skip the gate, but ask once whether a template exists |

Never invent logos or brand colours, and never download logos. Use only files the user
supplies.

## Step 1: inspect the template

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/presentation-deck/scripts/template_inspect.py template.potx                 # size, theme fonts/colours, layouts, placeholders
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/presentation-deck/scripts/template_inspect.py template.potx --convert base.pptx
```

Map every planned slide to a layout name and placeholder indices.

## Step 2: storyline first

Decide first: a deck **to present** (few words, the speaker carries it; the 6-line rule
below applies) or a deck **to read** (sent by email, full sentences, more text per
slide). Do not try to make one deck do both: write speaker notes or a short document
instead.

Write the outline and confirm it before building. Each slide carries **one message**,
written as a sentence title ("Costs fell 12% after the supplier change"), not a topic
("Costs").

| Deck | Outline |
|---|---|
| Status / progress | Status at a glance · progress against plan · key metrics and trend · risks and issues · decisions needed · next steps |
| Recommendation | The question · recommendation (up front) · options compared · evidence · risks · the ask |
| Proposal / pitch | Their need · our approach · why us (team, proof) · plan and cost · next step |
| Training | Goal · concepts, one per slide · worked example · practice · summary and references |
| Review / retrospective | Goals versus results · what worked · what did not · actions with owners |

## Step 3: build

Create or edit the file with Anthropic's **pptx** skill
(`/plugin install document-skills@anthropic-agent-skills` after
`/plugin marketplace add anthropics/skills`). Give it the converted template, the layout
map and the approved outline.

Without that skill, use python-pptx on `base.pptx`: add slides from
`prs.slide_layouts[i]`, fill placeholders by `placeholder_format.idx`, and delete the
template's sample slides.

Content rules:

* **Charts:** one message per chart, stated in the title. Units and date go in the title
  or subtitle. Keep colours consistent for the same category across the whole deck.
* **Tables:** up to about 6 rows × 5 columns. Move full data to an appendix or a
  handout.
* **Images:** keep the same style and crop, and add a source caption. Do not show
  personal or confidential data.
* **Text:** about 6 lines or fewer per slide. The detail goes in the speaker notes,
  together with the source of every number.
* **Accessibility:** a unique title on every slide (also on slides where it is hidden),
  alt text on every picture and chart (or marked decorative), reading order checked in
  the Selection Pane, text contrast at least 4.5:1 (WCAG 2.2; the rules are in
  `document-writer`).
* **Visuals python-pptx cannot make:** SmartArt and many chart types. Build those in
  PowerPoint, or as images from the `diagrams` skill.

## Step 4: check and hand over

1. Run the check (exit 1 = findings):

   ```bash
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/presentation-deck/scripts/template_inspect.py check deck.pptx --template template.potx
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/presentation-deck/scripts/template_inspect.py check deck.pptx --template template.potx --external
   ```

   It reports layouts not in the template, a different slide size, theme fonts that
   differ from the template's, empty placeholders, placeholder text (`[CLIENT NAME]`,
   `TBD`), fonts and RGB colours outside the theme, sample slides left over, missing and
   duplicate slide titles, pictures and charts without alt text, and text that probably
   overflows; text in tables counts. Use `--external` before the deck leaves the company:
   it adds what the recipient of the file can read, namely hidden slides, speaker notes,
   comments and personal metadata (`--allow-metadata` skips the metadata).

2. Render every slide and look at each one, for overflow, overlaps and substituted fonts:

   ```bash
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/presentation-deck/scripts/deck_render.py deck.pptx --out render/   # LibreOffice + poppler
   ```

   `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/presentation-deck/scripts/deck_render.py` writes the PDF, one PNG per slide and `contact-sheet.png`
   (numbered with the deck's slide numbers), and lists fonts that the PDF did not embed or
   that the deck does not name (`Carlito` for Calibri): probably substitutes. LibreOffice
   leaves hidden slides out, so the PNG numbers can differ from the slide numbers; the
   script warns. Check that the logo and footer come from the master.
3. Check that the numbers match their sources, and that dates and names are right.
4. If the template fonts are not standard on the presenter's machine, embed them
   (PowerPoint: Options, Save, "Embed fonts in the file") or send a PDF as well.
   Compress pictures; decks of a few tens of MB bounce from many mail servers.
5. Hand over the file path, the template used, and the open points to confirm.

## Pitfalls

* python-pptx cannot open a `.potx`; run `--convert` first and build on `base.pptx`.
* Text boxes added on top of a layout instead of its placeholders escape the theme fonts
  and the layout grid; fill placeholders by `placeholder_format.idx`.
* LibreOffice substitutes fonts that are not installed, so overflow in the rendered
  images may differ from PowerPoint; install the template fonts or confirm in PowerPoint.
* Charts pasted as pictures cannot be updated or checked; use native charts with their
  data.
* A logo or footer placed on each slide instead of coming from the master drifts in
  position and size.

## Limits

* python-pptx does not render, cannot create SmartArt, supports only part of the chart
  types, and cannot open `.ppt` or `.potx` directly.
* The overflow check is an estimate: it uses the inherited font size, average character
  widths (double for East Asian characters), line spacing and the stored autofit scale,
  not real glyph metrics. Only a render proves the fit, and PowerPoint's autofit may
  shrink text again when the file is opened.
* The font, colour and placeholder checks read text in shapes and tables, not chart text,
  SmartArt, notes or the master; the colour check sees RGB colours set on text runs, not
  fills or chart series. The data workbook behind a native chart is not checked.
* The font comparison in `deck_render.py` goes by name. It reports a script fallback font
  (for example for East Asian text) as well, and is done for `.pptx` only.
* LibreOffice renders differently from PowerPoint (line breaks, fonts, some effects).
  Confirm doubtful slides in PowerPoint.
