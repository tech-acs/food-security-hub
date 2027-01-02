"""Registered source families (P01-P12, A01-A09) and concrete datasets.

Adapter status rules:
- `planned`          registered only; no acquisition attempted.
- `sample-verified`  a bounded real acquisition succeeded, but no scheduled adapter yet.
- `operational`      adapter implemented AND a successful acquisition run is recorded in `ingestion_runs`.
                     The seed never sets this; the ingestion pipeline promotes a dataset after success.
- `blocked`          access failed or needs credentials/agreements; `blocked_reason` and `next_step` say why.
"""
import json
from pathlib import Path

REGISTRY_JSON = Path(__file__).parent / "data" / "module_registry.json"

ENTRY_URLS = {
    "P01": "https://hungermap.wfp.org/",
    "P02": "https://fews.net/",
    "P03": "https://data-in-emergencies.fao.org/",
    "P04": "https://www.ipcinfo.org/ipcinfo-website/ipc-dashboard/en/",
    "P05": "https://www.fao.org/giews/food-prices/home/en/",
    "P06": "https://agricultural-production-hotspots.ec.europa.eu/",
    "P07": "https://www.fao.org/faostat/en/",
    "P08": "https://www.foodsecurityportal.org/",
    "P09": "https://www.fao.org/giews/earthobservation/",
    "P10": "https://www.fao.org/in-action/remote-sensing-for-water-productivity/wapor-data/",
    "P11": "https://microdata.worldbank.org/index.php/catalog/4483",
    "P12": "https://ecastats.uneca.org/data/",
    "A01": "https://comtradeplus.un.org/",
    "A02": "https://www.chc.ucsb.edu/data/chirps",
    "A03": "https://cds.climate.copernicus.eu/",
    "A04": "https://data.unicef.org/resources/jme/",
    "A05": "https://population.un.org/wpp/",
    "A06": "https://pip.worldbank.org/",
    "A07": "https://dtm.iom.int/",
    "A08": None,
    "A09": "https://www.cropmonitor.org/",
}


def _split_modules(v) -> list[str]:
    if isinstance(v, list):
        return v
    v = v.replace(" to ", "-")
    out: list[str] = []
    for tok in v.replace(",", " ").split():
        if "-" in tok and tok.startswith("M"):
            a, b = tok.split("-")
            out += [f"M{i}" for i in range(int(a[1:]), int(b[1:]) + 1)]
        elif tok.startswith("M"):
            out.append(tok)
    return out


def load_registry() -> dict:
    return json.loads(REGISTRY_JSON.read_text(encoding="utf-8"))


def source_families() -> list[dict]:
    reg = load_registry()
    fams = []
    for s in reg["reviewed_source_mapping"]:
        fams.append(dict(id=s["id"], name=s["name"], group="reviewed", entry_url=ENTRY_URLS.get(s["id"]),
                         modules=_split_modules(s["modules"]), role=s["role"], priority=None))
    for s in reg["additional_source_groups"]:
        fams.append(dict(id=s["id"], name=s["name"], group="additional", entry_url=ENTRY_URLS.get(s["id"]),
                         modules=_split_modules(s["modules"]), role=s["contribution"], priority=s.get("priority")))
    return fams


