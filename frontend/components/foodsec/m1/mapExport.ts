// Map export (PNG, PDF) in the browser: the map's SVG with its computed colours inlined, drawn on a canvas under
// its title and above its legend, source, validity notes and the UN disclaimer. A map never leaves the page
// without the disclaimer.
import { jpegToPdf } from "@/lib/pdf";

export interface ExportLegendItem {
  label: string;
  /** CSS class of a map fill (`map-s3`, `m1-ipc4` ...), or "hatch" (no value), or "circle" (graduated symbol). */
  cls: string;
  /** Graduated symbol: its radius on the map, in map units. */
  r?: number;
}
export interface ExportMeta {
  title: string;
  subtitle?: string;
  legendTitle?: string;
  legend: ExportLegendItem[];
  /** Source, validity and method lines, then the disclaimer (always last). */
  notes: string[];
  disclaimer: string;
  filename: string;
}

const STYLE_PROPS = ["fill", "fill-opacity", "stroke", "stroke-width", "stroke-opacity", "stroke-dasharray", "opacity", "stroke-linejoin", "stroke-linecap", "mix-blend-mode", "vector-effect"] as const;

function inlineStyles(src: Element, dst: Element) {
  const cs = getComputedStyle(src);
  const style = STYLE_PROPS.map((p) => `${p}:${cs.getPropertyValue(p)}`).join(";");
  dst.setAttribute("style", style);
  const a = src.children, b = dst.children;
  for (let i = 0; i < a.length && i < b.length; i++) inlineStyles(a[i], b[i]);
}

function colourOf(svg: SVGSVGElement, cls: string): string {
  const ns = "http://www.w3.org/2000/svg";
  const r = document.createElementNS(ns, "rect");
  r.setAttribute("class", `map-shape ${cls}`);
  svg.appendChild(r);
  const c = getComputedStyle(r).fill;
  svg.removeChild(r);
  return c;
}

function wrap(ctx: CanvasRenderingContext2D, text: string, maxW: number): string[] {
  const out: string[] = [];
  let line = "";
  for (const word of text.split(/\s+/)) {
    const t = line ? `${line} ${word}` : word;
    if (ctx.measureText(t).width > maxW && line) {
      out.push(line);
      line = word;
    } else line = t;
  }
  if (line) out.push(line);
  return out;
}

async function svgImage(svg: SVGSVGElement): Promise<HTMLImageElement> {
  const clone = svg.cloneNode(true) as SVGSVGElement;
  inlineStyles(svg, clone);
  clone.querySelectorAll("title, desc").forEach((n) => n.remove());
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  const [, , bw, bh] = (svg.getAttribute("viewBox") ?? "0 0 1000 1000").split(/\s+/).map(Number);
  // a zoomed-in map is exported at the full map's width, not at its (small) view box size
  const sc = Math.max(1, 905 / bw);
  const vw = Math.round(bw * sc), vh = Math.round(bh * sc);
  clone.setAttribute("width", String(vw));
  clone.setAttribute("height", String(vh));
  const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(clone)], { type: "image/svg+xml" }));
  try {
    const img = new Image();
    img.decoding = "sync";
    await new Promise<void>((ok, fail) => {
      img.onload = () => ok();
      img.onerror = () => fail(new Error("map image could not be drawn"));
      img.src = url;
    });
    return img;
  } finally {
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }
}

