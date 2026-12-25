// This file was generated with the assistance of an AI coding tool.
// The pages write times in UTC and say so; here each becomes the reader's own time, in the page's language.

export function localTimes(root) {
  const format = new Intl.DateTimeFormat(document.documentElement.lang || undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
  for (const time of root.querySelectorAll("time[datetime]")) {
    const text = time.textContent.trim();
    const at = new Date(time.dateTime);
    if (!text.endsWith(" UTC") || Number.isNaN(at.getTime())) continue;
    time.title = text;
    time.textContent = format.format(at);
  }
}

localTimes(document);
