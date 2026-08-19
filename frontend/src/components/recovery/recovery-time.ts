const MINUTES_PER_HALF_DAY = 12 * 60;

interface LocalDateTimeParts {
  date: string;
  time: string;
  weekday: string;
}

export interface ObservedDay {
  date: string;
  label: string;
}

function numericParts(instant: Date, timezone: string) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    day: "2-digit",
    hour: "2-digit",
    hourCycle: "h23",
    minute: "2-digit",
    month: "2-digit",
    timeZone: timezone,
    weekday: "long",
    year: "numeric",
  }).formatToParts(instant);
  return Object.fromEntries(parts.map((part) => [part.type, part.value]));
}

export function factoryDateTimeAtMinute(
  planningStartAt: string,
  minute: number,
  timezone: string,
): LocalDateTimeParts {
  const parts = numericParts(
    new Date(new Date(planningStartAt).getTime() + minute * 60_000),
    timezone,
  );
  return {
    date: `${parts.year}-${parts.month}-${parts.day}`,
    time: `${parts.hour}:${parts.minute}`,
    weekday: parts.weekday ?? "",
  };
}

function sameLocalMinute(
  instantMs: number,
  timezone: string,
  desired: { day: number; hour: number; minute: number; month: number; year: number },
): boolean {
  const parts = numericParts(new Date(instantMs), timezone);
  return (
    Number(parts.year) === desired.year &&
    Number(parts.month) === desired.month &&
    Number(parts.day) === desired.day &&
    Number(parts.hour) === desired.hour &&
    Number(parts.minute) === desired.minute
  );
}

export function minuteFromFactoryDateTime(
  planningStartAt: string,
  date: string,
  time: string,
  timezone: string,
): number | null {
  const dateMatch = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
  const timeMatch = /^(\d{2}):(\d{2})$/.exec(time);
  if (!dateMatch || !timeMatch) return null;
  const desired = {
    day: Number(dateMatch[3]),
    hour: Number(timeMatch[1]),
    minute: Number(timeMatch[2]),
    month: Number(dateMatch[2]),
    year: Number(dateMatch[1]),
  };
  if (desired.hour > 23 || desired.minute > 59) return null;

  const desiredAsUtc = Date.UTC(
    desired.year,
    desired.month - 1,
    desired.day,
    desired.hour,
    desired.minute,
  );
  let candidate = desiredAsUtc;
  for (let attempt = 0; attempt < 4; attempt += 1) {
    const rendered = numericParts(new Date(candidate), timezone);
    const renderedAsUtc = Date.UTC(
      Number(rendered.year),
      Number(rendered.month) - 1,
      Number(rendered.day),
      Number(rendered.hour),
      Number(rendered.minute),
    );
    const correction = desiredAsUtc - renderedAsUtc;
    candidate += correction;
    if (correction === 0) break;
  }

  // A daylight-saving fallback can map one wall-clock minute to two instants. Refuse that
  // ambiguity instead of choosing one silently; nonexistent spring-forward minutes yield none.
  const matches = new Set<number>();
  for (let offsetMinutes = -180; offsetMinutes <= 180; offsetMinutes += 30) {
    const possibility = candidate + offsetMinutes * 60_000;
    if (sameLocalMinute(possibility, timezone, desired)) matches.add(possibility);
  }
  if (matches.size !== 1) return null;
  const [instant] = matches;
  const delta = (instant! - new Date(planningStartAt).getTime()) / 60_000;
  return Number.isInteger(delta) ? delta : null;
}

export function buildObservedDays(
  planningStartAt: string,
  horizonMinutes: number,
  timezone: string,
): ObservedDay[] {
  const dates = new Map<string, ObservedDay>();
  const addMinute = (minute: number) => {
    const value = factoryDateTimeAtMinute(planningStartAt, minute, timezone);
    if (dates.has(value.date)) return;
    const label = new Intl.DateTimeFormat("en-GB", {
      day: "2-digit",
      month: "short",
      timeZone: timezone,
      weekday: "long",
      year: "numeric",
    }).format(new Date(new Date(planningStartAt).getTime() + minute * 60_000));
    dates.set(value.date, { date: value.date, label });
  };
  for (let minute = 0; minute <= horizonMinutes; minute += MINUTES_PER_HALF_DAY) addMinute(minute);
  addMinute(horizonMinutes);
  return [...dates.values()];
}
