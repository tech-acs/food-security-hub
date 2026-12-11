# Draft: UNHCR, reference date of current-year figures

Status: **draft, not sent** (2026-12-11). Covers BACKLOG B7 (current-year reference period) and the UNHCR part
of B5 (licence confirmation).

**Where to send it:** UNHCR's statistics contact. The address was not confirmed: the Refugee Data Finder and its
contact page (https://www.unhcr.org/refugee-statistics/contact-us/) refuse automated access (HTTP 403), and the
API documentation gives no contact. Open the contact page in a browser and use the address or form it gives for
statistics questions.

**After the reply:** update how `unhcr-population` rows are dated
(`backend/app/adapters/unicef_unhcr.py`, flag `period_basis_unconfirmed`), and close B7 and the UNHCR part of B5.

---

**Subject:** Reference date of current-year figures in the UNHCR population API

Dear UNHCR statistics team,

The UN Economic Commission for Africa's Food Security Hub uses your population API to show refugees,
asylum-seekers, IDPs of concern to UNHCR and stateless persons hosted in each of the 54 African member States. We
want to label your figures correctly and would be grateful for your guidance on one point.

We query `https://api.unhcr.org/population/v1/population/` with `coa` set to the African countries of asylum,
`cf_type=ISO` and `yearFrom`/`yearTo` up to the current year. Each returned row carries a `year` but no reference
date. The response for the current year already contains figures. For example, on 11 December 2026 the response
for Kenya was:

| year | refugees | asylum_seekers | stateless |
|---|---|---|---|
| 2024 | 604,257 | 219,647 | 9,800 |
| 2025 | 617,125 | 218,646 | 9,800 |
| 2026 | 630,939 | 226,106 | 9,800 |

Your documentation describes population figures as "at the end of the year", but the 2026 row was returned
before the year ended. Could you tell us:

1. What reference date the current-year figures represent: for example mid-year (30 June), the latest available
   month, or another date?
2. Whether they are provisional, and when they are replaced by end-year figures?
3. Whether the API or its documentation states this reference date anywhere we could read automatically?
4. Under which terms these figures may be redistributed in a public platform, with attribution to UNHCR?

Until we hear from you, we show current-year figures with a note that their reference period is not confirmed,
and we do not present them as end-of-year stocks.

Thank you for your help.

Kind regards,
[Name]
[Title], ECA Food Security Hub, United Nations Economic Commission for Africa
[Email]
