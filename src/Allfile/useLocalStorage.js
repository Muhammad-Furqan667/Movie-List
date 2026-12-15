import { useEffect, useState } from "react";

function readStored(key, initialState) {
  try {
    const stored = localStorage.getItem(key);
    return stored ? JSON.parse(stored) : initialState;
  } catch {
    // Corrupted JSON or storage blocked: start fresh instead of crashing the app.
    return initialState;
  }
}

export function useLocalStorageState(initialState, key) {
  const [value, setValue] = useState(() => readStored(key, initialState));

  useEffect(
    function () {
      try {
        localStorage.setItem(key, JSON.stringify(value));
      } catch {
        // Storage full or unavailable: the app keeps working, just without saving.
      }
    },
    [value, key]
  );

  return [value, setValue];
}
