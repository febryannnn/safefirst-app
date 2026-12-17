"use client";

import { useEffect, useRef, useState, type ComponentProps } from "react";

const MAX_RETRIES = 3;

/** <img> that retries a few times: freshly written job media can briefly 404. */
export function MediaImage({ src, alt, ...props }: Omit<ComponentProps<"img">, "src"> & { src: string }) {
  const [attempt, setAttempt] = useState(0);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const ref = useRef<HTMLImageElement>(null);

  const retry = () => {
    if (attempt >= MAX_RETRIES) return;
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setAttempt(attempt + 1), 1000 * (attempt + 1));
  };

  useEffect(() => {
    // The error may have fired before hydration attached onError.
    const img = ref.current;
    if (img?.complete && img.naturalWidth === 0) retry();
    return () => clearTimeout(timer.current);
  }, [attempt]); // eslint-disable-line react-hooks/exhaustive-deps

  const url = attempt ? `${src}${src.includes("?") ? "&" : "?"}retry=${attempt}` : src;
  // eslint-disable-next-line @next/next/no-img-element
  return <img {...props} ref={ref} key={url} src={url} alt={alt} onError={retry} />;
}
