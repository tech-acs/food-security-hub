// A one-page PDF holding one JPEG image (the exported map with its title, legend, notes and the UN disclaimer).
// No dependency: JPEG data goes into the file as it is (DCTDecode), so the PDF is a few objects and an xref table.
// Pure and import-free, so `npm test` can load it directly.

const enc = new TextEncoder();

/** PDF text string: ASCII kept, everything else escaped as octal UTF-16 is not needed for an Info title. */
function pdfString(s: string): string {
  const ascii = s.replace(/[^\x20-\x7e]/g, "?");
  return `(${ascii.replace(/([\\()])/g, "\\$1")})`;
}

/**
 * Build a single-page PDF (A4 landscape, 842 x 595 pt) with the JPEG centred inside 24 pt margins.
 * `jpeg` is the raw JPEG file, `width`/`height` its pixel size.
 */
export function jpegToPdf(jpeg: Uint8Array, width: number, height: number, title: string): Uint8Array {
  const W = 842, H = 595, M = 24;
  const k = Math.min((W - 2 * M) / width, (H - 2 * M) / height);
  const w = +(width * k).toFixed(2), h = +(height * k).toFixed(2);
  const x = +((W - w) / 2).toFixed(2), y = +((H - h) / 2).toFixed(2);
  const content = `q ${w} 0 0 ${h} ${x} ${y} cm /Im0 Do Q`;
  const chunks: Uint8Array[] = [];
  const offsets: number[] = [];
  let size = 0;
  const push = (b: Uint8Array | string) => {
    const u = typeof b === "string" ? enc.encode(b) : b;
    chunks.push(u);
    size += u.length;
  };
  const obj = (n: number, body: (string | Uint8Array)[]) => {
    offsets[n] = size;
    push(`${n} 0 obj\n`);
    body.forEach(push);
    push("\nendobj\n");
  };
  push("%PDF-1.4\n%\xe2\xe3\xcf\xd3\n");
  obj(1, ["<< /Type /Catalog /Pages 2 0 R >>"]);
  obj(2, ["<< /Type /Pages /Kids [3 0 R] /Count 1 >>"]);
  obj(3, [`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${W} ${H}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>`]);
  obj(4, [`<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>\nstream\n`, jpeg, "\nendstream"]);
  obj(5, [`<< /Length ${enc.encode(content).length} >>\nstream\n${content}\nendstream`]);
  obj(6, [`<< /Title ${pdfString(title)} /Producer (ECA Food Security Hub) >>`]);
  const xref = size;
  push(`xref\n0 7\n0000000000 65535 f \n`);
  for (let n = 1; n <= 6; n++) push(`${String(offsets[n]).padStart(10, "0")} 00000 n \n`);
  push(`trailer\n<< /Size 7 /Root 1 0 R /Info 6 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
  const out = new Uint8Array(size);
  let at = 0;
  for (const c of chunks) {
    out.set(c, at);
    at += c.length;
  }
  return out;
}
