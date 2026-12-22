# UI audit: removing generic "AI dashboard" patterns

Baseline: the earlier lead dashboards in this series (navy stat band, red uppercase buttons, heavy 900-weight Arial caps, dark table header, slide-in drawer with a dark header band). Each line is one change to this dashboard and the reason for it.

| # | Change | Why |
|---|---|---|
| 1 | Body font set to Roboto and headings/labels to Roboto Condensed, loaded from Google Fonts | These are the two families everythingbeach.com loads; it replaces default Arial/system/Inter styling with the client's own type |
| 2 | Weight scale cut to 400 / 500 / 700 (no 900 black caps) | Heavy all-caps everywhere flattens hierarchy; three weights give headings, emphasis and body clear roles |
| 3 | Uppercase limited to condensed section labels, tab names and table headers | Caps read as labels only, not as shouting body copy |
| 4 | Palette taken from the site: ink #1E2132, text #3D4150, aqua #20BBDC, sand #F9A572 (logo), surfaces #FAFBFD / #F2F4F5, border #D6D9DD | The brand colors come from the client's theme and logo, not a generic purple/indigo/teal UI kit |
| 5 | Aqua used only as a 2 px accent (active tab, selected row, focus ring, score bars); a darker aqua #0B6F86 for link text | Brand aqua on white fails contrast for text; as a thin accent it stays on-brand and readable |
| 6 | No gradients anywhere, including the header, buttons and grade chips | Decorative gradients are the most recognisable generic-AI tell and carry no information |
| 7 | No box-shadows, glows or blurred overlays; the detail panel separates with a 1 px border | Flat surfaces with hairlines read as a working tool; shadows plus borders double up |
| 8 | The dark navy stat band replaced by a light figures row (#FAFBFD) with hairline dividers | A full-width dark band pulls the eye away from the table, where the work happens |
| 9 | Primary buttons are solid ink, secondary buttons white with a hairline; no red call-to-action buttons | Red implies danger; two quiet button styles keep actions clear without competing with the data |
| 10 | Table header is a light grey row with ink condensed labels, not a dark filled bar | Keeps the header scannable and avoids heavy blocks of color above dense data |
| 11 | Sort arrows are plain text arrows in dark aqua; no icon font | Icons beside text labels add noise; the arrow alone carries the state |
| 12 | No emoji, and no icons next to any label, tab, button or section title | Text labels are clearer and avoid the decorative-icon look |
| 13 | Cards removed: filters, figures and detail sections are plain regions divided by 1 px lines | Card stacks with border plus shadow are a generic pattern and waste space |
| 14 | Two-line cells (name over case number, address over area, value over tax-bill city, attorney over phone) | Shows more facts per row without widening the table: realistic data density |
| 15 | Row height about 40 px with 12-13 px type and tabular figures | Dense enough to scan 30-60 estates at once; numbers align in columns |
| 16 | Grade chips are small square badges: A ink, B dark aqua, C sand, D outline | Distinct, brand-colored and printable; no pill-shaped gradient badges |
| 17 | Drawer header is white with an ink title, not a colored band | Keeps the panel calm; the estate name is the heading, not the color |
| 18 | Detail panel uses a two-column definition list with fixed 130 px labels | Crisp alignment so values line up down the panel |
| 19 | The only tinted callout is one sand left-rule note that states the snapshot limits | One quiet notice for the one caveat that matters, instead of colored alert boxes |
| 20 | Password page matches: white panel with a hairline border, the logo, ink button, aqua focus ring | Same system on every screen; no glowing gradient login card |
| 21 | Focus states are a 2 px aqua outline on inputs | Visible keyboard focus in the brand color, without glow effects |
| 22 | Print stylesheet hides navigation and filters | Lists print cleanly for mailing and phone sessions |
| 23 | Grade chip and score share one column; appraised value and tax-bill city share another | Two fewer columns, so the attorney phone and source link stay visible at laptop widths |
| 24 | Date-range inputs stacked in the filter rail instead of side by side | Two date fields did not fit the 230 px rail and spilled into the table |
| 25 | All grades shown by default, sorted by grade then score | Few leads tie to a beach parcel in any month; hiding grade D would leave the main list nearly empty |
| 26 | One list for estates and foreclosures, with Lead type as the first filter | The client works one queue each morning; two tabs would hide the best lead of the other kind |
| 27 | Opened date and sale date share one column, each with its own second line | The date that matters differs by lead type, and a separate sale column would be empty on half the rows |
| 28 | Days to a sale are counted when the page opens, not when it is built | A countdown baked into a snapshot is wrong the next day; the grade follows it, so a sale that is today cannot sit among the best leads |
| 29 | Figures row gives foreclosures in the beach towns beside the county total | The county total alone would oversell how many are in the client's market |
| 30 | Foreclosure records open on the sale date and use "Property Owner" instead of a name | The deadline decides whether a lead is workable, and a living person in financial trouble should not be named on a list |
| 31 | No red or warning colors on foreclosure rows | The page is a working list about someone's home; plain text carries the urgency |
