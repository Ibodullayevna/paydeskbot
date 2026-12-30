import { type ReactNode, useId, useLayoutEffect, useRef, useState } from "react";
import { compact, money } from "../lib/format";
import type { Currency } from "../lib/types";

/**
 * Charts only draw values the server already calculated. Amounts become numbers here for pixel positions;
 * every figure shown as text comes from the original decimal string.
 */
export interface Serie {
  label: string;
  color: string;
  values: string[];
}

const HEIGHT = 200;
const TOP = 12;
const BOTTOM = 24;
const LEFT = 62;

function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry?.contentRect.width ?? 0));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

/** Round axis limits that contain zero and all values. */
function axis(values: number[]) {
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values);
  const rough = (high - low || 1) / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((n) => n * power).find((n) => n >= rough) ?? 10 * power;
  const start = Math.floor(low / step) * step;
  const ticks: number[] = [];
  for (let tick = start; ticks.length < 12; tick += step) {
    ticks.push(tick);
    if (tick >= high) break;
  }
  return { ticks, min: start, max: ticks.at(-1) ?? 1 };
}

interface TimeChartProps {
  kind: "columns" | "line";
  title: string;
  labels: string[];
  series: Serie[];
  currency: Currency;
}

/** Values over time: grouped columns or lines, with a tooltip for the pointed period and a table view. */
export function TimeChart({ kind, title, labels, series, currency }: TimeChartProps) {
  const [ref, width] = useWidth();
  const [active, setActive] = useState<number | null>(null);
  const tipId = useId();
  const numbers = series.map((item) => item.values.map(Number));
  const { ticks, min, max } = axis(numbers.flat());
  const plot = Math.max(width - LEFT, 0);
  const slot = plot / Math.max(labels.length, 1);
  const y = (value: number) => TOP + ((max - value) / (max - min)) * (HEIGHT - TOP - BOTTOM);
  const x = (index: number) => LEFT + slot * (index + 0.5);
  const bar = Math.max(Math.min((slot * 0.7 - 2 * (series.length - 1)) / series.length, 24), 1.5);
  const every = Math.max(Math.ceil(56 / Math.max(slot, 1)), 1);

  const point = (clientX: number, box: DOMRect) => {
    const index = Math.floor((clientX - box.left - LEFT) / slot);
    setActive(index >= 0 && index < labels.length ? index : null);
  };

  return (
    <Figure title={title} series={series} table={{ head: ["Davr", ...series.map((item) => item.label)], rows: labels.map((label, index) => [label, ...series.map((item) => money(item.values[index] ?? "0", currency))]) }}>
      <div ref={ref} className="relative">
        {width > 0 && (
          <svg width={width} height={HEIGHT} role="img" aria-label={title} tabIndex={0} aria-describedby={tipId} className="block touch-pan-y"
            onPointerMove={(event) => point(event.clientX, event.currentTarget.getBoundingClientRect())}
            onPointerDown={(event) => point(event.clientX, event.currentTarget.getBoundingClientRect())}
            onPointerLeave={() => setActive(null)} onBlur={() => setActive(null)}
            onKeyDown={(event) => {
              const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
              if (step) {
                event.preventDefault();
                setActive((now) => Math.min(Math.max((now ?? labels.length - 1) + (now === null ? 0 : step), 0), labels.length - 1));
              }
            }}>
            {ticks.map((tick) => (
              <g key={tick}>
                <line x1={LEFT} x2={width} y1={y(tick)} y2={y(tick)} stroke="var(--line)" strokeWidth={1} />
                <text x={LEFT - 8} y={y(tick) + 4} textAnchor="end" fontSize={11} fill="var(--muted)">{compact(tick)}</text>
              </g>
            ))}
            {active !== null && <rect x={x(active) - slot / 2} y={TOP} width={slot} height={HEIGHT - TOP - BOTTOM} fill="var(--muted)" opacity={0.1} />}
            {labels.map((label, index) => (labels.length - 1 - index) % every === 0 && (
              <text key={index} x={x(index) + 22 > width ? width : x(index)} y={HEIGHT - 6} textAnchor={x(index) + 22 > width ? "end" : "middle"} fontSize={11} fill="var(--muted)">{label}</text>
            ))}
            {kind === "columns" && numbers.map((values, s) => values.map((value, index) => value !== 0 && (
              <path key={`${s}-${index}`} fill={series[s]?.color}
                d={column(x(index) - (series.length * (bar + 2) - 2) / 2 + s * (bar + 2), y(0), bar, y(value))} />
            )))}
            {kind === "line" && numbers.map((values, s) => (
              <g key={s}>
                <polyline fill="none" stroke={series[s]?.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round"
                  points={values.map((value, index) => `${x(index)},${y(value)}`).join(" ")} />
                {values.map((value, index) => (index === values.length - 1 || index === active) && (
                  <circle key={index} cx={x(index)} cy={y(value)} r={4.5} fill={series[s]?.color} stroke="var(--surface)" strokeWidth={2} />
                ))}
              </g>
            ))}
          </svg>
        )}
        <div id={tipId} aria-live="polite">
          {active !== null && (
            <div className="pointer-events-none absolute top-0 z-10 rounded-lg border border-line bg-surface px-3 py-2 text-sm"
              style={x(active) > width / 2 ? { right: width - x(active) + slot / 2 + 6 } : { left: x(active) + slot / 2 + 6 }}>
              <p className="text-muted">{labels[active]}</p>
              {series.map((item) => (
                <p key={item.label} className="flex items-center gap-2 whitespace-nowrap">
                  <Swatch color={item.color} /> {item.label} <b className="money ml-auto pl-3">{money(item.values[active] ?? "0", currency)}</b>
                </p>
              ))}
            </div>
          )}
        </div>
      </div>
    </Figure>
  );
}

/** A column with a rounded data end and a square baseline, for positive and negative values. */
function column(left: number, base: number, width: number, end: number): string {
  const radius = Math.min(4, width / 2, Math.abs(base - end));
  const turn = end < base ? radius : -radius;
  return `M${left},${base} V${end + turn} Q${left},${end} ${left + radius},${end} H${left + width - radius} Q${left + width},${end} ${left + width},${end + turn} V${base} Z`;
}

/** Ranked amounts as horizontal bars, each labelled with its exact value. */
export function RankChart({ title, rows, currency, color = "var(--series-1)" }: { title: string; currency: Currency; rows: { label: string; value: string }[]; color?: string }) {
  const top = Math.max(...rows.map((row) => Number(row.value)), 1);
  return (
    <ul aria-label={title} className="space-y-3">
      {rows.map((row) => (
        <li key={row.label}>
          <div className="flex justify-between gap-3 text-sm">
            <span className="min-w-0 wrap-anywhere">{row.label}</span>
            <b className="money">{money(row.value, currency)}</b>
          </div>
          <div className="mt-1 h-2.5 rounded-r bg-line/50" aria-hidden>
            <div className="h-full rounded-r" style={{ width: `${Math.max((Number(row.value) / top) * 100, 0)}%`, background: color }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

const Swatch = ({ color }: { color: string }) => <span aria-hidden className="size-2.5 shrink-0 rounded-sm" style={{ background: color }} />;

function Figure({ title, series, table, children }: { title: string; series: Serie[]; table: { head: string[]; rows: string[][] }; children: ReactNode }) {
  return (
    <figure>
      {series.length > 1 && (
        <figcaption className="mb-2 flex flex-wrap gap-4 text-sm">
          {series.map((item) => <span key={item.label} className="flex items-center gap-2"><Swatch color={item.color} />{item.label}</span>)}
        </figcaption>
      )}
      {children}
      <details className="mt-2 text-sm">
        <summary className="inline-block cursor-pointer py-1 text-accent">Jadval</summary>
        <div className="max-h-72 overflow-auto">
          <table className="w-full text-left" aria-label={title}>
            <thead><tr>{table.head.map((cell, index) => <th key={cell} className={`py-1 font-medium text-muted ${index ? "pl-3 text-right" : ""}`}>{cell}</th>)}</tr></thead>
            <tbody>
              {table.rows.map((row) => (
                <tr key={row[0]} className="border-t border-line">
                  {row.map((cell, index) => <td key={index} className={index ? "money py-1.5 pl-3 text-right" : "py-1.5"}>{cell}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
