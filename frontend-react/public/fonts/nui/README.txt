Fonts for Design mode's preview of generated NUI pages (frontend-react/src/lib/nuiFonts.ts).

The eight families ai/prompts/nui_design.md's directions name, as woff2 files from
Fontsource 5.3.0 (@fontsource-variable/* where the family is variable, else
@fontsource/*): latin, latin-ext and cyrillic where the family has them, normal
style; one variable file per subset, else weights 400-700.

Each family is licensed under the SIL Open Font License, Version 1.1: its OFL.txt
is in its folder. The preview frame loads them as data: URLs; nothing is fetched
from Google.
