export function dateKey(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

export function getWeek(today: string, offset = 0): Date[] {
  const date = new Date(`${today}T12:00:00`);
  date.setDate(date.getDate() - (date.getDay() + 6) % 7 + offset * 7);
  return Array.from({ length: 7 }, (_, index) => {
    const day = new Date(date);
    day.setDate(day.getDate() + index);
    return day;
  });
}

export function taskDates(task: { start: string; due: string }, today: string) {
  function normalize(value: string): string {
    if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
    const legacy = value.match(/(\d+)월\s*(\d+)일/);
    if (legacy) return `${today.slice(0, 4)}-${legacy[1].padStart(2, "0")}-${legacy[2].padStart(2, "0")}`;
    return today;
  }
  const start = normalize(task.start);
  const due = normalize(task.due);
  return { start: start <= due ? start : due, due };
}

export function ganttPosition(task: { start: string; due: string }, week: Date[], today: string) {
  const { start, due } = taskDates(task, today);
  const indices = week.map((day, index) => start <= dateKey(day) && dateKey(day) <= due ? index : -1).filter(index => index >= 0);
  return indices.length ? { gridColumn: `${indices[0] + 1} / ${indices[indices.length - 1] + 2}`, gridRow: 1 } : null;
}
