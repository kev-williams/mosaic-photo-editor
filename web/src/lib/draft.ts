import type { Draft } from "./api";

/** Whether two sets of choices are the same, whatever the order of their fields. */
export function sameDraft(a: Draft, b: Draft): boolean {
  const flat = (v: unknown): unknown =>
    v && typeof v === "object" ? Object.entries(v).sort(([x], [y]) => x.localeCompare(y)).map(([k, x]) => [k, flat(x)]) : v;
  return JSON.stringify(flat(a)) === JSON.stringify(flat(b));
}
