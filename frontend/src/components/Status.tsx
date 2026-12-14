import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError } from "../api";

/** The API's host sleeps when idle, so the first request can take up to a minute. */
export const SLOW_AFTER_MS = 4000;

export function Loading() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(t);
  }, []);
  return (
    <div className="panel message" role="status">
      <p>Loading…</p>
      {slow && (
        <p className="muted">
          The server sleeps when nobody has visited for a while. Waking it up can take up to a
          minute.
        </p>
      )}
    </div>
  );
}

export function ErrorMessage({ error }: { error: Error }) {
  const notFound = error instanceof ApiError && error.status === 404;
  return (
    <div className="panel message error" role="alert">
      <p>{notFound ? error.message : `Couldn't load this: ${error.message}`}</p>
      <Link to="/">Back to matches</Link>
    </div>
  );
}
