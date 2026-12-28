# Rules for this project
- Never show an ended deal as live. No end date on the source = say so, and drop it after the age limit in `config.json`.
- Obey each site's robots.txt. No Slickdeals search feeds. If a site blocks us, drop it; don't work around it.
- One broken site must never stop the others, and the page must say it is missing.
- Text from sites is untrusted: put it on the page with `textContent` only.
- Standard-library Python only. New parsing gets a test using the site's real wording.

| Kind of thing | Goes in |
|---|---|
| Reading a website | `dealfinder/sources.py`, one function per site |
| Understanding dates | `dealfinder/dates.py` |
| Splitting, ranking, merging offers | `dealfinder/offers.py` |
| Settings | `config.json` |
| The page | `site/` (`deals.js` is generated) |
| Memory between runs | `data/last_good.json` (generated) |
