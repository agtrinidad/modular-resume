# Design direction

**Design read:** a quiet desk tool for people doing careful, slightly stressful work. The page being edited is the subject; the interface stays out of its way.

**Dials:** ENERGY 1, RHYTHM 2, MOTION 1.

## Color
Six colors chosen by the product owner, defined only in `frontend/src/design/tokens.css`. Components use the semantic names (`--bg`, `--panel`, `--text`, `--text-2`, `--accent`, `--edge`, `--line`, `--action-bg`), never hex values.

| Color | Hex | Role in dark mode | Contrast on background / surface |
|---|---|---|---|
| Deep Obsidian Brown | `#14110F` | Background, text on terracotta | |
| Warm Charcoal | `#1E1A17` | Elevated surface | |
| Smoked Umber | `#2E2824` | Dividers, selected fill | 1.3 / 1.2 |
| Warm Alabaster | `#F3ECE3` | Primary text | 16.0 / 14.7 |
| Muted Taupe | `#9A8F85` | Secondary text, control borders | 6.0 / 5.5 |
| Soft Terracotta | `#C67B5C` | Main action, links, focus, "Edited here" | 5.7 / 5.3 |

- Text on terracotta is obsidian (5.7). Alabaster on terracotta is 2.8 and is not allowed.
- Umber divides; it is too faint to be the only edge of a control. Inputs and buttons use taupe.
- Terracotta and taupe have the same lightness (1.04). Never use one against the other to carry meaning: add words, weight or an underline.
- Keep terracotta scarce: one filled button per view, plus links, focus and changed states.
- Light mode swaps to obsidian on alabaster (16.0) with umber for secondary text, borders and links (12.4). Taupe and terracotta are under 3:1 there, so they only divide or fill.
- There is no red. Errors and warnings use an icon plus words.
- Opacity on text is not allowed: it lowers contrast invisibly.
- The resume page is white with black ink in both themes, because it is a picture of paper.

**Why dark by default:** requested by the product owner. Light mode must work equally well.

## Type and layout
- Be Vietnam Pro (400, 500, 600, 700) for the whole interface, bundled so the app stays offline. The resume page keeps its template's font: PT Serif is what makes Classic match its reference export.
- Desktop: outline and fields on the left, page in the center, checks on the right. Under 1100px the checks collapse below; under 720px, tabs switch between Edit, Page and Checks.
- Square-ish corners (4px), borders instead of shadows, no gradients, no decorative icons.
- Targets are at least 44px high.

## Words
- Plain verbs that name the result: "Export PDF", "Update everywhere (used in 4)".
- Banned: "Get started", "Learn more", "seamless", "supercharge", "ATS compatible", any total score, any claim about interview chances, em dashes.
- Shared state labels are exactly **Shared** and **Edited here**.
- Empty states say what goes here and offer the action. Errors say what happened and what to do next.

## Interaction
- Whether a degree is finished is the user's statement. The app never works it out, prefers no choice, and says "left before finishing" without comment.
- Anything hidden in one document is named on its entry and again before a copy is made. A line that is out of sight must not be out of mind.
- Every newly changed fact is confirmed once, by name. Hiding is not a change of fact.
- A format shows each setting it would change with its own checkbox. It never moves sections.
- Everything works by keyboard. Dragging always has a button or key alternative.
- No placeholder controls. If a feature is not built, it is not shown.
- Honor `prefers-reduced-motion`. No motion conveys information alone.