# Concrete datasets. Status reflects access tests run on 2026-12-09 from the development host.
DATASETS: list[dict] = [
    dict(
        id="wfp-hdx-food-prices", family_id="P01",
        name="WFP VAM market food prices (per country)",
        description="Monthly market prices by market, commodity, unit, price type and currency, as compiled by WFP "
                    "VAM from WFP monitoring, national systems and FAO GIEWS FPMA. Distributed on HDX.",
        original_provider="World Food Programme (VAM) and listed national/FAO contributors",
        distributing_platform="Humanitarian Data Exchange (HDX)",
        docs_url="https://data.humdata.org/organization/wfp",
        modules=["M3", "M7"], access_mode="bulk_download", auth_required=False,
        license="CC BY-IGO", redistribution="attribution", cadence="monthly (updated weekly)", expected_cadence_days=35,
        adapter_status="planned",
        next_step="Run `python -m app.cli ingest wfp-hdx-food-prices --country ETH`.",
        verification_evidence="Family mapping assumption: WFP market-price series are the same WFP VAM database that "
                              "feeds HungerMap LIVE market views; recorded under P01 pending confirmation.",
    ),
    dict(
        id="wfp-hungermap-consumption", family_id="P01",
        name="WFP HungerMap LIVE: food consumption and coping (not connected)",
        description="Share of people with insufficient food consumption or using crisis coping strategies. Registered "
                    "only: no adapter, and no figure shown.",
        original_provider="World Food Programme", distributing_platform="HungerMap LIVE",
        docs_url="https://hungermap.wfp.org/", modules=["M1"], access_mode="agreement_required", auth_required=True,
        license="WFP terms (agreement needed)", adapter_status="blocked",
        blocked_reason="Reuse needs an agreement with WFP.", next_step="ECA to ask WFP for a data agreement.",
    ),
    dict(
        id="comtrade-annual-bilateral", family_id="A01",
        name="UN Comtrade annual bilateral commodity trade (HS)",
        description="Annual imports by reporter, partner and HS code, value (USD) and net weight (kg).",
        original_provider="National customs authorities via UN Statistics Division",
        distributing_platform="UN Comtrade API",
        docs_url="https://comtradedeveloper.un.org/",
        modules=["M4"], access_mode="automated_api", auth_required=False,
        auth_note="Public preview endpoint works without a key but caps responses at 500 records; a free "
                  "subscription key (FSH_COMTRADE_API_KEY) lifts the cap.",
        license="UN Comtrade terms of use", redistribution="restricted",
        cadence="annual (monthly available)", expected_cadence_days=400, adapter_status="sample-verified",
        verification_evidence="2026-12-09: public preview returned HTTP 200 JSON for reporter 231, HS 1001, 2022.",
        next_step="Obtain a Comtrade subscription key (FSH_COMTRADE_API_KEY): the public preview has a daily call quota and a "
                  "500-row cap. Confirm whether raw-record republication is permitted; until "
                  "then export only derived shares and concentration indices.",
    ),
    dict(
        id="faostat-bulk-qcl", family_id="P07",
        name="FAOSTAT Crops and livestock products (QCL) bulk download",
        original_provider="FAO Statistics Division", distributing_platform="FAOSTAT bulk download service",
        docs_url="https://www.fao.org/faostat/en/#data/QCL",
        modules=["M2"], access_mode="bulk_download", auth_required=False,
        license="Verify current FAO statistical database terms", redistribution="unknown",
        cadence="annual", expected_cadence_days=400, adapter_status="sample-verified",
        verification_evidence="2026-12-09: bulk dataset index (datasets_E.json) returned HTTP 200.",
        next_step="Run `python -m app.cli ingest faostat-bulk-qcl --country AFRICA` to refresh; add trade (TCL) and "
                  "food balance (FBS) domains for M4 supply-balance products.",
    ),
    dict(
        id="faostat-bulk-fs", family_id="P07",
        name="FAOSTAT Suite of Food Security Indicators (FS) bulk download, Africa",
        description="Prevalence and number of undernourished people (SDG 2.1.1) and moderate or severe / severe "
                    "food insecurity measured with the FIES (SDG 2.1.2), share and number, national and by sex, "
                    "3-year averages; adult obesity, share and number, yearly (WHO estimates republished by FAO).",
        original_provider="FAO (SOFI estimates)", distributing_platform="FAOSTAT bulk download service",
        docs_url="https://www.fao.org/faostat/en/#data/FS", modules=["M1"], access_mode="bulk_download",
        auth_required=False, license="CC BY 4.0 (FAO statistical databases)", redistribution="attribution",
        cadence="annual (with the SOFI report)", expected_cadence_days=400, adapter_status="sample-verified",
        verification_evidence="2026-12-15: Food_Security_Data_E_Africa.zip returned HTTP 200 (254,877 bytes, "
                              "dataset update 2026-11-23); 54 member States. 2027-01-02: same file, 16 items read "
                              "since adapter 1.1.0.",
        next_step="Loads by itself on the scheduler (scope AFRICA). Confirm the terms of the WHO obesity estimates, "
                  "which FAO republishes under its own licence.",
    ),
    dict(
        id="faostat-bulk-cahd", family_id="P07",
        name="FAOSTAT Cost and Affordability of a Healthy Diet (CAHD) bulk download",
        description="Cost of a healthy diet (PPP dollars per person per day) and the share and number of people "
                    "unable to afford it, per country and year.",
        original_provider="FAO and the World Bank (SOFI)", distributing_platform="FAOSTAT bulk download service",
        docs_url="https://www.fao.org/faostat/en/#data/CAHD", modules=["M1", "M3"], access_mode="bulk_download",
        auth_required=False, license="CC BY 4.0 (FAO statistical databases)", redistribution="attribution",
        cadence="annual (with the SOFI report)", expected_cadence_days=400, adapter_status="sample-verified",
        verification_evidence="2026-12-15: CAHD normalized all-areas file returned HTTP 200 (88,131 bytes, release "
                              "July 2026); 52 member States with values, 2017-2025.",
        next_step="Loads by itself on the scheduler (scope AFRICA).",
    ),
    dict(
        id="faostat-api", family_id="P07", name="FAOSTAT data API",
        original_provider="FAO Statistics Division", distributing_platform="FAOSTAT API",
        modules=["M1", "M2", "M3", "M4", "M6"], access_mode="automated_api", auth_required=True,
        adapter_status="blocked", blocked_reason="API returned HTTP 401 without a token (tested 2026-12-09).",
        next_step="Request an FAOSTAT API token and store it as FSH_FAOSTAT_TOKEN; use bulk downloads meanwhile.",
    ),
    dict(
        id="ipc-api-population", family_id="P04", name="IPC API: analysed and classified populations",
        original_provider="IPC Global Support Unit and national IPC Technical Working Groups",
        distributing_platform="IPC API", docs_url="https://www.ipcinfo.org/ipc-country-analysis/api/",
        modules=["M1", "M7"], access_mode="automated_api", auth_required=True,
        adapter_status="blocked", blocked_reason="API returned HTTP 401 without a key (tested 2026-12-09).",
        next_step="Acute food insecurity totals come without a key from ipc-hdx-afi. A key (FSH_IPC_API_KEY) is still "
                  "needed for acute malnutrition (IPC AMN) and for the phase of each area.",
    ),
    dict(
        id="ipc-api-acute-malnutrition", family_id="P04", name="IPC acute malnutrition (not connected)",
        description="Children with acute malnutrition by IPC AMN phase and area. Registered only: no adapter, and no figure "
                    "shown.",
        original_provider="National IPC Technical Working Groups; IPC Global Support Unit",
        distributing_platform="IPC API", docs_url="https://www.ipcinfo.org/ipc-country-analysis/api/", modules=["M1"],
        access_mode="automated_api", auth_required=True, adapter_status="blocked",
        blocked_reason="Needs an IPC API key (requested, not received).",
        next_step="Store the key as FSH_IPC_API_KEY when it arrives, then write the adapter.",
    ),
    dict(
        id="ipc-hdx-afi", family_id="P04", name="IPC acute food insecurity, national totals and areas (HDX)",
        description="Population analysed and people by phase (IPC), current and projected, per country and reference "
                    "period since 2021, outside the Cadre Harmonisé countries. National totals as published.",
        original_provider="National IPC Technical Working Groups; IPC Global Support Unit",
        distributing_platform="Humanitarian Data Exchange (HDX)",
        docs_url="https://data.humdata.org/dataset/global-acute-food-insecurity-country-data", modules=["M1", "M7"],
        access_mode="bulk_download", auth_required=False, license="CC0 (public domain)", redistribution="attribution",
        cadence="updated when a country publishes; one to three analyses a year each", expected_cadence_days=60,
        adapter_status="sample-verified",
        verification_evidence="2026-12-24: package and CSV files answered without a key; 18 member States outside the "
                              "Cadre Harmonisé file, and the Central African Republic.",
        next_step="Loads by itself on the scheduler (scope AFRICA).",
    ),
    dict(
        id="fewsnet-hdx-classification", family_id="P02", name="FEWS NET acute food insecurity phase maps (HDX)",
        description="FEWS NET's own classification of zones by phase: current, near term and medium term, IPC-compatible. "
                    "An analyst's assessment, not a Cadre Harmonisé or IPC result.",
        original_provider="FEWS NET", distributing_platform="Humanitarian Data Exchange (HDX)",
        docs_url="https://data.humdata.org/organization/fewsnet", modules=["M1", "M7"], access_mode="bulk_download",
        auth_required=False, license="CC BY 4.0", redistribution="attribution", cadence="monthly to three times a year",
        expected_cadence_days=60, adapter_status="sample-verified",
        verification_evidence="2026-12-25: 23 member States with a current map (one GeoJSON per country, October 2026 to "
                              "May 2027), read without a key.",
        next_step="Loads by itself on the scheduler (scope AFRICA).",
    ),
    dict(
        id="fewsnet-population-estimates", family_id="P02",
        name="FEWS NET acutely food insecure population estimates (HDX)",
        description="People in Phase 3 or above per month as a published range, current and most likely, from 2019. Not a "
                    "Cadre Harmonisé or IPC figure.",
        original_provider="FEWS NET", distributing_platform="Humanitarian Data Exchange (HDX)",
        docs_url="https://data.humdata.org/organization/fewsnet", modules=["M1", "M7"], access_mode="bulk_download",
        auth_required=False, license="CC BY 4.0", redistribution="attribution", cadence="monthly",
        expected_cadence_days=40, adapter_status="sample-verified",
        verification_evidence="2026-12-25: one CSV per country and scenario, read without a key; ranges up to May 2027.",
        next_step="Loads by itself on the scheduler (scope AFRICA).",
    ),
    dict(
        id="fao-diem-food-security", family_id="P03",
        name="FAO DIEM household surveys: food consumption and coping (aggregated)",
        description="Households with poor and borderline food consumption, and the mean reduced Coping Strategies "
                    "Index, per surveyed admin-1 or admin-2 unit and survey round. No national figure is published.",
        original_provider="FAO Data in Emergencies (DIEM)", distributing_platform="Humanitarian Data Exchange (HDX)",
        docs_url="https://data-in-emergencies.fao.org/", modules=["M1"], access_mode="bulk_download",
        auth_required=False, license="CC BY 4.0 (FAO Statistical Database Terms of Use)", redistribution="attribution",
        cadence="one to three survey rounds a year per country", expected_cadence_days=120,
        adapter_status="sample-verified",
        verification_evidence="2026-12-24: the food security CSV answered without a key (5.8 MB, 2,741 rows); Nigeria "
                              "rounds 4 to 8, the latest in September 2025 for six states.",
        next_step="Loads by itself on the scheduler (scope AFRICA).",
    ),
    dict(
        id="fsnwg-cadre-harmonise", family_id="P04",
        name="Cadre Harmonisé results, West and Central Africa (FSNWG consolidated file)",
        description="Population analysed and population in Phase 3 or above (Cadre Harmonisé; IPC for the Central "
                    "African Republic), current and projected, per country and reference period since 2014. "
                    "Totals are computed by the Hub over the areas analysed in the latest cycle for each period.",
        original_provider="National Cadre Harmonisé analysis cells with CILSS; CAR IPC Technical Working Group",
        distributing_platform="HDX (FSNWG West and Central Africa)",
        docs_url="https://data.humdata.org/dataset/cadre-harmonise", modules=["M1", "M7"],
        access_mode="automated_api", auth_required=False, license="CC BY", redistribution="attribution",
        cadence="two analysis cycles a year (March and November), posted with a lag", expected_cadence_days=180,
        adapter_status="sample-verified",
        verification_evidence="2026-12-12: HDX package_show and the XLSX download answered without a key; 41,357 "
                              "rows, 19 countries, 2014 to the Jan-May 2026 cycle.",
        next_step="Run `python -m app.cli ingest fsnwg-cadre-harmonise --country AFRICA` (or POST /ingestion/run "
                  "with countries ['AFRICA']).",
    ),
    dict(
        id="wb-wdi-population", family_id="A05", name="World Bank WDI total population (SP.POP.TOTL, UN WPP-based)",
        description="Mid-year total population per country and year (persons).",
        original_provider="UN DESA Population Division and national statistical offices",
        distributing_platform="World Bank Indicators API", docs_url="https://datahelpdesk.worldbank.org/",
        modules=["M6", "M8"], access_mode="automated_api", auth_required=False, license="CC BY 4.0",
        redistribution="attribution", cadence="annual", expected_cadence_days=400, adapter_status="sample-verified",
        verification_evidence="2026-12-09: api.worldbank.org returned 54/54 countries via httpx (an earlier failure was a "
                              "curl/Schannel client quirk, not a block).",
        next_step="Run `python -m app.cli ingest wb-wdi-population --country AFRICA`. Agree the national denominator "
                  "with each NSO where it differs (A08).",
    ),
    dict(
        id="wb-pip-poverty", family_id="A06", name="World Bank PIP poverty headcount and Gini",
        description="Survey-based poverty headcount at the API's default international line (US$3.00/day, 2021 PPP) "
                    "and Gini index, by country, reporting year and reporting level.",
        original_provider="National household surveys harmonized by the World Bank", distributing_platform="PIP API",
        docs_url="https://pip.worldbank.org/api", modules=["M3", "M6", "M9"], access_mode="automated_api",
        auth_required=False, license="World Bank terms (confirm licence for PIP)", redistribution="unknown",
        cadence="several releases per year", expected_cadence_days=200, adapter_status="sample-verified",
        verification_evidence="2026-12-09: PIP CSV for all countries returned 51 of 54 African countries (no ERI, LBY, SOM).",
        next_step="Run `python -m app.cli ingest wb-pip-poverty --country AFRICA`; confirm the PIP licence.",
    ),
    dict(
        id="wb-aspire", family_id="A06",
        name="World Bank ASPIRE social protection coverage and adequacy",
        description="Share of the population (and of the poorest quintile) in households receiving social protection "
                    "or social assistance, and benefits as a share of beneficiary households' welfare, per survey "
                    "year. Structural benchmarks from household surveys, not current programme records.",
        original_provider="National household surveys analysed by the World Bank (ASPIRE)",
        distributing_platform="World Bank Indicators API (source 29)",
        docs_url="https://www.worldbank.org/en/data/datatopics/aspire", modules=["M3", "M6", "M9"],
        access_mode="automated_api", auth_required=False,
        license="World Bank terms of use (CC BY 4.0 expected; not verified)", redistribution="unknown",
        cadence="irregular (one point per household survey)", expected_cadence_days=400,
        adapter_status="sample-verified",
        verification_evidence="2026-12-12: API source 29 answered without a key; 541 values for the five indicators, "
                              "2000-2022, last updated 2025-08-25.",
        next_step="Run `python -m app.cli ingest wb-aspire --country AFRICA`; confirm the licence.",
    ),
    dict(
        id="ilostat-wages", family_id="A08",
        name="ILOSTAT monthly minimum wage and average monthly earnings of employees",
        description="Statutory monthly minimum wage and average monthly earnings of employees (both sexes), nominal "
                    "local currency, per country and year. Per-worker figures, not household income.",
        original_provider="National labour legislation and national statistical offices (compiled by the ILO)",
        distributing_platform="ILOSTAT SDMX API", docs_url="https://ilostat.ilo.org/topics/wages/",
        modules=["M3", "M6"], access_mode="automated_api", auth_required=False,
        license="ILO terms of use (CC BY 4.0 expected; not verified)", redistribution="unknown",
        cadence="annual", expected_cadence_days=400, adapter_status="sample-verified",
        verification_evidence="2026-12-12: sdmx.ilo.org answered without a key; minimum wage for 47 countries (46 "
                              "since 2018) and average earnings for 46 (38 since 2018).",
        next_step="Run `python -m app.cli ingest ilostat-wages --country AFRICA`; confirm the ILO licence.",
    ),
    dict(
        id="a08-planned", family_id="A08",
        name="National statistics and ministry systems (agreements pending)",
        original_provider="National statistical offices and ministries",
        distributing_platform="National statistics and ministry systems", modules=["M1", "M2", "M3", "M4", "M5",
                                                                                 "M6", "M9"],
        access_mode="not_yet_determined", adapter_status="planned",
        next_step="Agree national baskets, CPI, household resource series and programme records with each country "
                  "(B3).",
    ),
    dict(
        id="unicef-jme-nutrition", family_id="A04", name="UNICEF/WHO/World Bank Joint Malnutrition Estimates (SDMX)",
        description="Under-five stunting, wasting and overweight: survey estimates with confidence bounds and survey "
                    "names, plus JME modelled stunting and overweight series; survey breakdowns by sex, age band, "
                    "wealth quintile, residence and mother's education, modelled series by sex; under-five population "
                    "(UN WPP, UNICEF DM dataflow).",
        original_provider="UNICEF, WHO and World Bank (from DHS, MICS, SMART and national surveys)",
        distributing_platform="UNICEF SDMX API", docs_url="https://data.unicef.org/resources/jme/",
        modules=["M1", "M6"], access_mode="automated_api", auth_required=False,
        license="CC BY 3.0 IGO per HDX mirror (confirm on UNICEF site)", redistribution="unknown",
        cadence="annual edition", expected_cadence_days=400, adapter_status="sample-verified",
        verification_evidence="2026-12-09: SDMX NUTRITION dataflow returned survey rows for 53 countries and modelled rows "
                              "for 54.",
        next_step="Run `python -m app.cli ingest unicef-jme-nutrition --country AFRICA`.",
    ),
    dict(
        id="unicef-women-infant-nutrition", family_id="A04",
        name="UNICEF women's anaemia, infant feeding and low birthweight (SDMX)",
        description="Anaemia in women 15-49 and low birthweight (modelled, yearly); exclusive breastfeeding, minimum "
                    "dietary diversity and minimum acceptable diet of young children (surveys). Anaemia is checked "
                    "against WHO's own figure, which also fills a country and year UNICEF lacks, marked as such, "
                    "and gives the number of women.",
        original_provider="UNICEF and WHO (from DHS, MICS, SMART and national surveys)",
        distributing_platform="UNICEF SDMX API; WHO GHO OData API for the check",
        docs_url="https://data.unicef.org/topic/nutrition/", modules=["M1"], access_mode="automated_api",
        auth_required=False, license="UNICEF data terms (to confirm); WHO dataset terms for anaemia "
                                     "(https://www.who.int/about/policies/publishing/data-policy/terms-and-conditions)",
        redistribution="unknown", cadence="annual edition", expected_cadence_days=400, adapter_status="sample-verified",
        verification_evidence="2027-01-02: SDMX NUTRITION dataflow returned anaemia for 54 countries (to 2023), exclusive "
                              "breastfeeding 52, minimum dietary diversity 44, minimum acceptable diet 43, low "
                              "birthweight 38 (to 2020).",
        next_step="Loads by itself on the scheduler (scope AFRICA). Confirm UNICEF's reuse terms.",
    ),
    dict(
        id="dhs-regional-stunting", family_id="A04", name="DHS stunting by region of the country (not connected)",
        description="Child stunting by survey region. Registered only: no adapter, and no figure shown.",
        original_provider="The DHS Program and national statistical offices", distributing_platform="DHS Program API",
        docs_url="https://api.dhsprogram.com/", modules=["M1"], access_mode="automated_api", auth_required=False,
        license="DHS Program terms (to confirm)", adapter_status="planned",
        next_step="Out of scope of the Module 1 redesign. Needs a match between survey regions and admin-1 units.",
    ),
    dict(
        id="unhcr-population", family_id="A07", name="UNHCR population statistics (country of asylum)",
        description="Refugees, asylum-seekers, IDPs of concern to UNHCR and stateless persons hosted per country and year.",
        original_provider="UNHCR with governments and partners", distributing_platform="UNHCR Population API",
        docs_url="https://api.unhcr.org/docs/refugee-statistics.html", modules=["M6", "M7"],
        access_mode="automated_api", auth_required=False, license="UNHCR terms (not verified)", redistribution="unknown",
        cadence="semi-annual", expected_cadence_days=200, adapter_status="sample-verified",
        verification_evidence="2026-12-09: API returned 52 of 54 countries (no STP, SYC) with cf_type=ISO.",
        next_step="Run `python -m app.cli ingest unhcr-population --country AFRICA`; confirm reuse terms. IOM DTM "
                  "baseline IDP figures are `iom-dtm-baseline` (restricted until IOM's licence is recorded); UCDP "
                  "is `ucdp-ged`.",
    ),
    dict(
        id="ucdp-ged", family_id="A07", name="UCDP organized violence events per country and month (GED + Candidate)",
        description="Events of lethal organized violence and UCDP best-estimate deaths per member State and month: "
                    "the yearly UCDP GED release, then UCDP Candidate for the months it does not cover yet.",
        original_provider="Uppsala Conflict Data Program (UCDP), Uppsala University",
        distributing_platform="UCDP API (gedevents)", docs_url="https://ucdp.uu.se/apidocs/",
        modules=["M1", "M6", "M7"], access_mode="automated_api", auth_required=True,
        license="Creative Commons Attribution 4.0 (CC BY 4.0); cite the publications listed on "
                "https://ucdp.uu.se/downloads/", redistribution="attribution",
        cadence="monthly (Candidate, about a month behind); yearly GED release", expected_cadence_days=30,
        adapter_status="sample-verified",
        verification_evidence="2026-12-16: the downloads page lists GED 26.1 (1989-2025) and Candidate 26.0.10 "
                              "(October 2026) and 26.01.26.09 (January-September 2026), CC BY 4.0. The API "
                              "(token in FSH_UCDP_TOKEN) was in maintenance since 2026-12-14, so no live call yet; "
                              "the adapter is tested on recorded-format fixtures.",
        next_step="The first load (2026-12-16, method 1.0.0, during UCDP's API maintenance) stored zeros for 51 "
                  "member States. Method 1.1.0 asks each member State separately, refuses implausible bundles and "
                  "reloads 2010-2025 by itself on the next scheduled refresh once the API answers; M1 shows no "
                  "figure until a country's rows are all from 1.1.0.",
    ),
    dict(
        id="iom-dtm-baseline", family_id="A07",
        name="IOM DTM baseline IDP figures per member State and admin 1 (DTM API v3)",
        description="Internally displaced persons present (numPresentIdpInd) from DTM baseline assessments, per "
                    "member State and per admin-1 unit as published by DTM, latest round of each DTM operation. "
                    "Restricted: never shown publicly until IOM's data-sharing licence is recorded.",
        original_provider="International Organization for Migration (IOM), Displacement Tracking Matrix (DTM)",
        distributing_platform="DTM API v3 (dtm-apim portal)", docs_url="https://dtm.iom.int/data-and-analysis/dtm-api",
        modules=["M6", "M7"], access_mode="automated_api", auth_required=True,
        auth_note="Subscription key from https://dtm-apim-portal.iom.int/ (product API v3), set server-side as "
                  "FSH_DTM_API_KEY (Render only; not available locally). Header Ocp-Apim-Subscription-Key.",
        license="IOM DTM data-sharing licence (to be recorded); restricted until then", redistribution="restricted",
        restricted=True, cadence="per DTM operation round (monthly to yearly)", expected_cadence_days=90,
        adapter_status="planned",
        verification_evidence="2026-12-16 (documentation only; no keyed call made, the key is on the server): "
                              "https://dtm.iom.int/data-and-analysis/dtm-api says API v3 launched on the DTM "
                              "developer portal (https://dtm-apim-portal.iom.int) in August 2025, v1/v2 unmaintained, "
                              "IDP figures at admin 0, 1 and 2. IOM's client dtmapi 0.2.1 (PyPI, 2026-10-09; "
                              "github.com/Displacement-Tracking-Matrix/dtmapi) uses "
                              "https://dtmapi.iom.int/v3/displacement/{admin0,admin1,admin2,country-list,"
                              "operation-list}, header Ocp-Apim-Subscription-Key, parameters Operation / CountryName "
                              "/ Admin0Pcode (ISO3; one of the three required), Admin1Name, Admin1Pcode, "
                              "From/ToReportingDate (YYYY-MM-DD), From/ToRoundNumber; envelope {isSuccess, result, "
                              "errorMessages}, no paging; fields operation, admin0Name, admin0Pcode, admin1Name, "
                              "admin1Pcode, numPresentIdpInd, reportingDate, yearReportingDate, monthReportingDate, "
                              "roundNumber, displacementReason, numberMales, numberFemales, idpOriginAdmin1Name/Pcode, "
                              "assessmentType (example output 'BA'). No returnee figure in this API. Rate limits not "
                              "documented (the client retries 429/5xx). Terms (https://dtm.iom.int/terms-and-"
                              "conditions): no redistribution or derivative works without IOM's written permission; "
                              "citation 'International Organization for Migration (IOM), [month, year], "
                              "Displacement Tracking Matrix (DTM)' with the URL.",
        next_step="Record IOM's data-sharing licence: set FSH_DTM_LICENCE_REFERENCE (licence date and reference) and "
                  "FSH_DTM_PUBLIC_DISPLAY=true on the API host, and update this entry's licence and redistribution. "
                  "Then run `python -m app.cli ingest iom-dtm-baseline --country AFRICA` on the server (needs "
                  "FSH_DTM_API_KEY). Until the licence is recorded a run still loads, but every value stays restricted; "
                  "after recording it, re-run to flip existing rows to public. Check the first run's admin-0 totals "
                  "against DTM's published figures (v3 breakdown rows are summed).",
    ),
    dict(
        id="wfp-hdx-rainfall", family_id="A02", name="WFP subnational rainfall indicators (CHIRPS v2, HDX)",
        description="Dekadal rainfall (mm) and 1-/3-month rainfall anomalies (% of 1989-2018 average) per admin unit.",
        original_provider="Climate Hazards Center (CHIRPS v2), processed by WFP", distributing_platform="HDX",
        docs_url="https://data.humdata.org/organization/wfp", modules=["M5", "M7"], access_mode="bulk_download",
        auth_required=False, license="Creative Commons Attribution International (CC BY)", redistribution="attribution",
        cadence="dekadal (updated about every 14 days)", expected_cadence_days=20, adapter_status="sample-verified",
        verification_evidence="2026-12-09: HDX has rainfall datasets for 52 of 54 countries (no GAB, MUS).",
        next_step="Kept as the CHIRPS v2 history (1989-2018 baseline). CHIRPS v2 production ends after December "
                  "2026 and WFP has not moved these tables to v3; the current series is `chirps-v3-admin1`.",
    ),
    dict(
        id="chirps-v3-admin1", family_id="A02", name="CHIRPS v3 rainfall per admin 1 (Hub-processed rasters)",
        description="Dekadal rainfall (mm) and 1-/3-month rainfall anomalies (% of the 1991-2020 average) per "
                    "OCHA COD-AB admin-1 unit, computed by the Hub from the CHIRPS v3 dekadal rasters.",
        original_provider="Climate Hazards Center, UC Santa Barbara (CHIRPS v3)",
        distributing_platform="Source Cooperative (rasters published by WFP)",
        docs_url="https://source.coop/wfp/chirps-dekad", modules=["M5", "M7"], access_mode="bulk_download",
        auth_required=False, license="Creative Commons Attribution 4.0 (CC BY 4.0)", redistribution="attribution",
        cadence="dekadal (preliminary a few days after each dekad, final about six weeks later)",
        expected_cadence_days=10, adapter_status="sample-verified",
        verification_evidence="2026-12-15: final dekadal rasters 1981 to 2026-10 dekad 3 and preliminary rasters to "
                              "2026-12 dekad 1 answered range reads on data.source.coop; 0.05 degree global grid "
                              "(7200 x 2400, 60N-60S) as expected.",
        next_step="Loads by itself on the scheduler (scope AFRICA): first load from January 2021 in runs of 12 "
                  "dekads, repeated until current; once current, each refresh re-reads the last 7 dekads stored. Admin units and the 1991-2020 baseline are built offline by "
                  "scripts/build_chirps_admin1.py and scripts/build_chirps_lta.py.",
    ),
    dict(
        id="era5-land-admin1", family_id="A02",
        name="ERA5-Land temperature and soil moisture per admin 1 (Hub-processed monthly means)",
        description="Monthly 2 m temperature (deg C) and top-layer (0-7 cm) volumetric soil moisture per OCHA COD-AB "
                    "admin-1 unit, with anomalies against the units' 1991-2020 means, computed by the Hub from the "
                    "ERA5-Land monthly means on the CDS. Drought and heat context next to CHIRPS v3 rainfall.",
        original_provider="Copernicus Climate Change Service (C3S) / ECMWF (ERA5-Land)",
        distributing_platform="Copernicus Climate Data Store (CDS Retrieve API)",
        docs_url="https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-monthly-means",
        modules=["M5", "M7"], access_mode="automated_api", auth_required=True,
        license="Creative Commons Attribution 4.0 (CC BY 4.0); 'Contains modified Copernicus Climate Change Service "
                "information [year]'; cite https://doi.org/10.24381/cds.68d2bb30",
        redistribution="attribution",
        cadence="monthly (ERA5-Land-T ~5 days after the month; final ~2 months later)",
        expected_cadence_days=31, adapter_status="planned",
        verification_evidence="2026-12-16: the CDS catalogue entry reanalysis-era5-land-monthly-means answered "
                              "(licence CC-BY-4.0, temporal extent 1950-01 to 2026-11, updated 2026-12-06); its "
                              "Retrieve API process description lists product_type monthly_averaged_reanalysis, "
                              "variables 2m_temperature and volumetric_soil_water_layer_1, area subsetting and "
                              "data_format grib/netcdf, with async execution at /api/retrieve/v1/processes/"
                              "reanalysis-era5-land-monthly-means/execution (token in the PRIVATE-TOKEN header, as in "
                              "ECMWF's ecmwf-datastores-client). The CC-BY licence replaced the Licence to use "
                              "Copernicus Products on 2 July 2025 (ECMWF forum). No keyed call yet: the key "
                              "(FSH_CDS_API_KEY) is only on the API host; tested on synthetic fixtures.",
        next_step="A human, once: (1) log in to the CDS with the account that owns FSH_CDS_API_KEY and accept the "
                  "dataset licence (CC-BY) at the bottom of the download tab of "
                  "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-monthly-means (else HTTP 403); "
                  "(2) with the key in the environment, run `python scripts/build_era5_land_lta.py` from backend/ "
                  "(30 CDS jobs) and commit backend/app/registry/data/era5_land/lta_1991_2020.json; (3) on the API "
                  "host run `python -m app.cli ingest era5-land-admin1 --country AFRICA` (first load from January "
                  "2021 in runs of 6 months; a success promotes it to operational and the scheduler then continues "
                  "and refreshes the last 4 months each run).",
    ),
    dict(
        id="noaa-nmme-seasonal", family_id="A03",
        name="NMME seasonal outlook per admin 1 (NOAA CPC, tercile probabilities)",
        description="Probabilities of below-, near- and above-normal rainfall and temperature for the next five overlapping "
                    "three-month seasons, from NOAA's calibrated multi-model ensemble, averaged by the Hub over OCHA COD-AB "
                    "admin-1 units. An outlook, not an observation: it never triggers a watch alert.",
        original_provider="NOAA Climate Prediction Center, North American Multi-Model Ensemble (NMME)",
        distributing_platform="NOAA CPC file server", docs_url="https://www.cpc.ncep.noaa.gov/products/NMME/",
        modules=["M5", "M7"], access_mode="bulk_download", auth_required=False,
        license="Public domain (US National Weather Service, https://www.weather.gov/disclaimer); NOAA asks users to cite "
                "Kirtman et al. 2014 and to acknowledge NCEP, IRI and NCAR", redistribution="attribution",
        cadence="monthly (about the 7th or 8th)", expected_cadence_days=31, adapter_status="sample-verified",
        verification_evidence="2026-12-30: the December 2026 files were read; NOAA's published season 1, 2 and 5 maps match the "
                              "file's bands 2, 3 and 6, so band 2 is January to March 2027.",
        next_step="Loads by itself on the scheduler. The rainfall outlook's past accuracy is tested per country and season (METHODS); "
                  "the temperature outlook's is not.",
    ),
    dict(
        id="c3s-seas5-seasonal", family_id="A03",
        name="ECMWF SEAS5 seasonal outlook per admin 1 (Copernicus C3S)",
        description="Chances of below-, near- and above-normal rainfall and temperature for the next three overlapping three-month "
                    "seasons, computed by the Hub from the 51 members of ECMWF's SEAS5 against its own 1993-2016 past forecasts. A second "
                    "opinion beside NOAA's outlook: it is not calibrated, and it never triggers a watch alert.",
        original_provider="ECMWF", distributing_platform="Copernicus Climate Data Store (C3S)",
        docs_url="https://cds.climate.copernicus.eu/datasets/seasonal-monthly-single-levels",
        modules=["M5", "M7"], access_mode="api", auth_required=True,
        license="Creative Commons Attribution 4.0 (CC BY 4.0), Copernicus Climate Change Service", redistribution="attribution",
        cadence="monthly (about the 6th)", expected_cadence_days=31, adapter_status="planned",
        verification_evidence="2026-12-30: the CDS catalogue lists ECMWF system 51 for every month of 2026 and 1993-2016. No keyed call yet: "
                              "the key is only on the API host; tested on synthetic files.",
        next_step="A human, once: accept the licences on the dataset page with the CDS account that owns FSH_CDS_API_KEY, then run "
                  "`python -m app.cli ingest c3s-seas5-seasonal --country AFRICA` on the API host. It refreshes by itself afterwards.",
    ),
    dict(
        id="noaa-star-vhi", family_id="A02", name="Vegetation health per admin 1, weekly (NOAA STAR, VIIRS)",
        description="Mean Vegetation Health Index (0-100, 50 is ordinary) of each admin-1 unit and the share of its area under 35 (stress), "
                    "from NOAA's blended 4 km weekly product.",
        original_provider="NOAA/NESDIS Center for Satellite Applications and Research (STAR)", distributing_platform="NOAA STAR file server",
        docs_url="https://www.star.nesdis.noaa.gov/smcd/emb/vci/VH/index.php", modules=["M2", "M5", "M7"], access_mode="bulk_download",
        auth_required=False, license="Public domain (US NOAA); credit NOAA/NESDIS STAR", redistribution="attribution",
        cadence="weekly", expected_cadence_days=14, adapter_status="sample-verified",
        verification_evidence="2026-12-30: five weeks (25 June to 29 July 2026) loaded, 7,770 values, no errors. Country means of the area under stress "
                              "go with FAO's crop-stress index for the same weeks (correlation 0.52, 47 countries).",
        next_step="Loads by itself on the scheduler, a few weeks at a time (about 30 MB a week).",
    ),
    dict(
        id="worldpop-admin1", family_id="A05", name="WorldPop population per admin 1 (R2025A, gridded estimates)",
        description="Estimated residents of each admin-1 unit this year: the sum of WorldPop's 1 km counts, which are adjusted to the UN "
                    "national totals. Model estimates, not a census; the release is an alpha version.",
        original_provider="WorldPop, University of Southampton", distributing_platform="WorldPop data server",
        docs_url="https://hub.worldpop.org/geodata/listing?id=137", modules=["M1", "M5", "M6", "M7"], access_mode="bulk_download",
        auth_required=False, license="Creative Commons Attribution 4.0 (CC BY 4.0)", redistribution="attribution",
        cadence="yearly", expected_cadence_days=365, adapter_status="sample-verified",
        verification_evidence="2026-12-30: 777 units loaded for 2026. National sums within about 2.5% of the World Bank's population in 52 countries; "
                              "Togo is 14% higher and Senegal 10% lower.",
        next_step="Loads by itself on the scheduler.",
    ),
    dict(
        id="fao-wapor-aeti", family_id="P10", name="FAO WaPOR water use per admin 1 (actual evapotranspiration, yearly)",
        description="Water given off by soil, plants and wet leaves in a year (mm), averaged over each admin-1 unit, and as % of the unit's "
                    "own average since 2018. Water used by all land, not only crops; not a measure of how well it was used.",
        original_provider="FAO WaPOR v3", distributing_platform="FAO GISMGR (Google Cloud Storage)", docs_url="https://data.apps.fao.org/wapor",
        modules=["M2", "M5"], access_mode="bulk_download", auth_required=False,
        license="WaPOR v3 names no licence in its catalogue; treated as FAO terms, non-commercial with attribution, until FAO confirms",
        redistribution="noncommercial_attribution", cadence="yearly", expected_cadence_days=365, adapter_status="sample-verified",
        verification_evidence="2026-12-30: 2018 to 2025 loaded, 12,432 values, no errors. In 2025 the mean is 45 mm in Libya and 1,217 mm "
                              "in DR Congo. The reduced copy that is read gives the 300 m mean within 0.1% on a test area in Ethiopia.",
        next_step="Loads by itself on the scheduler. Ask FAO to confirm the licence of WaPOR v3 data.",
    ),
    dict(
        id="wb-rtfp-national", family_id="P11", name="World Bank Real Time Food Prices (national index)",
        description="Monthly national food price index and its change over 12 months. Estimates that fill gaps in market prices with machine "
                    "learning; revised every month. Observed market prices come from WFP.",
        original_provider="World Bank Development Economics Data Group", distributing_platform="OCHA HDX",
        docs_url="https://microdata.worldbank.org/index.php/catalog/4483", modules=["M3"], access_mode="bulk_download",
        auth_required=False, license="Creative Commons Attribution (CC BY)", redistribution="attribution",
        cadence="irregular on HDX (last update September 2026)", expected_cadence_days=62, adapter_status="sample-verified",
        verification_evidence="2026-12-30: the 2026 file read and loaded, 26 member States to August 2026, 416 values, no errors.",
        next_step="Loads by itself on the scheduler (one file a year, 40 to 60 MB).",
    ),
    dict(
        id="fao-asis-asi", family_id="P09", name="FAO ASIS Agricultural Stress Index (admin 1, dekadal)",
        description="Percentage of cropland area with mean Vegetation Health Index below 35 over the season to date.",
        original_provider="FAO GIEWS", distributing_platform="FAO ASIS country pages",
        docs_url="https://www.fao.org/giews/earthobservation/", modules=["M2", "M5", "M7"],
        access_mode="bulk_download", auth_required=False, license="FAO terms of use (non-commercial, attribution)",
        redistribution="noncommercial_attribution", cadence="dekadal", expected_cadence_days=20,
        adapter_status="sample-verified",
        verification_evidence="2026-12-09: season-1 dekadal CSVs exist for all 54 countries; CPV, DJI and SYC contain no rows.",
        next_step="Run `python -m app.cli ingest fao-asis-asi --country ETH`. Season 2 dekadal files are not published.",
    ),
    dict(
        id="jrc-asap-warnings", family_id="P06", name="JRC ASAP warnings and hotspots",
        original_provider="European Commission Joint Research Centre", distributing_platform="ASAP website",
        docs_url="https://agricultural-production-hotspots.ec.europa.eu/", modules=["M2", "M5", "M7"],
        access_mode="not_yet_determined", auth_required=False, adapter_status="blocked",
        blocked_reason="HTTP 403 'This url is blocked' for the site and its download page (tested 2026-12-09).",
        next_step="Ask JRC for programmatic access or an approved snapshot; use FAO ASIS (P09) meanwhile.",
    ),
]


def planned_family_datasets(families: list[dict]) -> list[dict]:
    """Every family without a concrete dataset gets a 'planned' placeholder so the catalogue is complete."""
    covered = {d["family_id"] for d in DATASETS}
    out = []
    for f in families:
        if f["id"] in covered:
            continue
        out.append(dict(
            id=f"{f['id'].lower()}-planned", family_id=f["id"], name=f"{f['name']} (dataset selection pending)",
            original_provider=f["name"], distributing_platform=f["name"], modules=f["modules"],
            access_mode="not_yet_determined", adapter_status="planned",
            next_step="Confirm current official dataset documentation, access method and permitted reuse.",
        ))
    return out
