# Design direction

**Design read:** a quiet desk tool for people doing careful, slightly stressful work. The page being edited is the subject; the interface stays out of its way.

**Dials:** ENERGY 1, RHYTHM 2, MOTION 1.

## Color
Five colors, defined only in `frontend/src/design/tokens.css`. Components use the semantic names (`--bg`, `--panel`, `--text`, `--accent`, `--edge`, `--action-bg`), never hex values.

| Use | Pair | Contrast |
|---|---|---|
| Text on page | cream on navy | 13.4 |
| Text on panels | cream on slate | 9.6 |
| Links, focus, meaningful borders | gold on navy / slate | 8.9 / 6.4 |
| Primary buttons | cream on teal | 5.1 |
| Light mode text / accent | navy / teal on cream | 13.4 / 5.1 |

- Teal on navy (2.6) and slate on navy (1.4) are fills only. Never rely on either for text or the only visible edge of a control: give controls an `--edge` border.
- Gold on teal (3.4) is for large text only.
- There is no red. Errors and warnings use an icon plus words.
- Opacity on text is not allowed: it lowers contrast invisibly.
- The resume page is white with black ink in both themes, because it is a picture of paper.

**Why dark by default:** requested by the product owner. Light mode must work equally well.

## Type and layout
- Public Sans for the interface. The document preview uses its template's own font.
- Desktop: outline and fields on the left, page in the center, checks on the right. Under 1100px the checks collapse below; under 720px, tabs switch between Edit, Page and Checks.
- Square-ish corners (4px), borders instead of shadows, no gradients, no decorative icons.
- Targets are at least 44px high.

## Words
- Plain verbs that name the result: "Export PDF", "Update everywhere (used in 4)".
- Banned: "Get started", "Learn more", "seamless", "supercharge", "ATS compatible", any total score, any claim about interview chances, em dashes.
- Shared state labels are exactly **Shared** and **Edited here**.
- Empty states say what goes here and offer the action. Errors say what happened and what to do next.

## Interaction
- Everything works by keyboard. Dragging always has a button or key alternative.
- No placeholder controls. If a feature is not built, it is not shown.
- Honor `prefers-reduced-motion`. No motion conveys information alone.
