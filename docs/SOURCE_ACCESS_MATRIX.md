# Source access matrix

Generated from the database by `python -m app.cli docs-matrix`; do not edit by hand.

Adapter status: planned (registered only), sample-verified (a bounded real request succeeded), operational (adapter implemented and a recorded successful run), blocked (see reason).

| Family | Dataset | Modules | Access mode | Auth | Licence / reuse | Status | Obs | Blocked reason / next step |
|---|---|---|---|---|---|---|---|---|
| A01 UN Comtrade and WITS | `comtrade-annual-bilateral` | M4 | automated_api | no | UN Comtrade terms of use / restricted | **operational** | 9,398 | Obtain a Comtrade subscription key (FSH_COMTRADE_API_KEY): the public preview has a daily call quota and a 500-row cap. Confirm whether raw-record republication is permitted; until then export only derived shares and concentration indices. |
| A02 CHIRPS and ERA5-Land | `a02-planned` | M5 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| A03 C3S and regional outlooks | `a03-planned` | M5, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| A04 UNICEF JME and household surveys | `a04-planned` | M1, M6 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| A05 National population UN WPP WorldPop | `wb-wdi-population` | M6, M8 | automated_api | no | CC BY 4.0 / attribution | **blocked** | 0 | TLS session failed from the development host (server requested renegotiation, 2026-12-09). Next: Retest from the deployment network, or use the UN WPP bulk CSV as an approved snapshot. |
| A06 World Bank PIP and ASPIRE | `wb-pip-poverty` | M3, M6, M9 | automated_api | no | CC BY 4.0 / attribution | **blocked** | 0 | TLS session failed from the development host (2026-12-09). Next: Retest from the deployment network. |
| A07 UNHCR IOM DTM and UCDP | `a07-planned` | M6, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| A08 National statistics and ministry systems | `a08-planned` | M1, M2, M3, M4, M5, M6, M9 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| A09 GEOGLAM and local crop experts | `a09-planned` | M2, M5, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P01 WFP HungerMap LIVE | `wfp-hdx-food-prices` | M3, M7 | bulk_download | no | CC BY-IGO / attribution | **operational** | 2,395,654 | Run `python -m app.cli ingest wfp-hdx-food-prices --country ETH`. |
| P02 FEWS NET | `p02-planned` | M1, M2, M3, M4, M5, M6, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P03 FAO DIEM | `p03-planned` | M1, M2, M6 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P04 IPC and Cadre Harmonise | `ipc-api-population` | M1, M7 | automated_api | yes | to confirm / unknown | **blocked** | 0 | API returned HTTP 401 without a key (tested 2026-12-09). Next: Request an IPC API key (FSH_IPC_API_KEY). Cadre Harmonisé results need a separate source. |
| P05 FAO GIEWS and FPMA | `p05-planned` | M2, M3, M4, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P06 JRC ASAP | `p06-planned` | M2, M5, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P07 FAOSTAT | `faostat-api` | M1, M2, M3, M4, M6 | automated_api | yes | to confirm / unknown | **blocked** | 0 | API returned HTTP 401 without a token (tested 2026-12-09). Next: Request an FAOSTAT API token and store it as FSH_FAOSTAT_TOKEN; use bulk downloads meanwhile. |
| P07 FAOSTAT | `faostat-bulk-qcl` | M2 | bulk_download | no | Verify current FAO statistical database terms / unknown | **operational** | 44,038 | Run `python -m app.cli ingest faostat-bulk-qcl --country AFRICA` to refresh; add trade (TCL) and food balance (FBS) domains for M4 supply-balance products. |
| P08 IFPRI Food Security Portal | `p08-planned` | M3, M4, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P09 FAO ASIS | `p09-planned` | M2, M5, M7 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P10 FAO WaPOR | `p10-planned` | M2, M5 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P11 World Bank RTFP | `p11-planned` | M3 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |
| P12 ECAStats and Price Watch | `p12-planned` | M3, M6 | not_yet_determined | no | to confirm / unknown | **planned** | 0 | Confirm current official dataset documentation, access method and permitted reuse. |

## WFP/HDX price ingestion by run status (distinct countries)

- failed: 16
- no_change: 1
- succeeded: 46
- unavailable: 8
