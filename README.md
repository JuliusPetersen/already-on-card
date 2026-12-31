# Already on card

Most people already pay by card more often than these banks ask. In December 2026 I looked up 19 offers from 17 banks in eight euro countries that ask for a number of card payments. Ten of them ask for three a month or fewer. In the middle of the list, 98 of 100 cardholders already pay by card that often. If the card gets only 30 of 100 card payments, the middle value is 78.

So the goal has to fit how the customer uses the card. A good goal has few customers who are already there and many who could still reach it. This is my estimate for Germany. The first number is how many of 100 customers could reach the goal with up to five more card payments a month. The number in brackets is how many are already there.

| Goal a month | Quiet card, gets 10 of 100 card payments | Second card, gets 30 of 100 | Main card, gets all |
|---|---|---|---|
| 3 payments | 80 (20) | 37 (63) | 8 (91) |
| 5 payments | **95** (5) | 60 (40) | 16 (84) |
| 10 payments | 4 (fewer than 1) | 31 (8) | 19 (62) |
| 15 payments | fewer than 1 (0) | 7 (1) | 17 (42) |
| 20 payments | 0 (0) | 1 (fewer than 1) | 12 (26) |
| 30% above the own usual month | 91 (7) | **65** (20) | **30** (22) |

Bold is the goal that the most customers could still reach. On a main card no goal reaches most customers, because a low one pays for habits and a high one is out of reach. In all 19 countries the personal goal is within reach of more main card customers than any single goal from 1 to 40. If people differ only half as much as in the diaries, this holds in 11 countries. Germany is one of them, but only just with 27 against 26. In the other eight one goal of 21 to 31 payments has at least as many customers within reach, but 43 or more of 100 are already there. Within reach does not mean that people will do it.

In Germany the middle column matters, because 90 of 100 people with a current account have a girocard and 25 have a Visa Debit card.

A personal goal needs a number for every customer. Five goals are easier to run. The bank sorts its customers by their average of the last three months and gives each group its own goal. On a German main card that puts 34 of 100 customers within reach, personal goals 30 and one goal for everybody 19. The price is that 42 are already there and not 22. In all 19 countries five goals reach at least as many main card and second card customers as personal goals do. The page makes this plan from the diaries or from a bank's own customers.

You can also test any other card bonus. The page uses public payment diaries from 18 countries and an estimate for Germany, so a consultant or card manager can use it before a bank shares data. A card network sees the payments on its own cards. The diaries also show the cash payments in shops that take cards. Once the bank has counted its customers, its own five numbers replace the diaries.

Live page: https://already-on-card.bot-pulse.workers.dev

You load one of the 19 offers or write the bonus as a sentence, for example 10 cents for each card payment of €10 or more, from payment 1 to payment 10 in a month. For your own bonus the page then shows

- how many of 100 customers would get the full bonus without changing anything
- what the bonus costs before anyone changes, and which customers that money goes to
- how much of every €100 goes to payments that were on the card anyway
- how far other assumptions move the result
- what one new card payment costs, and how long the habit has to last to pay that back
- how large a test group has to be to see the effect
- the same customers under three other rules

For a rule that runs in Austria as of December 2026 the answer is 58 of 100 customers, if they use only this bank's card. The size of the survey alone allows 53 to 62. Other assumptions on the page move it from 44 to 91, so read it as a first estimate.

Before anyone changes a habit, that rule costs the bank about €0.76 per customer a month. A goal 30% above each customer's own usual month, with the same maximum reward, costs about €0.21. The gap stays large under every assumption on the page. Whether the personal goal also moves as many payments is open.

## How it works

1. `pipeline/diary.py` reads the ECB payment diaries. It keeps people with a payment card, their card payments, and the cash payments where the shop would have taken a card.
2. `pipeline/build_data.py` counts these payments per person and day for each country, shop type and amount. It fits two numbers for how much people differ, one for how often they pay and one for how often they choose the card. Then it repeats everything on 40 redrawn copies of the diaries for the survey range.
3. `pipeline/germany.py` adds the estimate for Germany. How often people pay in each kind of shop comes from the Bundesbank's report for 2025. How payments spread over amounts and people comes from Austria, and the other 17 countries show how much that matters.
4. `public/model.js` draws 20,000 customers in the browser, gives each one a month, and applies the bonus with and without a reaction.
5. `pipeline/evidence.py` holds the 19 offers with links, runs them through the same model, works out who could still reach which goal, and compares the spread between customers with Swiss card data.

There is no server and no tracking. A bank's own count stays in the browser unless you copy a link.

## What changed on the way

