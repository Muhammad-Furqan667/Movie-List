import { useEffect, useState } from "react";

export function Loader() {
  return (
    <p className="loader" role="status">
      Loading...
    </p>
  );
}

export function ErrorMessage({ message, onRetry }) {
  return (
    <div className="error" role="alert">
      <p>
        <span>🤡</span>
        {message}
      </p>
      {onRetry && (
        <button type="button" className="btn-retry" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

// A poster that never shows a broken image: OMDb sends "N/A" for movies without
// one, and remote images can fail to load.
export function Poster({ src, title, className }) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [src]);

  if (!src || src === "N/A" || failed) {
    return (
      <span
        className={`poster-fallback ${className || ""}`}
        role="img"
        aria-label={`No poster available for ${title}`}
      >
        🎬
      </span>
    );
  }
  return (
    <img
      className={className}
      src={src}
      alt={`${title} poster`}
      loading="lazy"
      onError={() => setFailed(true)}
    />
  );
}

export function Tabs({ tabs, value, onChange, label }) {
  return (
    <div className="tabs" role="tablist" aria-label={label}>
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          role="tab"
          id={`tab-${tab.id}`}
          aria-selected={value === tab.id}
          aria-controls={`panel-${tab.id}`}
          className={value === tab.id ? "tab tab-active" : "tab"}
          onClick={() => onChange(tab.id)}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}
