import { Link } from "react-router-dom";

import { ApiError } from "../api";

export function Loading() {
  return (
    <div className="panel message" role="status">
      Loading…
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
