# Unclash design

Unclash uses the shared family look (project `family-ui`, sharper style "Precise", 26 December 2026). This page says only what is special here. The pack is in `web/src/family` and `web/public/logos/unclash`. **Do not edit those files here:** a change belongs in the pack, for all apps.

**From the family:** Inter, corners, spacing, grey and ink, the dark main button, buttons, fields, dialogs, menu, states with an icon and a word, dark mode. Behaviour: Base UI. Icons: Lucide. Movement: CSS only, except the camera.

**Our own**
- `web/design.tokens.json` holds only the colours of the work area: scene, clash, ghost and the trades. `npm run tokens` makes `src/tokens.css`.
- `src/app.css` holds the stage: panels that can be hidden, buttons that stay in sight, and the layout of a low screen. It uses the classes of the family.
- `src/ui/kit.tsx` holds the parts that only Unclash has: the trade tag, the severity bars and the count of decided problems.

**Colour**
- `clash` (magenta) means an overlap and nothing else. `ghost` (dashed line) means "proposed, does not exist".
- The pink of the logo is only in the logo. The open menu item is marked with ink, because pink is too near to magenta.
- A trade is always a colour **and** a two-letter code. Never use a trade colour for a button or a state.
- Trade colours differ in lightness as well as hue. `tools/trade_colours.py` measures them for normal, protan, deutan and tritan sight. Keep the closest pair at 10 or more; run it again if a colour changes.
- Severity is bars **and** a word. A decision is ink with a tick. Only "check again" and height warnings are amber.

**Layout**
- The model fills the screen. The list and the card float on it. **A person can hide each one**, and the browser remembers it. A small button brings it back, and shows new chat messages.
- The model keeps its middle in the free space between the panels (`Viewer.cover`). It frames the same thing again when that space changes, unless the person has moved the view.
- Under 900 px one panel shows at a time, with a switch: List, Model, Problem, Chat. A tap in the list opens the card. Held sideways, the panel goes beside the model.
- The menu has five items. Everything that is not used all the time is under More.
- Without 3D graphics (`flat` in `Model.tsx`) a note takes the place of the model, and the model buttons go away. Everything else must work without the model.
- Touch targets are 44 px or more on a phone. No sideways scroll at 390 px. The page never scrolls, only its panels.

**Decisions**
- A person approves each change. The proposal is named directly above the button that approves it, also when the card scrolls.
- Every AI text says that it is from an AI, and which one.
- Before a problem is open, the side panel says where to start and how many problems are decided.

**Words**
- "Clash" for one pair, "problem" for a group. `ui/Export.tsx` (`Numbers`) explains each number. Do not write "raw", "measured" or "unmeasured".
- Model dots: without a floor or a filter, only the most serious open problems have one.
- Layout uses start and end, not left and right. Arabic is not built yet; the font has it.

**Logo:** symbol in the menu, wordmark on the first screen and in the report, colour tile for browser tabs and app icons. `python packaging/icons.py` makes the installer icons from the tile.

**Exceptions:** the 3D shader holds light and haze numbers. The printed report has its own small print style with the same font and colours.
