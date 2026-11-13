---
name: brand-generation
description: Settle a brand with Codex/Grok image rounds, a rating gallery, board and tokens. Use for "branding", "logo ideas", "brand gallery".
---

# Brand generation

A method that worked in practice (first used for a research-software project, Nov 2026).
The owner picks by looking, not by reading. The agent generates, organises and records.

## Layout (create in the project, e.g. `branding/`)

```
branding/
  project.json          {"project": "Name"}
  directions.json       3 to 6 written directions (id, name, blurb, keywords, palette)
  families.json         optional labels per prompt id
  prompts/brief.txt     the shared brief, sent with every prompt
  prompts/pN.txt        one prompt per round and family
  images/<tool>-pN.png  one file per run, plus a same-name .json sidecar
  rejected/             images the owner or the checks threw out (keep, do not delete)
  index.html            the rating gallery (copy templates/gallery.html)
  gallery-data.js       built by scripts/build_gallery.py
  board.html            brand board, built after the owner has picked
  tokens.css/.json      design tokens
  selections-DATE.md    the owner's exported ratings, verbatim
```

## Steps

1. **Brief first.** Write `prompts/brief.txt`: what the thing is, the one idea behind the name,
   visual ideas to explore, palette direction (with one cool or one warm accent), where it must
   work (light and dark, 32 px favicon), what to avoid (clip art, cliches, country or religion
   specific symbols, copyrighted logos, people), and "no words or letters in the image unless
   asked" (models garble text). See `templates/brief-template.txt`.
2. **Directions.** Write `directions.json` (3 to 6). They are for the owner to rate as ideas, before
   any image exists.
3. **Round 1: wide.** About 8 prompts (`p1..p8`), one family each: logo marks (several concepts per
   image, as a 2x2 grid), a second mark family, a hero banner, a fading/uncertainty or "the idea
   as a picture" concept, wordmarks, a social card (1200x630), a pattern, an icon set.
   Run both tools. Use `scripts/gen_image.sh <codex|grok> branding pN`.
   - Codex: **one run at a time** (parallel gives HTTP 429). About 8 minutes each. Start it in the
     background and move on.
   - Grok: runs fine in parallel with Codex.
   - Always `< /dev/null` (the script does) or Codex hangs waiting on stdin.
4. **Gallery.** Copy `templates/gallery.html` to `branding/index.html`, then run
   `python3 <skill>/scripts/build_gallery.py branding`. Open the page for the owner (it is static,
   works from `file://`). The owner rates each direction and image love / maybe / no, can add
   notes, and exports Markdown or JSON. Ratings live in the owner's browser; the export is the record.
5. **Read the selections.** Save the pasted export verbatim as `selections-DATE.md`. Add a short
   "my reading" section: what the loved items have in common, what to avoid. Do not reinterpret
   a "no".
6. **Round 2: refine.** Prompts `p9+` that push the loved direction (variants of the best mark,
   wordmarks with the owner's notes, culture-neutral heroes, social card colourways). Rebuild the
   gallery, ask for a second export, save as `selections-DATEb.md`.
7. **Brand board.** Build `board.html` from the picks: mark and lockups, palette with names, type,
   hero, a small-size check, light and dark, and any product-specific mock (header, evidence
   legend, social card). Contrast-check the palette (4.5:1 text, 3:1 UI); record the failures.
8. **Tokens.** Write `tokens.json` (master) and `tokens.css` (generated from it): palette,
   roles for light and dark, type stacks, spacing, evidence/state styles. One owner of the tokens
   (the project that builds the site), copies elsewhere carry a pin (commit and sha256).
9. **Hand off.** Write `HANDOFF.md`: what is here, what the owner decided (love / maybe / no),
   what is still open (mark variant, wordmark, vector redraw), and the licence caveat below.
10. **Commit sensibly.** Images are large. Commit the board, prompts, scripts, tokens and the
    chosen images; ask before committing every rejected variant.

## Rules

- **Generated images are concepts, not a logo.** They may not be protectable. Plan a clean vector
  redraw of the chosen mark, and check the name for clashes before trademark use. Say so in the
  gallery note and the handoff.
- **Never delete images.** Move rejects to `rejected/` with a one-line reason in the sidecar
  (`"note"`). Noisy or corrupted output (fading effects often come out as noise) goes there.
- **Never overwrite.** New round, new prompt ids, new files. Keep prompts with the images
  they made; the gallery shows the prompt for each.
- **Sidecar for every image:** tool, prompt id, date, optional title and note.
- **Do not label generated pictures as evidence** where the product is scientific or factual;
  caption them as illustration.
- **Private data stays out** of the brief and prompts (hostnames, customer names), since prompts
  go to outside services.
- **The owner decides.** Offer a recommendation, ask for the pick, record it.

## Gotchas (learned)

- Image models garble text; ask for symbols only, add the real wordmark in code or vector.
- "Fading evidence" or dissolve effects tend to render as noise; ask for a clean crisp fade and
  expect a retry.
- A 2x2 grid of concepts per image gives the owner more to compare than single images; crop the
  winner afterwards for assets.
- Crops of a loved concept make usable interim assets (`assets/`), with a transparent and an
  opaque-background version.
- Run time is long (about 8 min per Codex image): register the jobs with the `progress` tool if
  available, and do other work meanwhile.

## References

- `references/lessons.md`: the prompt families, what the owner rated, and why.
- `templates/gallery.html`, `templates/brief-template.txt`, `scripts/build_gallery.py`, `scripts/gen_image.sh`.
