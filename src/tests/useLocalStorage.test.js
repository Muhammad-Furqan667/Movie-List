import { renderHook, act } from "@testing-library/react";
import { useLocalStorageState } from "../Allfile/useLocalStorage";

beforeEach(() => localStorage.clear());

test("starts from the initial value and saves changes under the given key", () => {
  const { result } = renderHook(() => useLocalStorageState([], "favouriteGenres"));
  expect(result.current[0]).toEqual([]);
  act(() => result.current[1](["Drama"]));
  expect(JSON.parse(localStorage.getItem("favouriteGenres"))).toEqual(["Drama"]);
});

test("reads a previously saved value", () => {
  localStorage.setItem("watched", JSON.stringify([{ imdbID: "tt1" }]));
  const { result } = renderHook(() => useLocalStorageState([], "watched"));
  expect(result.current[0]).toEqual([{ imdbID: "tt1" }]);
});

test("different keys do not overwrite each other", () => {
  const a = renderHook(() => useLocalStorageState("a0", "keyA"));
  const b = renderHook(() => useLocalStorageState("b0", "keyB"));
  act(() => a.result.current[1]("a1"));
  expect(JSON.parse(localStorage.getItem("keyA"))).toBe("a1");
  expect(JSON.parse(localStorage.getItem("keyB"))).toBe("b0");
  expect(b.result.current[0]).toBe("b0");
});

test("corrupted stored JSON falls back to the initial value instead of crashing", () => {
  localStorage.setItem("watched", "{not json");
  const { result } = renderHook(() => useLocalStorageState([], "watched"));
  expect(result.current[0]).toEqual([]);
});
