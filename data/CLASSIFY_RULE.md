# Borrower classification rule (fixed 2026-12-04, before any fair value or mark was looked at)

The rule uses only text from the schedules of investments (borrower name, the BDC's industry label, the business
description where the BDC prints one, as ARCC does) and, for the largest software borrowers, a hand-coded list. When the
rule and the hand list were written, the only number on screen was each borrower's amortized cost at 2025-12-31 (to rank
exposure). No fair value, FV/par or mark change was looked at. `classify.py` applies it.

## Step 1. Borrower identity
A borrower is the normalized name key `bkey` from `build_panel.py`: the printed borrower name cut at its first legal
suffix (Inc., LLC, Ltd, ...), lower-cased, with punctuation, footnote markers, "dba"/"f/k/a" parts and legal suffixes
removed. The same key across BDCs is treated as the same borrower. Different legal entities of one group (for example
"Sitecore Holding III A/S" and "Sitecore USA, Inc.") stay separate.

## Step 2. Software or not
A borrower is **software** if, in any filing by any BDC in 2025Q1 to 2026Q3, its text (XBRL identifier, table row, the
industry header above the row, business description) contains the word "software" (this covers "Software", "Software
& Services", "Application Software", "Systems Software", "Internet software and services", and descriptions such as
"Provider of ... software"). Labels such as "High Tech Industries", "IT Services" or "Health Care Technology" do not
count on their own. A borrower is software in every quarter if it is software in any quarter.

## Step 3. Category for software borrowers
1. **Hand list** (`data/hand_codes.csv`, 112 rows): the top software borrowers by total amortized cost across all 27
   BDCs at 2025-12-31, each with a category and a one-line reason, coded from what the company sells. Rows coded
   `unknown` fall through to the keyword rule.
2. **Keyword rule** for all other software borrowers, applied to the lower-cased borrower text, first match wins:

| Order | Category (events.csv) | Keywords |
|---|---|---|
| 1 | legal | legal, e-discovery, law firm, litigation, contract management/lifecycle, compliance software, GRC, intellectual property |
| 2 | security | cyber, security software/solutions/platform, identity, threat, endpoint, firewall, encryption, access management, fraud prevention |
| 3 | crm_support | CRM, customer relationship/experience/engagement/support/service, contact center, call center, help desk, sales enablement/performance/engagement, marketing automation/software |
| 4 | hr | human capital, HR, HCM, payroll, talent, recruit, workforce management, benefits administration/solutions, employee |
| 5 | accounting | accounting, tax, spend management, accounts payable, financial close/planning/reporting, audit, expense management, invoic |
| 6 | findata | financial data/information/analytics, market data, investment research, wealth management, credit data/rating, business information |
| 7 | design | design, creative, website builder, web content, digital experience, font, graphics, video editing |
| 8 | devtools | developer, devops, software testing, application development, observability, monitoring, IT operations, low-code |
| 9 | education | education, e-learning, learning management/platform, K-12, student, training |
| 10 | lifesci | clinical, life sciences, pharma, electronic health record, EHR, clinician |
| 11 | analytics | analytics, business intelligence, data management/platform/integration/warehouse |
| 12 | rpa | automation, workflow, document management, content management, integration platform |

Everything else is `none` (vertical and infrastructure software that no launch in events.csv names).

## Step 4. Treatment definitions
- **targeted** = software borrower whose category is one of the 13 specific categories that appear in
  `data/events.csv` (legal, security, crm_support, hr, accounting, findata, design, devtools, education, lifesci,
  analytics, rpa, games, booking). This is the main treatment.
- **broad_saas** (horizontal work-management and collaboration software, e.g. Smartsheet, Dropbox) is kept as its own
  group; it is not in the main treatment because the earlier stock pilot found model-level and broad launches do not move
  targeted stocks. It has only 2 borrowers in the panel, which are counted as "other software".
- **hit_2026q1** = targeted and the category had a non-model launch between 2026-01-01 and 2026-03-31 in events.csv
  (lifesci, games, legal, security, findata, devtools). Used for the timing test.
- **Non-software sectors that AI should touch least** (placebo, step K4): borrowers whose text matches health care
  providers/services, consumer products/services, food, restaurants, industrial machinery, building products,
  construction, transportation, aerospace and defense, chemicals, containers and packaging, auto components, and that
  are not software.

## Known weaknesses
- Name-only borrowers (most BDCs print no business description) fall to the keyword rule, which mostly returns `none`.
  So the `none` group contains some truly targeted firms, which biases the targeted-minus-other gap toward zero.
- The coder (an AI model) knew about the early-2026 software selloff, but not about any loan marks, when writing the
  hand list.
