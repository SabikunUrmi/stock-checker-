import { Fragment, type ReactNode } from "react";

/** Minimal, safe markdown: paragraphs, headings, bullet/numbered lists, tables, **bold**, `code`.
 *  Produces React elements only (no innerHTML), so model output can never inject markup. */
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("`") && part.endsWith("`")) return <code key={i} className="rounded bg-ink-100 px-1 py-0.5 text-[0.85em]">{part.slice(1, -1)}</code>;
    return <Fragment key={i}>{part}</Fragment>;
  });
}

const isTableSep = (l: string) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(l);
const cells = (l: string) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

export function Markdown({ text }: { text: string }) {
  const lines = text.replace(/\r/g, "").split("\n");
  const out: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    if (line.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      const head = cells(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) rows.push(cells(lines[i++]));
      out.push(
        <div key={out.length} className="my-2 overflow-x-auto"><table className="w-full text-left text-sm"><thead className="border-b border-ink-200 text-xs uppercase text-ink-500"><tr>{head.map((h, k) => <th key={k} className="px-2 py-1 font-medium">{inline(h)}</th>)}</tr></thead>
          <tbody className="divide-y divide-ink-100">{rows.map((r, k) => <tr key={k}>{r.map((c, j) => <td key={j} className="tabular px-2 py-1">{inline(c)}</td>)}</tr>)}</tbody></table></div>,
      );
      continue;
    }
    const h = line.match(/^(#{1,4})\s+(.*)/);
    if (h) { out.push(<p key={out.length} className="mb-1 mt-3 font-semibold text-ink-900">{inline(h[2])}</p>); i++; continue; }
    if (/^\s*[-*•]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*[-*•]\s+/, ""));
      out.push(<ul key={out.length} className="my-1.5 list-disc space-y-0.5 pl-5">{items.map((t, k) => <li key={k}>{inline(t)}</li>)}</ul>);
      continue;
    }
    if (/^\s*\d+[.)]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*\d+[.)]\s+/, ""));
      out.push(<ol key={out.length} className="my-1.5 list-decimal space-y-0.5 pl-5">{items.map((t, k) => <li key={k}>{inline(t)}</li>)}</ol>);
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|\s*[-*•]\s|\s*\d+[.)]\s)/.test(lines[i]) && !(lines[i].includes("|") && lines[i + 1] && isTableSep(lines[i + 1]))) para.push(lines[i++]);
    out.push(<p key={out.length} className="my-1.5">{inline(para.join(" "))}</p>);
  }
  return <div className="text-sm leading-relaxed text-ink-800">{out}</div>;
}
