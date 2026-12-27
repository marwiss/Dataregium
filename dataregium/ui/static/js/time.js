// This file was generated with the assistance of an AI coding tool.
// The pages write times in UTC and say so; here each becomes the reader's own time, in the page's language.

export function localTimes(root) {
  const format = new Intl.DateTimeFormat(document.documentElement.lang || undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
  const day = new Intl.DateTimeFormat("sv-SE"); // written as the page wrote it, 2026-12-27
  for (const time of root.querySelectorAll("time[datetime]")) {
    const text = time.textContent.trim();
    const at = new Date(time.dateTime);
    if (Number.isNaN(at.getTime())) continue;
    if (text === time.dateTime.slice(0, 10) && time.dateTime.length > 10) {
      time.title = `${time.dateTime.slice(0, 16).replace("T", " ")} UTC`; // the day alone: the reader's, not UTC's
      time.textContent = day.format(at);
      continue;
    }
    if (!text.endsWith(" UTC")) continue;
    time.title = text;
    time.textContent = format.format(at);
  }
}

localTimes(document);
