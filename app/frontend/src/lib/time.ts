/** "10:42" today, "12 Dec, 08:14" this year, "12 Dec 2025" before. */
export function when(value: string | null, now: Date = new Date()): string {
  if (!value) return "never";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  const time = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === now.toDateString()) return time;
  const day = d.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  if (d.getFullYear() === now.getFullYear()) return `${day}, ${time}`;
  return `${day} ${d.getFullYear()}`;
}

/** "12 Dec" — a calendar day, for "since …". */
export function dayOf(value: string | null): string {
  if (!value) return "";
  return new Date(value).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}