/** Draw the map sheet (title, map, legend, notes, disclaimer) on a white canvas. */
async function sheet(svg: SVGSVGElement, meta: ExportMeta): Promise<HTMLCanvasElement> {
  const img = await svgImage(svg);
  const W = 1600, pad = 48, mapW = 1000;
  const mapH = Math.round((img.height / img.width) * mapW);
  const c = document.createElement("canvas");
  const ctx = c.getContext("2d")!;
  const font = getComputedStyle(document.body).fontFamily || "sans-serif";
  ctx.font = `15px ${font}`;
  const noteLines = [...meta.notes, meta.disclaimer].flatMap((n) => wrap(ctx, n, W - 2 * pad));
  const rowH = (item: ExportLegendItem) => (item.cls === "circle" ? Math.max(30, 2 * Math.min(item.r ?? 9, 30) + 10) : 30);
  const legendH = 40 + meta.legend.reduce((a, item) => a + rowH(item), 0);
  const H = pad + 44 + (meta.subtitle ? 30 : 0) + 20 + Math.max(mapH, legendH) + 24 + noteLines.length * 21 + pad;
  c.width = W;
  c.height = H;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#17202e";
  ctx.textBaseline = "top";
  let y = pad;
  ctx.font = `bold 30px ${font}`;
  ctx.fillText(meta.title, pad, y, W - 2 * pad);
  y += 44;
  if (meta.subtitle) {
    ctx.font = `18px ${font}`;
    ctx.fillStyle = "#4b5563";
    ctx.fillText(meta.subtitle, pad, y, W - 2 * pad);
    y += 30;
  }
  y += 20;
  ctx.drawImage(img, pad, y, mapW, mapH);
  // legend, right of the map
  const lx = pad + mapW + 40;
  let ly = y;
  ctx.fillStyle = "#17202e";
  ctx.font = `bold 17px ${font}`;
  for (const l of wrap(ctx, meta.legendTitle ?? "", W - lx - pad)) {
    ctx.fillText(l, lx, ly);
    ly += 24;
  }
  ly += 8;
  ctx.font = `16px ${font}`;
  for (const item of meta.legend) {
    const h = rowH(item);
    const r = Math.min(item.r ?? 9, 30);
    if (item.cls === "circle") {
      ctx.beginPath();
      ctx.arc(lx + 30, ly + h / 2 - 6, r, 0, 2 * Math.PI);
      ctx.fillStyle = colourOf(svg, "m1-sym");
      ctx.fill();
      ctx.strokeStyle = "#17202e";
      ctx.stroke();
    } else if (item.cls === "hatch") {
      ctx.fillStyle = "#eef0f3";
      ctx.fillRect(lx, ly, 22, 18);
      ctx.strokeStyle = "#8a94a3";
      for (let k = -18; k < 22; k += 6) {
        ctx.beginPath();
        ctx.moveTo(lx + Math.max(k, 0), ly + Math.max(-k, 0));
        ctx.lineTo(lx + Math.min(k + 18, 22), ly + Math.min(18, 22 - k));
        ctx.stroke();
      }
    } else {
      ctx.fillStyle = colourOf(svg, item.cls);
      ctx.fillRect(lx, ly, 22, 18);
      ctx.strokeStyle = "#c7ccd4";
      ctx.strokeRect(lx, ly, 22, 18);
    }
    ctx.fillStyle = "#17202e";
    const tx = item.cls === "circle" ? lx + 70 : lx + 32;
    ctx.fillText(item.label, tx, item.cls === "circle" ? ly + h / 2 - 14 : ly + 1, W - tx - pad);
    ly += h;
  }
  y += Math.max(mapH, legendH) + 24;
  ctx.font = `15px ${font}`;
  ctx.fillStyle = "#374151";
  for (const l of noteLines) {
    ctx.fillText(l, pad, y);
    y += 21;
  }
  return c;
}

function download(blob: Blob, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

export async function exportMap(svg: SVGSVGElement, meta: ExportMeta, format: "png" | "pdf"): Promise<void> {
  const c = await sheet(svg, meta);
  if (format === "png") {
    const blob = await new Promise<Blob | null>((ok) => c.toBlob(ok, "image/png"));
    if (blob) download(blob, `${meta.filename}.png`);
    return;
  }
  const dataUrl = c.toDataURL("image/jpeg", 0.92);
  const bin = atob(dataUrl.split(",")[1]);
  const jpeg = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) jpeg[i] = bin.charCodeAt(i);
  const pdf = jpegToPdf(jpeg, c.width, c.height, meta.title);
  download(new Blob([pdf as BlobPart], { type: "application/pdf" }), `${meta.filename}.pdf`);
}
