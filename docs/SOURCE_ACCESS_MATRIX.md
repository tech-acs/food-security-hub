# Source access matrix

Generated from the database by `python -m app.cli docs-matrix`; do not edit by hand.

Adapter status: planned (registered only), sample-verified (a bounded real request succeeded), operational (adapter implemented and a recorded successful run), blocked (see reason).

| Family | Dataset | Modules | Access mode | Auth | Licence / reuse | Status | Obs | Blocked reason / next step |
|---|---|---|---|---|---|---|---|---|
| A01 UN Comtrade and WITS | `comtrade-annual-bilateral` | M4 | automated_api | no | UN Comtrade terms of use / restricted | **operational** | 35,932 | Obtain a Comtrade subscription key (FSH_COMTRADE_API_KEY): the public preview has a daily call quota and a 500-row cap. Confirm whether raw-record republication is permitted; until then export only derived shares and concentration indices. |
| A02 CHIRPS and ERA5-Land | `chirps-v3-admin1` | M5, M7 | bulk_download | no | Creative Commons Attribution 4.0 (CC BY 4.0) / attribution | **sample-verified** | 0 | Loads by itself on the scheduler (scope AFRICA): first load from January 2021, then the last 24 dekads on each refresh. Admin units and the 1991-2020 baseline are built offline by scripts/build_chirps_admin1.py and scripts/build_chirps_lta.py. |
| A02 CHIRPS and ERA5-Land | `wfp-hdx-rainfall` | M5, M7 | bulk_download | no | Creative Commons Attribution International (CC BY) / attribution | **operational** | 417,897 | Kept as the CHIRPS v2 history (1989-2018 baseline). CHIRPS v2 production ends after December 2026 and WFP has not moved these tables to v3; the current series is `chirps-v3-admin1`. |
| A03 C3S and regional outlooks | `a03-planned` | M5, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| A04 UNICEF JME and household surveys | `unicef-jme-nutrition` | M1, M6 | automated_api | no | CC BY 3.0 IGO per HDX mirror (confirm on UNICEF site) / unknown | **operational** | 3,745 | Run `python -m app.cli ingest unicef-jme-nutrition --country AFRICA`. |
| A05 National population UN WPP WorldPop | `wb-wdi-population` | M6, M8 | automated_api | no | CC BY 4.0 / attribution | **operational** | 1,404 | Run `python -m app.cli ingest wb-wdi-population --country AFRICA`. Agree the national denominator with each NSO where it differs (A08). |
| A06 World Bank PIP and ASPIRE | `wb-aspire` | M3, M6, M9 | automated_api | no | World Bank terms of use (CC BY 4.0 expected; not verified) / unknown | **sample-verified** | 0 | Run `python -m app.cli ingest wb-aspire --country AFRICA`; confirm the licence. |
| A06 World Bank PIP and ASPIRE | `wb-pip-poverty` | M3, M6, M9 | automated_api | no | World Bank terms (confirm licence for PIP) / unknown | **operational** | 546 | Run `python -m app.cli ingest wb-pip-poverty --country AFRICA`; confirm the PIP licence. |
| A07 UNHCR IOM DTM and UCDP | `unhcr-population` | M6, M7 | automated_api | no | UNHCR terms (not verified) / unknown | **operational** | 2,420 | Run `python -m app.cli ingest unhcr-population --country AFRICA`; confirm reuse terms. IOM DTM and UCDP need API keys and remain planned. |
| A08 National statistics and ministry systems | `a08-planned` | M1, M2, M3, M4, M5, M6, M9 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Agree national baskets, CPI, household resource series and programme records with each country (B3). |
| A08 National statistics and ministry systems | `ilostat-wages` | M3, M6 | automated_api | no | ILO terms of use (CC BY 4.0 expected; not verified) / unknown | **sample-verified** | 0 | Run `python -m app.cli ingest ilostat-wages --country AFRICA`; confirm the ILO licence. |
| A09 GEOGLAM and local crop experts | `a09-planned` | M2, M5, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P01 WFP HungerMap LIVE | `wfp-hdx-food-prices` | M3, M7 | bulk_download | no | CC BY-IGO / attribution | **operational** | 2,395,654 | Run `python -m app.cli ingest wfp-hdx-food-prices --country ETH`. |
| P02 FEWS NET | `p02-planned` | M1, M2, M3, M4, M5, M6, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P03 FAO DIEM | `p03-planned` | M1, M2, M6 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P04 IPC and Cadre Harmonise | `fsnwg-cadre-harmonise` | M1, M7 | automated_api | no | CC BY / attribution | **operational** | 1,114 | Run `python -m app.cli ingest fsnwg-cadre-harmonise --country AFRICA` (or POST /ingestion/run with countries ['AFRICA']). |
| P04 IPC and Cadre Harmonise | `ipc-api-population` | M1, M7 | automated_api | yes | to confirm / unknown | **blocked** | 0 | API returned HTTP 401 without a key (tested 2026-12-09). Next: Request an IPC API key (FSH_IPC_API_KEY). Cadre Harmonisé results come from fsnwg-cadre-harmonise. |
| P05 FAO GIEWS and FPMA | `p05-planned` | M2, M3, M4, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P06 JRC ASAP | `jrc-asap-warnings` | M2, M5, M7 | not_yet_determined | no | to confirm / unknown | **blocked** | 0 | HTTP 403 'This url is blocked' for the site and its download page (tested 2026-12-09). Next: Ask JRC for programmatic access or an approved snapshot; use FAO ASIS (P09) meanwhile. |
| P07 FAOSTAT | `faostat-api` | M1, M2, M3, M4, M6 | automated_api | yes | to confirm / unknown | **blocked** | 0 | API returned HTTP 401 without a token (tested 2026-12-09). Next: Request an FAOSTAT API token and store it as FSH_FAOSTAT_TOKEN; use bulk downloads meanwhile. |
| P07 FAOSTAT | `faostat-bulk-cahd` | M1, M3 | bulk_download | no | CC BY 4.0 (FAO statistical databases) / attribution | **operational** | 1,404 | Loads by itself on the scheduler (scope AFRICA). |
| P07 FAOSTAT | `faostat-bulk-fs` | M1 | bulk_download | no | CC BY 4.0 (FAO statistical databases) / attribution | **operational** | 3,672 | Loads by itself on the scheduler (scope AFRICA). Sex-disaggregated FIES is in the file but not loaded yet. |
| P07 FAOSTAT | `faostat-bulk-qcl` | M2 | bulk_download | no | Verify current FAO statistical database terms / unknown | **operational** | 44,038 | Run `python -m app.cli ingest faostat-bulk-qcl --country AFRICA` to refresh; add trade (TCL) and food balance (FBS) domains for M4 supply-balance products. |
| P08 IFPRI Food Security Portal | `p08-planned` | M3, M4, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P09 FAO ASIS | `fao-asis-asi` | M2, M5, M7 | bulk_download | no | FAO terms of use (non-commercial, attribution) / noncommercial_attribution | **operational** | 222,837 | Run `python -m app.cli ingest fao-asis-asi --country ETH`. Season 2 dekadal files are not published. |
| P10 FAO WaPOR | `p10-planned` | M2, M5 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P11 World Bank RTFP | `p11-planned` | M3 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P12 ECAStats and Price Watch | `p12-planned` | M3, M6 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |

## WFP/HDX price ingestion by run status (distinct countries)

- failed: 16
- no_change: 1
- succeeded: 46
- unavailable: 8
