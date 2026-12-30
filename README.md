# Already on card

Banks pay customers to use their card more often. Part of that money goes to payments that would have been made by card anyway. This page estimates how large that part is before a bonus starts, from public payment diaries and without any bank data.

Live page: https://already-on-card.bot-pulse.workers.dev

You write the bonus as a sentence, for example 10 cents for each card payment of €10 or more, from payment 1 to payment 10 in a month. The page then shows

- how many of 100 customers would get the full bonus without changing anything
- how much of every €100 goes to payments that were on the card anyway
- what one new card payment costs, and how long the habit has to last to pay that back
- how large a test group has to be to see the effect
- the same customers under three other rules

For a rule that runs in Austria today the answer is 58 of 100 customers, with a likely range of 53 to 62.

## How it works

1. `pipeline/diary.py` reads the ECB payment diaries. It keeps people with a payment card, their card payments, and the cash payments where the shop would have taken a card.
2. `pipeline/build_data.py` counts these payments per person and day for each country, shop type and amount. It fits two numbers for how much people differ, one for how often they pay and one for how often they choose the card. Then it repeats everything on 40 redrawn copies of the diaries for the likely range.
3. `public/model.js` draws 20,000 customers in the browser, gives each one a month, and applies the bonus with and without a reaction.

There is no server and no tracking.

## What changed on the way

The first idea was to aim the bonus at people who say they like cards and still use cash. `pipeline/first_idea.py` shows why I dropped it. Across 17 countries the number of such payments in 2024 went along with a larger fall in cash by 2026 (correlation 0.72). But the plain cash share of 2024 did better (0.81), and once it is known the preference adds almost nothing (0.18). So the project looks at the rule of the bonus and not at the person.

## Decisions

- **One day is not a month.** Everything that makes two payments on the same day alike counts as a lasting habit. That makes customers look as different as the diaries allow. The page also shows the opposite case, in which all customers behave alike.
- **The reaction is a slider, not a forecast.** The default is 5 of 100 cash payments. Next to it stand two field results, from Mexico and from the US, so that nobody has to guess in empty space.
- **Rules are compared at the same maximum payout per customer.**
- **Weak data gets a warning.** The page says so when fewer than 100 diary payments stand behind a choice, or when a country's diaries are far from its official card count.

## Not validated yet

No bank and no customer has tested this. The share of customers above the goal can be checked by any bank in a day, by counting last month's card payments per customer. The reaction can only be measured in a test with a control group. The diaries leave out online payments and date from September 2023 to June 2024, so the true share that earns a bonus already is probably higher today.

## Run it

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python pipeline/fetch.py         # public files from the ECB and Eurostat, about 10 MB
.venv/bin/python pipeline/build_data.py
.venv/bin/python pipeline/first_idea.py
.venv/bin/python -m unittest discover tests
python3 -m http.server 8955 --directory public
```

The tests run the browser model in Node or in macOS JavaScriptCore and compare it with a second simulation written in numpy.

## Sources

All sources are listed with links at the end of the page. The main ones are the ECB's SPACE microdata for 2022 and 2024, the ECB and OeNB payment statistics, and Eurostat's population table. The microdata is not in this repository. `pipeline/fetch.py` downloads it from the ECB.

## About

By [Julius Petersen](https://www.linkedin.com/in/julius-petersen-is), MSc student at Nova SBE in Lisbon. Independent student project. No bank, card network or central bank is involved in it or has approved it. Built with Claude Code. The choice of problem, the method and the tests are mine.

The font Barlow is under the SIL Open Font License, see `public/fonts/OFL.txt`.
