import { useEffect, useState } from "react";

import { useLastSync } from "../api";
import { timeAgo } from "../format";

/** "Data updated 3 hours ago", re-rendered every minute so it doesn't go stale. */
export function LastSyncLabel() {
  const { data } = useLastSync();
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(t);
  }, []);

  if (!data) return null;
  if (!data.finished_at) return <span className="last-sync">No data yet</span>;
  return (
    <span className="last-sync" title={new Date(data.finished_at).toLocaleString()}>
      Data updated {timeAgo(data.finished_at, now)}
    </span>
  );
}
