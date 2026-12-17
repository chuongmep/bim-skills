---
name: presentation-deck
description: "Plans and builds PowerPoint presentations (.pptx) on an organisation's own template - status and progress reports, proposals and pitches, recommendations for a decision, training and reviews - starting from the company or client template and brand guide, with one message per slide, consistent layouts, charts and tables that read at a glance, and a visual check before handover. Use when the user asks for slides, a deck, a presentation or a PowerPoint, especially for a company, client, board or tender. Not for Word documents (document-writer)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Presentation deck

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
uv run scripts/template_inspect.py template.potx                 # size, theme fonts/colours, layouts, placeholders
uv run scripts/template_inspect.py template.potx --convert base.pptx
```

Map every planned slide to a layout name and placeholder indices.

## Step 2: storyline first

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

## Step 4: check and hand over

1. Run the check (exit 1 = findings): layouts not in the template, empty placeholders,
   fonts outside the theme (with `--template`, the template's theme, and a deck theme
   whose fonts differ from it), sample slides left over, and text that probably overflows
   (a rough estimate, so confirm it on the rendered slide).

   ```bash
   uv run scripts/template_inspect.py check deck.pptx --template template.potx
   ```

2. Render every slide to an image and look at each one, for overflow, overlaps and
   substituted fonts (a substituted font means the template font is missing):

   ```bash
   soffice --headless --convert-to pdf deck.pptx        # LibreOffice
   pdftoppm -png -r 80 deck.pdf slide                    # poppler: slide-01.png, ...
   ```

   Check that the logo and footer come from the master.
3. Check that the numbers match their sources, and that dates and names are right.
4. Hand over the file path, the template used, and the open points to confirm.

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

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
