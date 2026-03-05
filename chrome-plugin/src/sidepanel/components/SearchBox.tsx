import { useState, useRef, useCallback } from "react";
import { DEBOUNCE_MS } from "../../shared/constants";

interface Props {
  onSearch: (query: string) => void;
}

export function SearchBox({ onSearch }: Props) {
  const [query, setQuery] = useState("");
  const timerRef = useRef<ReturnType<typeof setTimeout>>(undefined);

  const handleChange = useCallback(
    (value: string) => {
      setQuery(value);
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => {
        onSearch(value);
      }, DEBOUNCE_MS);
    },
    [onSearch]
  );

  const handleClear = useCallback(() => {
    setQuery("");
    onSearch("");
  }, [onSearch]);

  return (
    <div className="relative">
      <input
        type="text"
        value={query}
        onChange={(e) => handleChange(e.target.value)}
        placeholder="Search tables, terms..."
        className="w-full text-[12px] bg-white border border-gray-200 rounded-md px-3 py-1.5 pl-7 text-gray-900 placeholder:text-gray-400 focus:outline-none focus:ring-1 focus:ring-blue-400 focus:border-blue-400"
      />
      <span className="absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-400 text-[12px]">
        &#x1F50D;
      </span>
      {query && (
        <button
          onClick={handleClear}
          className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 text-[12px]"
        >
          &#x2715;
        </button>
      )}
    </div>
  );
}