The first idea was to aim the bonus at people who prefer cards, or have no clear preference, and still use cash. `pipeline/first_idea.py` shows why I dropped it. Across 17 countries the number of such payments in 2024 went along with a larger fall in cash by 2026 (correlation 0.72). But the plain cash share of 2024 did better (0.81), and once it is known the preference adds almost nothing (0.18). With only the people who clearly prefer cards both numbers are lower still (0.41 and 0.05). So the project looks at the rule of the bonus and not at the person.

The first model let customers move payments that earned them nothing, which made the personal goal look better than it is. Now customers only move payments if they earn more bonus by doing so.

## Decisions

- **The goal follows the use of the card.** Every offer is shown for a main card and for a card that gets only 30 of 100 card payments. The tables that match goals and cards need no guess about how many people react. That five more payments are within reach is my assumption. With three, seven or ten the personal goal still wins on a main card, if people differ as much as in the diaries. The tool uses the same limit of five.
- **Real offers get no cost figures.** They have conditions the model does not know, such as a salary on the account or a new contract. For them the page only says how many people already make that many card payments.
- **Everybody uses the card to the same degree.** In a real portfolio some use it for everything and others never. If 30 of 100 German customers used it for everything and the others never, 19 would already make ten payments a month and not 8. So the plan sorts customers first and takes a bank's own numbers.
- **One day is not a month.** Everything that makes two payments on the same day alike counts as a lasting habit. That makes customers look as different as the diaries allow. The page also shows the result if only half of that is habit, and the opposite case, in which all customers behave alike.
- **The reaction is a slider, not a forecast.** The default is 20 of 100 customers among those who can still earn more. For the Austrian rule that means 2.4% more card payments. Next to it stand two field results. The trial in Mexico used goals above the own usual level, but only for customers who used their debit card little. The pilot in the US asked for ten payments a month.
- **Rules are compared at the same maximum payout per customer**, and first by what they cost before anyone reacts, because that part needs no guess. A goal that is harder to reach always looks better there, so the table also shows the new payments each rule brings under the same assumed reaction.
- **The table under a rule does not pick a winner.** For the Austrian rule, starting at payment 11 costs least per new payment (€1.13). But it gives nothing to people with fewer than six payments a month, because 11 is out of their reach. The personal goal costs least before anyone changes. It also brings fewer new payments than the rule today if the same share of those who can still earn more reacts, 21 instead of 35 per 100 customers. Only a test can settle this.
- **A personal goal rises by itself.** A customer who keeps the new habit faces a higher goal three months later. The page shows a single month. In a test I would write down the usual month once, before the start.
- **One person's months differ by about 30%.** The diaries cannot show this, so it is an assumption. It only matters for the personal goal, and it makes that goal look worse, not better.
- **Weak data gets a warning.** The page says so when fewer than 100 diary payments stand behind a choice, or when a country's diaries are far from its official card count.

## Not validated yet

No bank and no customer has tested this. Two checks against real card data exist.

- The official card count for Austria confirms the average, with 16.0 payments per adult and month in the diaries against 16.9.
- A Swiss study of three million debit cards shows how much cardholders differ. There 70 of 100 made more than ten payments a month. The model says 63 for Austria, and 72 if only half of the differences are habit. It is another country and the time of the pandemic, and the study leaves out cards with a quiet month.

The offers are the ones I found by searching for a required number of payments. They are not a sample of the market. The reaction can only be measured in a test with a control group. The diaries leave out online payments and date from September 2023 to June 2024, so the true share that earns a bonus already is probably higher today.

## Run it

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python pipeline/fetch.py         # public files from the ECB and Eurostat, about 10 MB
.venv/bin/python pipeline/build_data.py
.venv/bin/python pipeline/first_idea.py
.venv/bin/python pipeline/germany.py       # after build_data.py, adds Germany
.venv/bin/python pipeline/evidence.py      # needs only the files in public/data
.venv/bin/python -m unittest discover tests
python3 -m http.server 8955 --directory public
```

The tests run the browser model in Node or in macOS JavaScriptCore and compare it with a second simulation written in numpy.

## Sources

All sources are listed with links at the end of the page. The main ones are the ECB's SPACE microdata for 2024 and its 2026 results, the Bundesbank's report on payment behaviour in 2025, the card study by SIX and the University of St. Gallen, the ECB and OeNB payment statistics, and Eurostat's population table. The microdata is not in this repository. `pipeline/fetch.py` downloads it from the ECB.

## About

By [Julius Petersen](https://www.linkedin.com/in/julius-petersen-is), MSc student at Nova SBE in Lisbon. Independent student project. No bank, card network or central bank is involved in it or has approved it. Built with Claude Code. The choice of problem, the method and the tests are mine.

The font Barlow is under the SIL Open Font License, see `public/fonts/OFL.txt`.
