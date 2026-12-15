import { useRef } from "react";
import { useKey } from "./useKey";

/////////////////
export function NavBar({ children }) {
  return (
    <nav className="nav-bar">
      <Logo />
      {children}
    </nav>
  );
}
function Logo() {
  return (
    <div className="logo">
      <span role="img" aria-label="popcorn">
        🍿
      </span>
      <h1>usePopcorn</h1>
    </div>
  );
}

export function Search({ query, setQuery }) {
  const inputEl = useRef(null);

  // Pressing Enter anywhere jumps to the search box and clears it, except when
  // Enter is being used to activate a button or link.
  useKey("Enter", function (e) {
    if (document.activeElement === inputEl.current) return;
    if (e?.target?.closest?.("button, a, input, textarea, select, [role='button']")) return;
    inputEl.current.focus();
    setQuery("");
  });

  return (
    <input
      className="search"
      type="text"
      placeholder="Search movies..."
      aria-label="Search movies"
      value={query}
      onChange={(e) => setQuery(e.target.value)}
      ref={inputEl}
    />
  );
}
export function NumResult({ movies, total }) {
  const shown = movies.length;
  return (
    <p className="num-results">
      {total > shown ? (
        <>
          Showing <strong>{shown}</strong> of <strong>{total}</strong> results
        </>
      ) : (
        <>
          Found <strong>{shown}</strong> results
        </>
      )}
    </p>
  );
}
