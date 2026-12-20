import { useEffect, useRef, useState } from 'react';

/** Replay a brief glow only after an observed value changes. */
export function ChangeGlow({ value }: { value: string | number }) {
  const previous = useRef(value);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (previous.current !== value) {
      previous.current = value;
      setRevision((current) => current + 1);
    }
  }, [value]);
  return revision > 0 ? <span key={revision} className="change-glow" aria-hidden="true" /> : null;
}
