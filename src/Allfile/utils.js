// Average of the usable numbers in a list. Missing values (null, "", "N/A", NaN)
// are skipped instead of turning the whole average into NaN.
export function average(values) {
  const numbers = values
    .filter((v) => v !== null && v !== undefined && v !== "")
    .map(Number)
    .filter(Number.isFinite);
  if (numbers.length === 0) return 0;
  return numbers.reduce((sum, n) => sum + n, 0) / numbers.length;
}

// "148 min" -> 148, "N/A" -> null
export function parseRuntime(runtime) {
  const minutes = Number.parseInt(runtime, 10);
  return Number.isFinite(minutes) ? minutes : null;
}

// "8.8" -> 8.8, "N/A" -> null
export function parseRating(value) {
  const number = Number.parseFloat(value);
  return Number.isFinite(number) ? number : null;
}

// OMDb uses the literal string "N/A" for missing fields.
export function orNull(value) {
  return value && value !== "N/A" ? value : null;
}
