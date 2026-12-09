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
        next_step="Request an IPC API key (FSH_IPC_API_KEY). Cadre Harmonisé results need a separate source.",
    ),
    dict(
        id="wb-wdi-population", family_id="A05", name="World Bank WDI total population (SP.POP.TOTL, UN WPP-based)",
        original_provider="UN DESA Population Division and national statistical offices",
        distributing_platform="World Bank Indicators API", docs_url="https://datahelpdesk.worldbank.org/",
        modules=["M6", "M8"], access_mode="automated_api", auth_required=False, license="CC BY 4.0",
        redistribution="attribution", adapter_status="blocked",
        blocked_reason="TLS session failed from the development host (server requested renegotiation, 2026-12-09).",
        next_step="Retest from the deployment network, or use the UN WPP bulk CSV as an approved snapshot.",
    ),
    dict(
        id="wb-pip-poverty", family_id="A06", name="World Bank Poverty and Inequality Platform API",
        original_provider="World Bank", distributing_platform="PIP API",
        modules=["M3", "M6", "M9"], access_mode="automated_api", auth_required=False, license="CC BY 4.0",
        redistribution="attribution", adapter_status="blocked",
        blocked_reason="TLS session failed from the development host (2026-12-09).",
        next_step="Retest from the deployment network.",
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
