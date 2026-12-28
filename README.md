# Food Deals

A phone-friendly page of current fast food, DoorDash, restaurant and grocery deals near Raleigh.

**See it now:** double-click `refresh.bat`. It collects today's deals and opens the page.

**Every day by itself:** `.github/workflows/refresh.yml` does the same thing on GitHub twice a day and updates the website. It only runs once this folder is on GitHub with Pages turned on.

**Change what shows up:** edit `config.json`. `not_near_me` hides chains, `chains` sorts places into tabs, `skip_codes` blocks bad codes, `links` is where each place's "Go to" button leads.

**Check it still works:** `python -m unittest discover tests`

## What it can't show
- DoorDash offers that only appear inside your own account.
- Coupons personal to you in a chain's app.
- A grocery ad nobody has posted yet. Food Lion, Lidl and Aldi have no usable source so far.
