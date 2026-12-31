"""Brief exports (HTML, PDF, DOCX, JSON, CSV) rendered from one document model.

`build_document` assembles a single dict from a brief version, its frozen evidence pack, its human review record
and (when published) its publication. Every format renders from that same dict, so the content of the outputs
cannot drift apart. Exports always carry sources, units, reference periods, assumptions, uncertainty notes and
review status.

Redistribution: claim values are Hub calculations and are always exported. A raw source value appears in the
public CSV/JSON only when the dataset's reuse terms permit redistribution (`attribution` or `open`); otherwise it
is withheld with the reason, while its provenance (dataset, release, checksum) is still listed.
"""
import csv
import html
import io
import json
import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Brief, BriefVersion, EvidencePack, Publication, User
from app.registry import policy_briefs as R
from app.services.briefs import NOTICE_RUN, PREVIOUS_RUN, evidence_runs
from app.services.review import items_for

REDISTRIBUTABLE = {"attribution", "open"}
FORMATS = {"html": (".html", "text/html; charset=utf-8"), "pdf": (".pdf", "application/pdf"),
           "docx": (".docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
           "json": (".json", "application/json"), "csv": (".csv", "text/csv; charset=utf-8")}
CLAIM_REF = re.compile(r"\s?\[(c\d+)\]")


def _names(s: Session, ids: set) -> dict:
    ids = {i for i in ids if i}
    return {u.id: u.name for u in s.scalars(select(User).where(User.id.in_(ids)))} if ids else {}


def _notice_evidence(c: dict, n: dict, path: str) -> dict:
    """The evidence row of a figure cited from a source notice: a public document, never an observation of the Hub."""
    part = n["periods"][int(path.split(".")[2])] if ".periods." in path else n.get("areas") or \
        (n.get("survey") or {}).get("fieldwork") or {}
    return dict.fromkeys(CSV_COLUMNS) | {
        "claim_id": c["id"], "claim_value": c["value"], "claim_unit": c["unit"], "run_id": NOTICE_RUN,
        "product_id": "source_notice", "method": "Transcribed from a public document and approved by a reviewer; not held "
                                                 "as data", "role": n["kind"], "iso3": n["iso3"],
        "period_start": part.get("start") or "", "period_end": part.get("end") or "", "value_used": c["value"],
        "unit": c["unit"], "evidence_type": "source_notice", "quality_flags": "", "provider": n["publisher"],
        "dataset_name": n["title"]["en"], "release_label": n.get("document_date"),
        "source_url": n["links"][0]["url"], "licence": n["rights"]}


def _previous_evidence(c: dict, prev: dict, path: str) -> dict:
    """The evidence row of a figure from the frozen comparison with the previous policy brief."""
    r = prev["rows"][int(path.split(".")[1])]
    return dict.fromkeys(CSV_COLUMNS) | {
        "claim_id": c["id"], "claim_value": c["value"], "claim_unit": c["unit"], "run_id": PREVIOUS_RUN,
        "product_id": "previous_brief", "method": "Compared with the previous published brief, like with like", "role": r["key"],
        "period_start": "", "period_end": "", "value_used": c["value"], "unit": c["unit"], "evidence_type": "comparison",
        "quality_flags": "", "provider": "ECA Food Security Hub", "dataset_name": prev["title"],
        "release_label": f"brief {prev['brief_id'][:8]} v{prev['version']}"}


def _policy_block(s: Session, b: Brief, v: BriefVersion, snap: dict, names: dict) -> dict | None:
    """What a policy brief adds to the document: the decision, the recommendations and who answers for the release."""
    if v.decision is None:
        return None
    from app.services import policy_brief as P
    from app.services.review import authors
    d = v.decision
    sign, clear = P.signoff_for(s, v), P.clearance_for(s, v)
    names = names | _names(s, {sign.signed_by if sign else None, clear.reviewer_id if clear else None})
    lines = []
    if sign:
        lines.append(f"Signed off by the author, {names.get(sign.signed_by, sign.signed_by)}, on {sign.signed_at:%Y-%m-%d}.")
    if clear:
        lines.append(f"Release authorized by {names.get(clear.reviewer_id, clear.reviewer_id)} on {clear.updated_at:%Y-%m-%d} "
                     f"({clear.checklist_version}).")
        if clear.reviewer_id in authors(s, b):
            lines.append("Cleared by its author: not independently reviewed.")
    waived = [f"{R.PRODUCTS[r['product_id']]['en']} ({r['waiver']['reason']})" for r in d["plan"] if r["waiver"]]
    if waived:
        lines.append(f"Required evidence waived: {'; '.join(waived)}.")
    prev = snap.get(PREVIOUS_RUN) or {}
    return {"decision": {k: d[k] for k in ("question", "domain", "owner", "purpose", "why_now", "stakes", "persona", "edition",
                                            "audience_layer")},
            "recommendations": v.recommendations or [], "accountability": lines, "previous_actions": prev.get("actions") or []}


def build_document(s: Session, b: Brief, v: BriefVersion, *, publication: Publication | None = None,
                   audience_scope: str = "internal", can_access_restricted: bool = False,
                   older_checks: list[str] | None = None) -> dict:
    """`older_checks`: titles of checks a cleared policy brief fails today, passed in by the caller: this function never
    runs them, because one of the checks builds this document."""
    pack = s.get(EvidencePack, v.evidence_pack_id)
    snap = pack.snapshot
    runs = {r["run_id"]: r for r in evidence_runs(snap)}
    items = items_for(s, b, v.version)
    names = _names(s, {i.reviewer_id for i in items} | {v.created_by, publication.published_by if publication else None})
    evidence, seen = [], set()
    for c in v.claims:
        for ref in c["refs"]:
            if ref["run_id"] == NOTICE_RUN:
                evidence.append(_notice_evidence(c, snap[NOTICE_RUN][int(ref["path"].split(".")[0])], ref["path"]))
                continue
            if ref["run_id"] == PREVIOUS_RUN:
                evidence.append(_previous_evidence(c, snap[PREVIOUS_RUN], ref["path"]))
                continue
            run = runs[ref["run_id"]]
            for inp in run["inputs"]:
                if (c["id"], inp["observation_id"]) in seen:
                    continue
                seen.add((c["id"], inp["observation_id"]))
                src = inp["source"]
                withheld = None
                if inp["restricted"] and not (audience_scope == "internal" and can_access_restricted):
                    withheld = "restricted record"
                elif audience_scope == "public" and src.get("redistribution") not in REDISTRIBUTABLE:
                    withheld = f"redistribution not confirmed for this source ({src.get('redistribution') or 'unknown'})"
                evidence.append({
                    "claim_id": c["id"], "claim_value": c["value"], "claim_unit": c["unit"], "run_id": run["run_id"],
                    "product_id": run["product_id"], "product_version": run["product_version"], "method": run["method"],
                    "observation_id": inp["observation_id"], "role": inp["role"], "indicator_id": inp["indicator_id"],
                    "iso3": inp["iso3"], "period_start": inp["period_start"], "period_end": inp["period_end"],
                    "value_used": None if withheld else inp["value_used"], "unit": inp["unit"],
                    "original_value": None if withheld else inp["original_value"],
                    "original_unit": inp["original_unit"], "evidence_type": inp["evidence_type"],
                    "quality_flags": ";".join(inp["quality_flags"] or []), "value_withheld_reason": withheld,
                    "provider": src["provider"], "platform": src["platform"], "dataset_id": src["dataset_id"],
                    "dataset_name": src["dataset_name"], "release_label": src["release_label"],
                    "retrieved_at": src["retrieved_at"], "checksum_sha256": src["checksum_sha256"],
                    "source_url": src["source_url"], "licence": src["license"], "redistribution": src["redistribution"],
                })
    review = [{"stage": i.stage, "section": i.target, "status": i.status,
               "reviewer": names.get(i.reviewer_id, i.reviewer_id), "responded_at": i.responded_at.isoformat()
               if i.responded_at else None, "carried_forward": bool(i.carried_forward_from)} for i in items]
    policy = _policy_block(s, b, v, snap, names)
    if policy and older_checks:
        policy["accountability"].append(f"Cleared under the checks then in force; it fails {len(older_checks)} added or tightened "
                                        f"since: {'; '.join(older_checks)}.")
    return {
        "policy": policy, "brief_id": b.id, "title": b.title, "workflow": b.workflow, "audience": b.audience,
        "geography": b.geography, "period": b.period, "version": v.version, "content_hash": v.content_hash,
        "status": {"brief_state": b.state, "published": publication is not None,
                   "publication": {"id": publication.id, "kind": publication.kind, "note": publication.note,
                                   "published_at": (publication.published_at or datetime.now(UTC)).isoformat(),
                                   "published_by": names.get(publication.published_by, publication.published_by)}
                   if publication else None,
                   "draft_notice": None if publication else "DRAFT - not reviewed for publication; not for circulation",
                   "human_review": review,
                   "automated_check": {"passed": (v.claim_check or {}).get("passed"),
                                       "problems": (v.claim_check or {}).get("problems", []),
                                       "note": "Automated checks never complete human review."}},
        "evidence_pack": {"id": pack.id, "snapshot_hash": pack.snapshot_hash, "frozen_at": pack.frozen_at.isoformat()
                          if pack.frozen_at else None},
        "generation": v.generation, "sections": v.sections, "assumptions": v.assumptions,
        "claims": [{"id": c["id"], "value": c["value"], "unit": c["unit"], "label": c.get("label"),
                    "refs": c["refs"]} for c in v.claims],
        "evidence": evidence, "audience_scope": audience_scope,
        "generated_at": datetime.now(UTC).isoformat(),
    }


# ------------------------------------------------------------------ editions of a policy brief
class DoesNotFit(ValueError):
    """The one-page note is longer than a page after every permitted cut."""


EDITIONS = ("L1", "L2", "L4")  # L3 is the full document itself
EDITION_FORMATS = ("html", "pdf", "docx")
# The cuts of the one-page note, in order: findings, recommendations, limitations, lines of the implications
ONE_PAGE_STEPS = ((3, 2, 2, 2), (3, 1, 2, 1), (2, 1, 1, 1), (1, 1, 1, 0))


def _sec(key: str, heading: str, lines: list[str]) -> dict:
    return {"key": key, "heading": heading, "body": "\n".join(x for x in lines if x)}


def _decision_section(d: dict) -> dict:
    return _sec("decision", "Decision", [d["question"], f"For: {d['owner']}" if d["owner"] else "",
                                         f"Purpose: {d['purpose']}" if d["purpose"] else "",
                                         f"Why now: {d['why_now']}" if d["why_now"] else "",
                                         f"At stake: {d['stakes']}" if d["stakes"] else ""])


def _rec_section(recs: list[dict], heading: str = "Recommendations") -> dict:
    return _sec("recommendations", heading, [
        f"{r['id']}. {r['actor']}: {r['action']} ({R.HORIZONS[r['horizon']]['en']}). Expected effect: {r['expected_effect']} "
        f"Evidence: {' '.join(f'[{i}]' for i in r['evidence']) or 'none cited'}" for r in recs])


def edition(doc: dict, layer: str, step: int = 0) -> dict:
    """The document of one audience edition. All editions draw on the same sections and citation numbers, and every
    format renders the document it is given, so no edition or format can state a different fact."""
    p = doc.get("policy")
    if not p:
        return doc
    by = {x["key"]: x for x in doc["sections"]}
    take = lambda key, n: by[key]["body"].splitlines()[:n] if key in by else []  # noqa: E731
    recs, d = p["recommendations"], _decision_section(p["decision"])
    if layer == "L3":
        out = [d, *(x for k in ("summary", "findings", "changes", "implications") if (x := by.get(k)) and x["body"]), _rec_section(recs)]
        if p["previous_actions"]:
            out.append(_sec("previous_actions", "Recommendations of the previous brief",
                            [f"{r['id']}. {r['actor']}: {r['action']}" for r in p["previous_actions"]]))
        out += [by[k] for k in ("gaps", "assumptions", "methods", "sources") if k in by]
    elif layer == "L2":
        out = [d, by["summary"], _sec("findings", "Findings", take("findings", 5)), *([by["changes"]] if "changes" in by else []),
               by["implications"], _rec_section(recs[:4]), by["gaps"], by["sources"]]
    elif layer == "L1":
        nf, nr, ng, ni = ONE_PAGE_STEPS[step]
        out = [d, _sec("findings", "What the evidence shows", take("findings", nf)),
               _sec("implications", "What it means", take("implications", ni)),
               _rec_section(recs[:nr], "Recommended action"), _sec("gaps", "What the evidence does not show", take("gaps", ng))]
    else:  # L4, the public edition: what is known and not known, without the framing or the advice
        out = [by["summary"], by["findings"], *([by["changes"]] if "changes" in by else []), by["gaps"], by["sources"]]
    return doc | {"sections": [x for x in out if x["body"]], "layer": layer, "layer_label": R.LAYERS[layer]["en"]}


def one_page(doc: dict) -> dict:
    """The L1 document, measured on the PDF and cut in stated steps until it fits. Refused if it still does not."""
    for step in range(len(ONE_PAGE_STEPS)):
        cut = edition(doc, "L1", step)
        if _pdf(cut).pages_count == 1:
            return cut
    raise DoesNotFit("the one-page note is longer than a page even with one finding and one recommendation")


# ------------------------------------------------------------------ renderers
def _status_lines(doc: dict) -> list[str]:
    st = doc["status"]
    lines = []
    if doc.get("layer") in EDITIONS:  # a short edition says who answers for it and where the full record is
        if st["draft_notice"]:
            lines.append(st["draft_notice"])
        if st["publication"]:
            lines.append(f"Published version {doc['version']} on {st['publication']['published_at'][:10]}.")
            if st["publication"]["note"]:
                lines.append(f"Notice: {st['publication']['note']}")
        return lines + doc["policy"]["accountability"] + [
            f"Numbers in brackets refer to the evidence table of the full technical brief (brief {doc['brief_id'][:8]}, "
            f"version {doc['version']})."]
    if st["draft_notice"]:
        lines.append(st["draft_notice"])
    if st["publication"]:
        p = st["publication"]
        lines.append(f"Published version {doc['version']} ({p['kind']}) on {p['published_at'][:10]} by {p['published_by']}.")
        if p["note"]:
            lines.append(f"Notice: {p['note']}")
    approved = [r for r in st["human_review"] if r["status"] == "approved"]
    lines.append(f"Human review: {len(approved)} of {len(st['human_review'])} items approved "
                 f"({', '.join(sorted({r['stage'] for r in st['human_review']})) or 'no stages'}).")
    lines.append(f"Automated claim check: {'passed' if st['automated_check']['passed'] else 'FAILED'} "
                 f"(automated checks never complete human review).")
    if doc.get("policy"):
        lines += doc["policy"]["accountability"]
    lines.append(f"Evidence pack {doc['evidence_pack']['id']} (SHA-256 {doc['evidence_pack']['snapshot_hash']}); "
                 f"content hash {doc['content_hash']}.")
    return lines


def _meta_line(doc: dict) -> str:
    kind = f"Edition: {doc['layer_label']}" if doc.get("layer") else f"Workflow: {doc['workflow']}"
    return f"Audience: {doc['audience'] or 'not specified'} | Version {doc['version']} | {kind}"


def _claim_rows(doc: dict) -> list[list[str]]:
    first = {}
    for e in doc["evidence"]:
        first.setdefault(e["claim_id"], e)
    rows = []
    for c in doc["claims"]:
        e = first.get(c["id"], {})
        rows.append([c["id"], f"{c['value']}", c["unit"] or "", e.get("product_id", ""),
                     f"{e.get('period_start', '')[:10]} to {e.get('period_end', '')[:10]}", e.get("dataset_name", ""),
                     e.get("release_label") or ""])
    return rows


CLAIM_HEAD = ["Claim", "Value", "Unit", "Product", "Input period", "Source dataset", "Release"]


def render_html(doc: dict) -> bytes:
    e = html.escape
    short = doc.get("layer") in EDITIONS

    def body(text: str) -> str:
        out = []
        for line in text.splitlines():
            line = e(line)
            line = CLAIM_REF.sub(lambda m: f" <sup>[{m.group(1)}]</sup>" if short else
                                 f' <sup><a href="#{m.group(1)}">[{m.group(1)}]</a></sup>', line)
            out.append(f"<p>{line}</p>")
        return "\n".join(out)

    banner = "".join(f"<p class='status'>{e(x)}</p>" for x in _status_lines(doc))
    sections = "".join(f"<section><h2>{e(sec['heading'])}</h2>{body(sec['body'])}</section>" for sec in doc["sections"])
    rows = "".join("<tr id='{0}'>{1}</tr>".format(e(r[0]), "".join(f"<td>{e(x)}</td>" for x in r)) for r in _claim_rows(doc))
    head = "".join(f"<th scope='col'>{e(h)}</th>" for h in CLAIM_HEAD)
    review = "".join(f"<tr><td>{e(r['stage'])}</td><td>{e(r['section'])}</td><td>{e(r['status'])}</td>"
                     f"<td>{e(r['reviewer'] or '')}</td><td>{e((r['responded_at'] or '')[:10])}</td></tr>"
                     for r in doc["status"]["human_review"])
    record = "" if short else f"""<section><h2>Evidence for each claim</h2><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>
<p class="meta">Full input records, provenance and reuse terms are in the CSV and JSON exports of this version.</p></section>
<section><h2>Review record</h2><table><thead><tr><th scope="col">Stage</th><th scope="col">Section</th><th scope="col">Status</th>
<th scope="col">Reviewer</th><th scope="col">Date</th></tr></thead><tbody>{review}</tbody></table></section>"""
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(doc['title'])}</title>
<style>
body{{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#1b2433;max-width:820px;margin:2rem auto;padding:0 1rem;line-height:1.55}}
h1{{color:#12305a;font-size:1.6rem;margin-bottom:.25rem}} h2{{color:#12305a;font-size:1.15rem;border-bottom:2px solid #00939a;padding-bottom:.2rem;margin-top:1.8rem}}
.status{{background:#eef6f7;border-left:4px solid #00939a;margin:.2rem 0;padding:.35rem .6rem;font-size:.9rem}}
table{{border-collapse:collapse;width:100%;font-size:.85rem}} th,td{{border:1px solid #c9d3df;padding:.3rem .45rem;text-align:left;vertical-align:top}}
th{{background:#12305a;color:#fff}} sup a{{color:#2a5caa;text-decoration:none}} .meta{{color:#4a5a70;font-size:.9rem}}
</style></head><body>
<header><h1>{e(doc['title'])}</h1>
<p class="meta">{e(_meta_line(doc))}</p>
{banner}</header>
<main>{sections}
{record}
</main></body></html>"""
    return page.encode("utf-8")


_LATIN1 = str.maketrans({"–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"',
                         "…": "...", "≥": ">=", "≤": "<=", "→": "->", " ": " ", "•": "-"})


def _pdf(doc: dict):
    from fpdf import FPDF
    from fpdf.enums import XPos, YPos

    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(True, margin=15)
    pdf.set_title(doc["title"])
    pdf.set_creation_date(datetime.fromisoformat(doc["generated_at"]))
    font_path = get_settings().pdf_font_path
    if font_path:
        pdf.add_font("Body", "", font_path)
        pdf.add_font("Body", "B", font_path)
        family, clean = "Body", (lambda t: t)
    else:
        family = "Helvetica"

        def clean(t: str) -> str:
            return str(t).translate(_LATIN1).encode("latin-1", "replace").decode("latin-1")

    pdf.add_page()
    w = pdf.epw

    def para(text, size=10, style="", color=(27, 36, 51)):
        pdf.set_font(family, style, size)
        pdf.set_text_color(*color)
        pdf.multi_cell(w, size * 0.5, clean(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    para(doc["title"], 16, "B", (18, 48, 90))
    para(_meta_line(doc), 9)
    pdf.ln(2)
    for line in _status_lines(doc):
        para(line, 8.5, "", (0, 90, 96))
    for sec in doc["sections"]:
        pdf.ln(3)
        para(sec["heading"], 12, "B", (18, 48, 90))
        for line in sec["body"].splitlines():
            para(line, 9.5)
    if doc.get("layer") in EDITIONS:
        return pdf
    pdf.ln(3)
    para("Evidence for each claim", 12, "B", (18, 48, 90))
    pdf.set_font(family, "", 7)
    pdf.set_text_color(27, 36, 51)
    with pdf.table(col_widths=(10, 20, 14, 26, 30, 60, 20), text_align="LEFT", line_height=3.6) as table:
        for row in [CLAIM_HEAD] + _claim_rows(doc):
            r = table.row()
            for cell in row:
                r.cell(clean(cell))
    pdf.ln(3)
    para("Review record", 12, "B", (18, 48, 90))
    for r in doc["status"]["human_review"]:
        para(f"{r['stage']} / {r['section']}: {r['status']}" + (f" by {r['reviewer']} on {(r['responded_at'] or '')[:10]}"
                                                                if r["reviewer"] else ""), 8.5)
    return pdf


def render_pdf(doc: dict) -> bytes:
    return bytes(_pdf(doc).output())


def render_docx(doc: dict) -> bytes:
    from docx import Document
    from docx.shared import Pt, RGBColor

    d = Document()
    d.core_properties.title = doc["title"]
    d.add_heading(doc["title"], level=0)
    d.add_paragraph(_meta_line(doc))
    for line in _status_lines(doc):
        p = d.add_paragraph()
        run = p.add_run(line)
        run.font.size, run.font.color.rgb = Pt(9), RGBColor(0x00, 0x5A, 0x60)
    for sec in doc["sections"]:
        d.add_heading(sec["heading"], level=1)
        for line in sec["body"].splitlines():
            d.add_paragraph(line)
    if doc.get("layer") in EDITIONS:
        buf = io.BytesIO()
        d.save(buf)
        return buf.getvalue()
    d.add_heading("Evidence for each claim", level=1)
    rows = _claim_rows(doc)
    t = d.add_table(rows=1 + len(rows), cols=len(CLAIM_HEAD))
    t.style = "Table Grid"
    for j, h in enumerate(CLAIM_HEAD):
        t.cell(0, j).text = h
    for i, row in enumerate(rows, start=1):
        for j, cell in enumerate(row):
            t.cell(i, j).text = cell
    d.add_heading("Review record", level=1)
    for r in doc["status"]["human_review"]:
        d.add_paragraph(f"{r['stage']} / {r['section']}: {r['status']}" +
                        (f" by {r['reviewer']} on {(r['responded_at'] or '')[:10]}" if r["reviewer"] else ""),
                        style="List Bullet")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def render_json(doc: dict) -> bytes:
    return json.dumps(doc, indent=2, ensure_ascii=False, default=str).encode("utf-8")


CSV_COLUMNS = ["claim_id", "claim_value", "claim_unit", "product_id", "product_version", "method", "run_id",
               "observation_id", "role", "indicator_id", "iso3", "period_start", "period_end", "value_used", "unit",
               "original_value", "original_unit", "evidence_type", "quality_flags", "value_withheld_reason",
               "provider", "platform", "dataset_id", "dataset_name", "release_label", "retrieved_at",
               "checksum_sha256", "source_url", "licence", "redistribution"]


def render_csv(doc: dict) -> bytes:
    buf = io.StringIO()
    buf.write(f"# {doc['title']} | version {doc['version']} | content hash {doc['content_hash']}\n")
    for line in _status_lines(doc):
        buf.write(f"# {line}\n")
    for a in doc["assumptions"]:
        buf.write(f"# Assumption: {a}\n")
    w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows(doc["evidence"])
    return buf.getvalue().encode("utf-8-sig")


RENDERERS = {"html": render_html, "pdf": render_pdf, "docx": render_docx, "json": render_json, "csv": render_csv}


def split_format(name: str) -> tuple[str, str]:
    """'L1-pdf' -> ('L1', 'pdf'); 'pdf' -> ('L3', 'pdf')."""
    layer, _, fmt = name.rpartition("-")
    if fmt not in FORMATS or (layer and (layer not in EDITIONS or fmt not in EDITION_FORMATS)):
        raise KeyError(name)
    return layer or "L3", fmt


def render(doc: dict, name: str) -> tuple[bytes, str, str]:
    layer, fmt = split_format(name)
    if doc.get("policy"):
        doc = one_page(doc) if layer == "L1" else edition(doc, layer)
    elif layer != "L3":
        raise KeyError(name)
    suffix, mime = FORMATS[fmt]
    return RENDERERS[fmt](doc), suffix, mime


def render_all(doc: dict) -> dict:
    names = list(FORMATS) + ([f"{x}-{f}" for x in EDITIONS for f in EDITION_FORMATS] if doc.get("policy") else [])
    return {name: render(doc, name) for name in names}
