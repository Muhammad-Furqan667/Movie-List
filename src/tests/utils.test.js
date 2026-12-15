import { average, orNull, parseRating, parseRuntime } from "../Allfile/utils";

describe("average", () => {
  test("averages numbers", () => expect(average([2, 4, 6])).toBe(4));
  test("ignores missing values instead of returning NaN", () => {
    expect(average([8, null, "", undefined, "N/A", 10])).toBe(9);
  });
  test("is 0 for an empty or all-missing list", () => {
    expect(average([])).toBe(0);
    expect(average([null, "N/A"])).toBe(0);
  });
  test("accepts numeric strings", () => expect(average(["7", 9])).toBe(8));
});

describe("OMDb value parsers", () => {
  test("parseRuntime", () => {
    expect(parseRuntime("148 min")).toBe(148);
    expect(parseRuntime("N/A")).toBeNull();
    expect(parseRuntime(undefined)).toBeNull();
  });
  test("parseRating", () => {
    expect(parseRating("8.8")).toBe(8.8);
    expect(parseRating("N/A")).toBeNull();
  });
  test("orNull", () => {
    expect(orNull("Action")).toBe("Action");
    expect(orNull("N/A")).toBeNull();
    expect(orNull(undefined)).toBeNull();
  });
});
