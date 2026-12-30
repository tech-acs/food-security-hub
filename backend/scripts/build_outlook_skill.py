"""Test NOAA's NMME below-normal rainfall forecast against CHIRPS v3 rainfall, per country, season and lead.

The rules below were fixed on 2026-12-30, before any score was computed. Change them only with a new version number.

Forecasts (NOAA's calibrated probabilities, the product the Hub shows):
- development: NOAA's re-run forecasts ("historical", ensemble mean) for issue years 1991-2018. NOAA does not say
  whether their calibration leaves out the year it forecasts, so this part alone could flatter them;
- confirmation: the forecasts NOAA really issued, 2019 onwards. The two parts share no year.
Observations: the admin-1 three-month totals of CHIRPS v3 (final dekads), the Hub's own unit means. A season is below, near
or above normal by the unit's own terciles of 1991-2020 (NOAA's base period). Units whose normal is under 30 mm in the season
are left out (dry season), as they are in the outlook itself.

Scores: ranked probability score (RPS) against the one-third-each forecast. A country's score in one year is the mean over
its units weighted by area; the year is the unit of testing, because the units of one season are strongly correlated.

A country, season and lead has `confirmed` skill when all four hold:
1. development RPSS is at least 2%;
2. one-sided paired sign-flip test over the development years, Benjamini-Hochberg p < 0.05 over every country and season
   tested at that lead;
3. development ROC area for "below normal" is at least 0.60;
4. confirmation RPSS is above 0, on at least 5 years.
`not_confirmed` means one of them fails; `not_tested` means under 20 development years, under 5 confirmation years, or
under half of the country's area outside its dry season.

    python scripts/build_outlook_skill.py fetch     # about an hour the first time; resumes
    python scripts/build_outlook_skill.py score     # writes app/registry/data/nmme_skill.json
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

import httpx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.adapters import chirps3, nmme  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "data" / "cache"
FC, LTA = ROOT / "nmme-skill", ROOT / "chirps3-lta"
DEVELOPMENT, FIRST_REAL = range(1991, 2019), 2019
HIST = "https://ftp.cpc.ncep.noaa.gov/NMME/prob/historical/{m:02d}0100/ENSMEAN.prate.{y}{m:02d}.prob.adj.seas.nc"
HEADER, BAND = 3352, 181 * 360 * 4  # classic netCDF, big-endian floats: above, normal, below, seven bands each


def fetch_forecast(client: httpx.Client, issue: date) -> str:
    """The unit means of (below, normal, above) for the five seasons of one issue, cached as (5, 3, unit)."""
    out = FC / f"{issue:%Y%m}.npy"
    if out.exists():
        return "cached"
    url = HIST.format(y=issue.year, m=issue.month) if issue.year < FIRST_REAL else nmme.file_url("prate", issue)
    head = client.get(url, headers={"Range": f"bytes=0-{HEADER - 1}"})
    if head.status_code == 404:
        return "absent"
    head.raise_for_status()
    h = head.content
    lat, target = np.frombuffer(h[2596:3320], ">f4"), np.frombuffer(h[3320:3348], ">f4")
    first = (issue.year - 1960) * 12 + issue.month - 1
    if len(h) != HEADER or h[:4] != b"CDF\x01" or [round(float(x)) for x in target] != list(range(first, first + 7)) \
            or np.frombuffer(h[1156:2596], ">f4").tolist() != list(range(360)) or abs(lat[1] - lat[0]) != 1:
        raise ValueError(f"unexpected layout in {url}")
    south, north = -36, 39
    rows = np.nonzero((lat >= south) & (lat <= north))[0]
    r0, r1 = int(rows[0]), int(rows[-1]) + 1
    fields = np.full((5, 3, 181, 360), np.nan)
    for v, k in ((0, 2), (2, 0)):  # above and below are read; the middle is what is left of 1
        a = HEADER + v * 7 * BAND + BAND + r0 * 1440  # from the second band (NOAA's season 1) ...
        b = HEADER + v * 7 * BAND + 5 * BAND + r1 * 1440  # ... to the sixth
        spans = [(a + n * BAND, a + n * BAND + (r1 - r0) * 1440) for n in range(5)]
        r = client.get(url, headers={"Range": "bytes=" + ",".join(f"{x}-{y - 1}" for x, y in spans)})
        r.raise_for_status()
        assert spans[-1][1] == b
        for n, part in enumerate(parts(r, spans)):
            got = np.frombuffer(part, ">f4").reshape(r1 - r0, 360).astype("float64")
            got[(got < -0.001) | (got > 1.001)] = np.nan
            fields[n, k, np.round(90 - lat[r0:r1]).astype(int)] = got
    fields[:, 1] = 1 - fields[:, 0] - fields[:, 2]
    w = nmme.load_weights()
    res = np.full((5, 3, w["size"]), np.nan, dtype="float32")
    for n in range(5):
        means, share = nmme.unit_means(fields[n], w)
        means[:, ~(share >= nmme.MIN_VALID_SHARE)] = np.nan
        res[n] = means
    tmp = out.with_suffix(".part.npy")
    np.save(tmp, res)
    tmp.replace(out)
    return "read"


def parts(r: httpx.Response, spans) -> list[bytes]:
    """The bodies of a multipart/byteranges answer, checked against what was asked for."""
    kind = r.headers.get("content-type", "")
    if r.status_code != 206 or "multipart/byteranges" not in kind:
        raise ValueError(f"no partial answer ({r.status_code}, {kind})")
    out, body, at = [], r.content, 0
    for x, y in spans:
        want = f"bytes {x}-{y - 1}/".encode()
        i = body.index(want, at)
        i = body.index(b"\r\n\r\n", i) + 4
        out.append(body[i:i + y - x])
        at = i + y - x
        if len(out[-1]) != y - x:
            raise ValueError("a part is cut short")
    return out


def dekad_file(d: date) -> Path:
    return LTA / f"{chirps3.load_units()['checksum']}_{d:%Y%m%d}.npy"


def fetch_dekad(d: date) -> str:
    f = dekad_file(d)
    if f.exists():
        return "cached"
    u = chirps3.load_units()
    mean, _ = chirps3.zonal_means(chirps3.read_window(chirps3.raster_url(d)), u["zones"], len(u["units"]))
    tmp = f.with_suffix(".part.npy")
    np.save(tmp, mean)
    tmp.replace(f)
    return "read"


def fetch(last: date) -> None:
    FC.mkdir(parents=True, exist_ok=True)
    nmme.load_weights()
    issues = [date(y, m, 1) for y in range(DEVELOPMENT[0], last.year + 1) for m in range(1, 13) if date(y, m, 1) <= last]
    rain = chirps3.dekads(date(DEVELOPMENT[0], 1, 1), nmme.add_months(last, -1).replace(day=30))
    t0, tally, failed = time.time(), {}, []

    def retry(name, fn, *a):
        for i in range(4):
            try:
                return name, fn(*a)
            except Exception as e:  # noqa: BLE001 - a slow public server; the last error is reported
                err = f"{type(e).__name__}: {str(e)[:120]}"
                time.sleep(3 * (i + 1))
        return name, "failed " + err

    with httpx.Client(timeout=120, follow_redirects=True, limits=httpx.Limits(max_connections=6)) as c, \
            ThreadPoolExecutor(6) as noaa, ThreadPoolExecutor(4) as chc:
        jobs = [noaa.submit(retry, f"nmme {i:%Y-%m}", fetch_forecast, c, i) for i in issues]
        jobs += [chc.submit(retry, f"chirps {d}", fetch_dekad, d) for d in rain]
        for n, j in enumerate(as_completed(jobs), 1):
            name, what = j.result()
            tally[(name.split()[0], what.split()[0])] = tally.get((name.split()[0], what.split()[0]), 0) + 1
            if what.startswith(("failed", "absent")):
                failed.append(f"{name}: {what}")
            if what == "read" and n % 25 == 0:
                print(f"{time.time() - t0:.0f}s", tally, flush=True)
    print("done", round(time.time() - t0), "s", tally, "\n" + "\n".join(failed[:20]), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["fetch", "score"])
    ap.add_argument("--last", type=date.fromisoformat, default=date(2026, 12, 1), help="newest issue month")
    a = ap.parse_args()
    if a.step == "fetch":
        fetch(a.last)
    else:
        from app.analytics.outlook_skill import build
        res = build(a.last)
        out = Path(nmme.__file__).resolve().parents[1] / "registry" / "data" / "nmme_skill.json"
        out.write_text(json.dumps(res, separators=(",", ":"), sort_keys=True), encoding="utf-8")
        print(out, out.stat().st_size, res["summary"])


if __name__ == "__main__":
    main()
