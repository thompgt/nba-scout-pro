// Basketball terms and seasons that contain digits but are not statistics
const TERMS = /\b\d{4}-\d{2}\b|\b\d+(?:-(?:and|on|way|man|point|pointers?|pt|for|out|foot|feet|game|minute)\b|(?:PT|P|D|st|nd|rd|th)\b(?!\s*percentile))/gi;
// Spelled-out numbers cannot be matched to the data, so they count as unsupported. Small ones ("ten games") are language.
const SPELLED = /\b(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?\b|\b(?:one |a )?hundred(?:th)?\b/gi;
const NUMBER = /\d+(?:\.\d+)?/g;

/** Numbers in a report that do not appear in the data it was written from. A rounded value counts as appearing
 *  (61 or 61.3 for 61.27). Small whole numbers are ignored: "two of the 5 spots" is language, not a statistic.
 *  It cannot tell whether a real number is attached to the right player or stat. */
export function unsupportedNumbers(report: string, data: string): string[] {
  const known = (data.match(NUMBER) ?? []).map(Number);
  const text = report.replace(/(\d+)(?:st|nd|rd|th)(?=\s*(?:percentile|pctl))/gi, "$1").replace(TERMS, " ");
  const bad = [...text.matchAll(/(\d+(?:\.\d+)?)(\s*%)?/g)].filter(([, n, percent]) => {
    if (!percent && !n.includes(".") && Number(n) <= 5) return false;
    const digits = n.split(".")[1]?.length ?? 0;
    const tolerance = 0.5 / 10 ** digits + 1e-9;
    return !known.some((k) => Math.abs(k - Number(n)) <= tolerance);
  });
  return [...new Set([...bad.map(([, n, percent]) => n + (percent ? "%" : "")), ...(report.match(SPELLED) ?? [])])];
}
