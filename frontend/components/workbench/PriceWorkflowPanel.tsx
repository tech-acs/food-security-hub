"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { apiGet, apiRequest, type ApiResult } from "@/lib/api";
import type {
  Basket,
  BasketItem,
  BasketRunResult,
  Commodity,
  GenericRun,
  Market,
  PricePressureOutputs,
  ProductRun,
} from "@/lib/types";
import { fmtMonth, fmtNumber, fmtPercent, na } from "@/lib/format";
import { useAuth, useI18n } from "../Providers";
import { Tag } from "../StatusChip";
import { BasketKindBadge, Busy, EligibilityBlock, RunErrorBox, type RunError } from "./common";
import { PackAndBrief, type SessionRun } from "./PackAndBrief";
import { RainfallRunBox } from "../climate/RainfallRunBox";

type Result =
  | { kind: "price_change"; key: string; run: ProductRun }
  | { kind: "price_pressure"; key: string; run: GenericRun<PricePressureOutputs> }
  | { kind: "basket"; key: string; run: BasketRunResult };

function monthMinus(ym: string, n: number): string {
  const y = Number(ym.slice(0, 4));
  const m = Number(ym.slice(5, 7)) - 1 - n;
  const yy = y + Math.floor(m / 12);
  return `${yy}-${String((((m % 12) + 12) % 12) + 1).padStart(2, "0")}`;
}

