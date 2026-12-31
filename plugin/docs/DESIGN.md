# Panel design

The design of the control panel, `skills/setup-dashboard/references/dashboard.html` (one self-contained file).

## Aim

The person can see what needs them and which button to press, on a laptop or a phone.

## Layout

- Top bar with five places (Today, Jobs, Messages, Insights, Setup), a row under it for the pages of the current place. At 860px and below the places move to a bottom bar.
- Your turn opens first. It has one row for everything its badge counts.
- Things you act on one by one (Your turn, Applications, Inbox, Referrals, Outreach) use `split`: a list with the open item beside it, or one then the other on a phone. When an item is finished the next one is selected.
- Settings and Profile: one row per field, with a sticky save bar. Platforms: rows that open.
- Tables stack into cards at 860px and below; `labelCells` gives each cell its column name.

## Colour and type

All colours are CSS variables at the top of the file, with a light and a dark set (system setting, or the Theme button).

| Role | Variable |
|---|---|
| Page, cards, sunken fields | `--bg`, `--surface`, `--soft` |
| Text | `--ink`, `--mute` |
| Actions and selection | `--accent`, `--accent-bg`, `--btnink` |
| Control borders | `--strong` |
| Waiting on you, done, failed | `--warn`, `--ok`, `--bad` (with `bg` variants) |

One system typeface at 13.5px; headings are the same face at weight 600. No web fonts or other outside files.

## Components

- Controls are 32px high (38px on phones) with 6px corners; panels have 8px corners and a hairline border, no shadows.
- One primary button per place; others are outlined.
- A list or a section is one panel divided by rules, not a stack of cards.
- Status is a coloured dot with words. Filters are one segmented control.

## Rules

- One detail builder per kind of item, used by both Your turn and the item's own page.
- Buttons say what happens ("Approve to send", "I cleared it"). Nothing is sent without that press.
- Text from saved data is added as text, never as HTML.
- No motion on page changes.