export function PriceWorkflowPanel({
  countries,
  priceTypes,
  initialIso3,
}: {
  countries: { iso3: string; name: string }[];
  priceTypes: string[];
  /** Country chosen before arriving (landing page, profile); kept through sign-in via the URL. */
  initialIso3?: string;
}) {
  const { locale, t } = useI18n();
  const { auth } = useAuth();
  const token = auth?.token ?? null;

  const [iso3, setIso3] = useState(initialIso3 && countries.some((c) => c.iso3 === initialIso3) ? initialIso3 : "ETH");
  const [marketSel, setMarketSel] = useState("");
  const [commoditySel, setCommoditySel] = useState("");
  const [monthSel, setMonthSel] = useState("");
  const [refMonthSel, setRefMonthSel] = useState("");
  const [ptype, setPtype] = useState(priceTypes.includes("retail") ? "retail" : priceTypes[0] ?? "retail");
  const [basketSel, setBasketSel] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState<RunError | null>(null);
  const [results, setResults] = useState<Result[]>([]);
  const [runs, setRuns] = useState<SessionRun[]>([]);
  const [basketReload, setBasketReload] = useState(0);

  // Data keyed by the selection it was loaded for (no synchronous state resets inside effects).
  const [marketsFor, setMarketsFor] = useState<{ iso3: string; res: ApiResult<Market[]> } | null>(null);
  const [basketsFor, setBasketsFor] = useState<{ key: string; res: ApiResult<Basket[]> } | null>(null);
  const [commFor, setCommFor] = useState<{ key: string; res: ApiResult<Commodity[]> } | null>(null);

  useEffect(() => {
    let off = false;
    apiGet<Market[]>("/api/v1/markets", { iso3 }).then((res) => !off && setMarketsFor({ iso3, res }));
    return () => {
      off = true;
    };
  }, [iso3]);

  const basketKey = `${iso3}|${basketReload}`;
  useEffect(() => {
    let off = false;
    apiGet<Basket[]>("/api/v1/baskets", { iso3 }, token).then((res) => !off && setBasketsFor({ key: basketKey, res }));
    return () => {
      off = true;
    };
  }, [iso3, basketKey, token]);

  const markets = marketsFor?.iso3 === iso3 && marketsFor.res.ok ? marketsFor.res.data : null;
  const sortedMarkets = useMemo(() => (markets ? [...markets].sort((a, b) => a.name.localeCompare(b.name)) : []), [markets]);
  const market = markets
    ? markets.find((m) => m.id === marketSel) ?? [...markets].sort((a, b) => b.observations - a.observations)[0] ?? null
    : null;

  const commKey = `${iso3}|${market?.id ?? ""}`;
  useEffect(() => {
    if (!market) return;
    let off = false;
    apiGet<Commodity[]>("/api/v1/commodities", { iso3, market_id: market.id }).then((res) => !off && setCommFor({ key: commKey, res }));
    return () => {
      off = true;
    };
  }, [iso3, market, commKey]);

  const commodities = commFor?.key === commKey && commFor.res.ok ? commFor.res.data.filter((c) => c.indicator_id === "market_price") : null;
  const commodity = commodities
    ? commodities.find((c) => c.id === commoditySel) ?? [...commodities].sort((a, b) => b.observations - a.observations)[0] ?? null
    : null;
  const latestMonth = commodities?.map((c) => c.latest ?? "").sort().at(-1)?.slice(0, 7) ?? "";
  const month = monthSel || latestMonth;
  const refMonth = refMonthSel || (month ? monthMinus(month, 12) : "");

  const baskets = basketsFor?.key === basketKey && basketsFor.res.ok ? basketsFor.res.data : null;
  const basket = baskets?.find((b) => b.id === basketSel) ?? baskets?.[0] ?? null;
  const countryName = countries.find((c) => c.iso3 === iso3)?.name ?? iso3;

  function addResult(r: Result, collected: SessionRun[]) {
    setResults((prev) => [r, ...prev]);
    setRuns((prev) => [...prev, ...collected.filter((c) => !prev.some((p) => p.id === c.id))]);
  }

  async function run(kind: Result["kind"]) {
    if (!market || !month) return;
    setError(null);
    setBusy(kind);
    const period = `${month}-01`;
    if (kind === "price_change") {
      if (!commodity) return setBusy("");
      const res = await apiRequest<ProductRun>("/api/v1/products/price_change/run", {
        method: "POST",
        token,
        body: { iso3, market_id: market.id, commodity_id: commodity.id, price_type: ptype, current_period: period, reference_period: `${refMonth}-01` },
      });
      setBusy("");
      if (!res.ok) return setError({ status: res.status, message: res.message });
      addResult({ kind, key: res.data.id, run: res.data }, [
        { id: res.data.id, label: `price_change · ${commodity.name} · ${market.name} · ${refMonth} → ${month}` },
      ]);
    } else if (kind === "price_pressure") {
      if (!commodity) return setBusy("");
      const res = await apiRequest<GenericRun<PricePressureOutputs>>("/api/v1/products/price_pressure/run", {
        method: "POST",
        token,
        body: { iso3, market_id: market.id, commodity_id: commodity.id, price_type: ptype, period },
      });
      setBusy("");
      if (!res.ok) return setError({ status: res.status, message: res.message });
      addResult({ kind, key: res.data.id, run: res.data }, [
        { id: res.data.id, label: `price_pressure · ${commodity.name} · ${market.name} · ${month}` },
      ]);
    } else {
      if (!basket) {
        setBusy("");
        return setError({ status: 0, message: t("wb.noBasketSelected") });
      }
      const res = await apiRequest<BasketRunResult>("/api/v1/products/affordability/run-basket", {
        method: "POST",
        token,
        body: { basket_id: basket.id, market_id: market.id, period },
      });
      setBusy("");
      if (!res.ok) return setError({ status: res.status, message: res.message });
      addResult({ kind, key: res.data.basket_run_id, run: res.data }, [
        { id: res.data.basket_run_id, label: `basket_cost · ${basket.name} v${basket.version} · ${market.name} · ${month}` },
        { id: res.data.purchasing_power_run_id, label: `purchasing_power · ${market.name} · ${month}` },
      ]);
    }
  }

  const disabled = busy !== "" || !market || !month;

  return (
    <section className="card" aria-labelledby="wb-m3">
      <h2 id="wb-m3" style={{ marginTop: 0 }}>
        {t("wb.m3.title")}
      </h2>
      <p className="muted small">{t("wb.m3.intro")}</p>

      <div className="filters" style={{ boxShadow: "none" }}>
        <div className="field">
          <label htmlFor="m3-country">{t("common.country")}</label>
          <select
            id="m3-country"
            value={iso3}
            onChange={(e) => {
              setIso3(e.target.value);
              setMarketSel("");
              setCommoditySel("");
              setMonthSel("");
              setRefMonthSel("");
              setBasketSel("");
            }}
          >
            {countries.map((c) => (
              <option key={c.iso3} value={c.iso3}>
                {c.name} ({c.iso3})
              </option>
            ))}
          </select>
        </div>
        <div className="field field--grow">
          <label htmlFor="m3-market">{t("common.market")}</label>
          <select
            id="m3-market"
            value={market?.id ?? ""}
            disabled={!markets}
            onChange={(e) => {
              setMarketSel(e.target.value);
              setCommoditySel("");
              setMonthSel("");
              setRefMonthSel("");
            }}
          >
            {!markets ? <option value="">{t("state.loading")}</option> : null}
            {sortedMarkets.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
                {m.admin1 ? ` (${m.admin1})` : ""}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="m3-month">{t("wb.month")}</label>
          <input id="m3-month" type="month" value={month} onChange={(e) => setMonthSel(e.target.value)} />
        </div>
      </div>
      {marketsFor?.iso3 === iso3 && !marketsFor.res.ok ? (
        <RunErrorBox error={{ status: marketsFor.res.status, message: marketsFor.res.message }} />
      ) : null}
      {markets && markets.length === 0 ? <p className="state state--empty">{t("state.empty")}</p> : null}

      <div className="grid-2">
        {/* ------------------------------------------------ single-commodity products */}
        <div>
          <h3>{t("common.commodity")}</h3>
          <div className="filters" style={{ boxShadow: "none" }}>
            <div className="field field--grow">
              <label htmlFor="m3-commodity">{t("common.commodity")}</label>
              <select id="m3-commodity" value={commodity?.id ?? ""} disabled={!commodities} onChange={(e) => setCommoditySel(e.target.value)}>
                {!commodities ? <option value="">{t("state.loading")}</option> : null}
                {commodities?.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} · {fmtMonth(c.latest, locale)}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="m3-ptype">{t("common.priceType")}</label>
              <select id="m3-ptype" value={ptype} onChange={(e) => setPtype(e.target.value)}>
                {priceTypes.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="m3-ref">{t("wb.referenceMonth")}</label>
              <input id="m3-ref" type="month" value={refMonth} onChange={(e) => setRefMonthSel(e.target.value)} />
            </div>
          </div>
          <p className="chip-row">
            <button type="button" className="btn" disabled={disabled || !commodity} onClick={() => run("price_change")}>
              {t("wb.runPriceChange")}
            </button>
            <button type="button" className="btn" disabled={disabled || !commodity} onClick={() => run("price_pressure")}>
              {t("wb.runPricePressure")}
            </button>
          </p>
        </div>

        {/* ------------------------------------------------ baskets */}
        <div>
          <h3>{t("wb.baskets")}</h3>
          {!basketsFor || basketsFor.key !== basketKey ? (
            <Busy label={t("state.loading")} />
          ) : !basketsFor.res.ok ? (
            <RunErrorBox error={{ status: basketsFor.res.status, message: basketsFor.res.message }} />
          ) : basketsFor.res.data.length === 0 ? (
            <p className="state state--empty">{t("wb.basketsNone")}</p>
          ) : (
            <fieldset className="basket-list">
              <legend className="visually-hidden">{t("wb.baskets")}</legend>
              {basketsFor.res.data.map((b) => (
                <label key={b.id} className={`basket-option${basket?.id === b.id ? " basket-option--selected" : ""}`}>
                  <input type="radio" name="m3-basket" value={b.id} checked={basket?.id === b.id} onChange={() => setBasketSel(b.id)} />
                  <span>
                    <BasketKindBadge kind={b.kind} />
                    <strong style={{ display: "block" }}>
                      {b.name} · {t("wb.version")} {b.version}
                    </strong>
                    <span className="small muted">
                      {t("wb.owner")}: {b.owner_institution} · <code>{b.basket_key}</code> · {b.basis} · {b.currency}
                    </span>
                    <span className="small" style={{ display: "block" }}>
                      {b.items.map((i) => `${i.label ?? i.commodity_id} ${fmtNumber(i.quantity, locale)} ${i.unit}`).join(" · ")}
                    </span>
                    {b.source_reference ? <span className="small muted" style={{ display: "block" }}>{b.source_reference}</span> : null}
                  </span>
                </label>
              ))}
            </fieldset>
          )}
          <p>
            <button type="button" className="btn" disabled={disabled || !basket} onClick={() => run("basket")}>
              {t("wb.runBasket")}
            </button>
          </p>
          <details className="disclosure">
            <summary>{t("wb.newBasket")}</summary>
            <NewBasketForm
              key={`${iso3}|${basket?.id ?? "none"}`}
              iso3={iso3}
              template={basket}
              commodities={commodities ?? []}
              onSaved={(b) => {
                setBasketSel(b.id);
                setBasketReload((n) => n + 1);
              }}
            />
          </details>
        </div>
      </div>

      {busy ? <Busy label={t("wb.running")} /> : null}
      {error ? <RunErrorBox error={error} /> : null}

      {results.length ? (
        <div aria-live="polite">
          <h3>{t("wb.results")}</h3>
          {results.map((r) => (
            <div key={r.key} className="result-card">
              {r.kind === "price_change" ? <PriceChangeResult run={r.run} /> : null}
              {r.kind === "price_pressure" ? <PressureResult run={r.run} /> : null}
              {r.kind === "basket" ? <BasketResult run={r.run} /> : null}
            </div>
          ))}
        </div>
      ) : null}

      <details className="disclosure">
        <summary>{t("climate.wbTitle")}</summary>
        <p className="small muted">{t("climate.wbIntro")}</p>
        <RainfallRunBox
          iso3={iso3}
          countryName={countryName}
          onAdded={(r) => setRuns((prev) => (prev.some((p) => p.id === r.id) ? prev : [...prev, r]))}
        />
      </details>

      <PackAndBrief
        workflow="price_affordability"
        runs={runs}
        defaultTitle={`${countryName}: food-price review${market ? `, ${market.name}` : ""}${month ? `, ${month}` : ""}`}
        geography={{ iso3, market_id: market?.id ?? null }}
        period={{ month }}
        onClear={() => {
          setRuns([]);
          setResults([]);
        }}
      />
    </section>
  );
}

/* -------------------------------------------------------------------- results */

function RunHeader({ title, id }: { title: string; id: string }) {
  return (
    <h4 style={{ marginTop: 0 }}>
      {title} <code className="muted small">{id}</code>
    </h4>
  );
}

function PriceChangeResult({ run }: { run: ProductRun }) {
  const { locale, t } = useI18n();
  const o = run.outputs;
  return (
    <>
      <RunHeader title={t("calc.result")} id={run.id} />
      {run.eligibility.eligible && o ? (
        <>
          <p className="result-figure">{fmtPercent(o.percent_change, locale)}</p>
          <p>
            {fmtMonth(o.reference_period, locale)}: <strong>{fmtNumber(o.reference_value, locale, 2)} {o.unit}</strong> →{" "}
            {fmtMonth(o.current_period, locale)}: <strong>{fmtNumber(o.current_value, locale, 2)} {o.unit}</strong> ·{" "}
            {t("calc.formula")}: <code>{o.formula}</code>
          </p>
        </>
      ) : (
        <p className="callout__title">{t("calc.ineligible")}</p>
      )}
      <EligibilityBlock e={run.eligibility} />
    </>
  );
}

function PressureResult({ run }: { run: GenericRun<PricePressureOutputs> }) {
  const { locale, t } = useI18n();
  const o = run.outputs;
  return (
    <>
      <RunHeader title={t("wb.pressure.title")} id={run.id} />
      {run.eligibility.eligible && o ? (
        <>
          <p className="result-figure">{fmtPercent(o.anomaly_pct, locale)}</p>
          <dl className="kv small">
            <dt>{t("wb.pressure.anomaly")}</dt>
            <dd>
              {fmtNumber(o.current_value, locale, 2)} {o.unit} ({fmtMonth(o.period, locale)})
            </dd>
            <dt>{t("wb.pressure.baseline")}</dt>
            <dd>
              {fmtNumber(o.baseline_mean, locale, 2)} {o.unit}
            </dd>
            <dt>{t("wb.pressure.years")}</dt>
            <dd>{o.baseline_years.join(", ")}</dd>
            <dt>{t("calc.formula")}</dt>
            <dd>
              <code>{o.formula}</code>
            </dd>
          </dl>
          {/* Deliberately neutral styling: a watch flag prompts review, it is never an alert. */}
          <div className="callout watch-note">
            <span className="callout__icon" aria-hidden="true">
              ◎
            </span>
            <div>
              <p className="callout__title">
                {t("wb.pressure.watch")}: {o.watch_flag ? t("wb.pressure.watchMet") : t("wb.pressure.watchNotMet")} (≥{" "}
                {fmtNumber(o.watch_threshold_pct, locale)} %)
              </p>
              <p className="small">{o.rule_status}</p>
            </div>
          </div>
        </>
      ) : (
        <p className="callout__title">{t("calc.ineligible")}</p>
      )}
      <EligibilityBlock e={run.eligibility} />
    </>
  );
}

function BasketResult({ run }: { run: BasketRunResult }) {
  const { locale, t } = useI18n();
  const b = run.basket;
  const pp = run.purchasing_power;
  const def = run.basket_definition;
  return (
    <>
      <RunHeader title={t("wb.basketCost")} id={run.basket_run_id} />
      {def ? (
        <p>
          <BasketKindBadge kind={def.kind} /> <code>{def.key}</code> v{def.version} · {t("wb.owner")}: {def.owner_institution}
        </p>
      ) : null}
      {b.eligible && b.outputs ? (
        <>
          <p className="result-figure">
            {fmtNumber(b.outputs.basket_cost, locale, 2)} <span style={{ fontSize: "1.1rem" }}>{b.outputs.currency}</span>
          </p>
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("wb.items")}>
            <table className="data" aria-label={t("wb.items")}>
              <thead>
                <tr>
                  <th scope="col">{t("common.commodity")}</th>
                  <th scope="col" className="num">{t("wb.quantity")}</th>
                  <th scope="col" className="num">{t("common.value")}</th>
                  <th scope="col" className="num">{t("wb.basketCost")}</th>
                  <th scope="col">{t("evidence.panel")}</th>
                </tr>
              </thead>
              <tbody>
                {b.outputs.lines.map((l) => (
                  <tr key={l.commodity_id}>
                    <th scope="row">
                      <code>{l.commodity_id}</code>
                    </th>
                    <td className="num">
                      {fmtNumber(l.quantity, locale)} {l.unit}
                    </td>
                    <td className="num">
                      {fmtNumber(l.unit_price, locale, 2)} {l.price_unit}
                    </td>
                    <td className="num">
                      {fmtNumber(l.cost, locale, 2)} {b.outputs!.currency}
                    </td>
                    <td>
                      <Link href={`/evidence/${l.observation_id}`}>{l.observation_id.slice(0, 10)}…</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="small">
            {t("calc.formula")}: <code>{b.outputs.formula}</code> · {b.outputs.price_type}
          </p>
        </>
      ) : (
        <p className="callout__title">{t("calc.ineligible")}</p>
      )}
      <EligibilityBlock e={b} />

      <RunHeader title={t("wb.pp.title")} id={run.purchasing_power_run_id} />
      {pp.eligible && pp.outputs ? (
        <dl className="kv">
          {pp.outputs.labour_days_per_basket !== undefined ? (
            <>
              <dt>{t("wb.pp.labourDays")}</dt>
              <dd>
                <strong>{fmtNumber(pp.outputs.labour_days_per_basket, locale, 2)}</strong>
              </dd>
            </>
          ) : null}
          <dt>{t("wb.pp.basketsPerUnit")}</dt>
          <dd>{fmtNumber(pp.outputs.baskets_per_resource_unit, locale, 4)}</dd>
          <dt>{t("wb.pp.resource")}</dt>
          <dd>
            {fmtNumber(pp.outputs.resource_value, locale, 2)} {pp.outputs.currency} · {pp.outputs.resource_kind} · {pp.outputs.basis}
          </dd>
          <dt>{t("wb.pp.population")}</dt>
          <dd>{pp.outputs.population}</dd>
          <dt>{t("wb.nonFood")}</dt>
          <dd>{pp.outputs.non_food_assumption}</dd>
          <dt>{t("calc.formula")}</dt>
          <dd>
            <code>{pp.outputs.formula}</code>
          </dd>
        </dl>
      ) : (
        <div className="callout callout--critical">
          <span className="callout__icon" aria-hidden="true">
            ✕
          </span>
          <div>
            <p className="callout__title">{t("wb.pp.ineligible")}</p>
            <dl className="kv small">
              <dt>{t("wb.pp.fallback")}</dt>
              <dd>
                <code>{pp.fallback ?? na(locale)}</code>
              </dd>
              <dt>{t("wb.pp.languageRule")}</dt>
              <dd>{pp.language_rule ?? na(locale)}</dd>
            </dl>
          </div>
        </div>
      )}
      <EligibilityBlock e={pp} />
    </>
  );
}

/* -------------------------------------------------------------------- new basket version */

function NewBasketForm({
  iso3,
  template,
  commodities,
  onSaved,
}: {
  iso3: string;
  template: Basket | null;
  commodities: Commodity[];
  onSaved: (b: Basket) => void;
}) {
  const { t } = useI18n();
  const { auth } = useAuth();
  const [key, setKey] = useState(template?.basket_key ?? `${iso3.toLowerCase()}-analyst-basket`);
  const [name, setName] = useState(template?.name ?? "");
  const [kind, setKind] = useState(template?.kind ?? "analyst_illustrative");
  const [basis, setBasis] = useState(template?.basis ?? "per_household_per_month");
  const [hh, setHh] = useState(template?.household_size ? String(template.household_size) : "");
  const [currency, setCurrency] = useState(template?.currency ?? "");
  const [owner, setOwner] = useState(template?.owner_institution ?? "");
  const [sourceRef, setSourceRef] = useState(template?.source_reference ?? "");
  const [nonFood, setNonFood] = useState(template?.non_food_assumption ?? "");
  const [items, setItems] = useState<BasketItem[]>(
    template?.items.map((i) => ({ ...i })) ?? [{ commodity_id: commodities[0]?.id ?? "", quantity: 1, unit: "kg" }],
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<RunError | null>(null);
  const [saved, setSaved] = useState<Basket | null>(null);

  const setItem = (i: number, patch: Partial<BasketItem>) => setItems((prev) => prev.map((it, j) => (j === i ? { ...it, ...patch } : it)));
  const commodityOptions = Array.from(new Map([...commodities.map((c) => [c.id, c.name] as const), ...items.map((i) => [i.commodity_id, i.label ?? i.commodity_id] as const)]).entries());

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const res = await apiRequest<Basket>("/api/v1/baskets", {
      method: "POST",
      token: auth?.token,
      body: {
        basket_key: key,
        name,
        iso3,
        kind,
        basis,
        household_size: hh ? Number(hh) : null,
        currency: currency.toUpperCase(),
        items: items.map((i) => ({ commodity_id: i.commodity_id, quantity: Number(i.quantity), unit: i.unit, label: i.label })),
        owner_institution: owner,
        source_reference: sourceRef || null,
        non_food_assumption: nonFood || null,
      },
    });
    setBusy(false);
    if (!res.ok) return setError({ status: res.status, message: res.message });
    setSaved(res.data);
    onSaved(res.data);
  }

  const id = (s: string) => `nb-${s}`;
  return (
    <form onSubmit={submit} className="basket-form">
      <p className="small muted">{t("wb.newBasketIntro")}</p>
      <div className="filters" style={{ boxShadow: "none" }}>
        <div className="field">
          <label htmlFor={id("key")}>{t("wb.basketKey")}</label>
          <input id={id("key")} type="text" required pattern="[a-z0-9\-_.]{3,80}" value={key} onChange={(e) => setKey(e.target.value)} />
        </div>
        <div className="field field--grow">
          <label htmlFor={id("name")}>{t("wb.basketName")}</label>
          <input id={id("name")} type="text" required value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor={id("kind")}>{t("wb.kind")}</label>
          <select id={id("kind")} value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="official_meb">{t("wb.kind.official_meb")}</option>
            <option value="analyst_illustrative">{t("wb.kind.analyst_illustrative")}</option>
            <option value="programme">{t("wb.kind.programme")}</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor={id("basis")}>{t("wb.basis")}</label>
          <select id={id("basis")} value={basis} onChange={(e) => setBasis(e.target.value)}>
            <option value="per_household_per_month">per_household_per_month</option>
            <option value="per_person_per_month">per_person_per_month</option>
            <option value="other">other</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor={id("hh")}>{t("wb.householdSize")}</label>
          <input id={id("hh")} type="text" inputMode="decimal" value={hh} onChange={(e) => setHh(e.target.value)} size={5} />
        </div>
        <div className="field">
          <label htmlFor={id("cur")}>{t("wb.currency")}</label>
          <input id={id("cur")} type="text" required pattern="[A-Za-z]{3}" value={currency} onChange={(e) => setCurrency(e.target.value)} size={5} />
        </div>
        <div className="field field--grow">
          <label htmlFor={id("owner")}>{t("wb.owner")}</label>
          <input id={id("owner")} type="text" required value={owner} onChange={(e) => setOwner(e.target.value)} />
        </div>
        <div className="field field--grow">
          <label htmlFor={id("src")}>{t("wb.sourceRef")}</label>
          <input id={id("src")} type="text" value={sourceRef} onChange={(e) => setSourceRef(e.target.value)} />
        </div>
        <div className="field field--grow">
          <label htmlFor={id("nf")}>{t("wb.nonFood")}</label>
          <input id={id("nf")} type="text" value={nonFood} onChange={(e) => setNonFood(e.target.value)} />
        </div>
      </div>
      <fieldset className="items-fieldset">
        <legend>{t("wb.items")}</legend>
        {items.map((it, i) => (
          <div key={i} className="filters" style={{ boxShadow: "none", marginBottom: "0.5rem" }}>
            <div className="field field--grow">
              <label htmlFor={id(`c${i}`)}>{t("common.commodity")}</label>
              <select id={id(`c${i}`)} value={it.commodity_id} onChange={(e) => setItem(i, { commodity_id: e.target.value })}>
                {commodityOptions.map(([cid, cname]) => (
                  <option key={cid} value={cid}>
                    {cname} ({cid})
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor={id(`q${i}`)}>{t("wb.quantity")}</label>
              <input id={id(`q${i}`)} type="text" inputMode="decimal" required size={6} value={String(it.quantity)} onChange={(e) => setItem(i, { quantity: e.target.value as unknown as number })} />
            </div>
            <div className="field">
              <label htmlFor={id(`u${i}`)}>{t("common.unit")}</label>
              <input id={id(`u${i}`)} type="text" required size={5} value={it.unit} onChange={(e) => setItem(i, { unit: e.target.value })} />
            </div>
            <button type="button" className="btn btn--secondary" disabled={items.length <= 1} onClick={() => setItems((p) => p.filter((_, j) => j !== i))}>
              {t("wb.removeItem")}
            </button>
          </div>
        ))}
        <button
          type="button"
          className="btn btn--secondary"
          disabled={items.length >= 40}
          onClick={() => setItems((p) => [...p, { commodity_id: commodities[0]?.id ?? "", quantity: 1, unit: "kg" }])}
        >
          + {t("wb.addItem")}
        </button>
      </fieldset>
      <p style={{ marginTop: "0.75rem" }}>
        <button type="submit" className="btn" disabled={busy}>
          {busy ? t("wb.running") : t("wb.saveBasket")}
        </button>
      </p>
      {error ? <RunErrorBox error={error} /> : null}
      {saved ? (
        <p role="status" className="small">
          ✓ {t("wb.saved")}: <code>{saved.basket_key}</code> v{saved.version} <Tag>{saved.id}</Tag>
        </p>
      ) : null}
    </form>
  );
}
