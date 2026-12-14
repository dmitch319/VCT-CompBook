import { Link, useSearchParams } from "react-router-dom";

import { type MatchSummary, PAGE_SIZE, useEvents, useMatches } from "../api";
import { ErrorMessage, Loading } from "../components/Status";
import { TeamName } from "../components/TeamName";
import { formatDate, formatTime, positiveInt } from "../format";

/** The match list. Filters live in the URL (?event=&page=) so any view can be shared. */
export default function MatchesPage() {
  const [params, setParams] = useSearchParams();
  const event = positiveInt(params.get("event"));
  const page = positiveInt(params.get("page")) ?? 1;

  const events = useEvents();
  const matches = useMatches(event, page);

  function setFilter(key: string, value: string | null) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page"); // a new filter starts at page 1
    setParams(next);
  }

  const pages = matches.data ? Math.max(1, Math.ceil(matches.data.total / PAGE_SIZE)) : 1;

  return (
    <>
      <div className="page-title">
        <h1>Matches</h1>
        <label className="filter">
          <span>Event</span>
          <select
            value={event ?? ""}
            onChange={(e) => setFilter("event", e.target.value || null)}
            disabled={events.isPending}
          >
            <option value="">All events</option>
            {events.data?.map((ev) => (
              <option key={ev.id} value={ev.id}>
                {ev.name} ({ev.matches})
              </option>
            ))}
            {/* An event from a shared link that isn't in the list still shows as chosen */}
            {event != null && events.data && !events.data.some((ev) => ev.id === event) && (
              <option value={event}>Event {event}</option>
            )}
          </select>
        </label>
      </div>

      {matches.isPending ? (
        <Loading />
      ) : matches.isError ? (
        <ErrorMessage error={matches.error} />
      ) : matches.data.items.length === 0 ? (
        <div className="panel message">
          {page > 1 ? (
            <>
              No matches on page {page}. <Link to={pageLink(params, 1)}>Go to page 1</Link>
            </>
          ) : (
            "No matches yet."
          )}
        </div>
      ) : (
        <div className={matches.isPlaceholderData ? "loading-dim" : undefined}>
          {groupByDay(matches.data.items).map(([day, items]) => (
            <section key={day} className="day">
              <h2 className="day-label">{day}</h2>
              <ul className="panel match-list">
                {items.map((m) => (
                  <MatchRow key={m.id} match={m} />
                ))}
              </ul>
            </section>
          ))}
          {pages > 1 && (
            <nav className="pager" aria-label="Pages">
              {page > 1 ? <Link to={pageLink(params, page - 1)}>← Newer</Link> : <span />}
              <span>
                Page {page} of {pages}
              </span>
              {page < pages ? <Link to={pageLink(params, page + 1)}>Older →</Link> : <span />}
            </nav>
          )}
        </div>
      )}
    </>
  );
}

function pageLink(params: URLSearchParams, page: number): string {
  const next = new URLSearchParams(params);
  if (page > 1) next.set("page", String(page));
  else next.delete("page");
  const s = next.toString();
  return s ? `?${s}` : "?";
}

function groupByDay(items: MatchSummary[]): [string, MatchSummary[]][] {
  const groups = new Map<string, MatchSummary[]>();
  for (const m of items) {
    const day = formatDate(m.played_at);
    groups.set(day, [...(groups.get(day) ?? []), m]);
  }
  return [...groups];
}

function MatchRow({ match: m }: { match: MatchSummary }) {
  const won = (teamId: number | undefined) => teamId != null && teamId === m.winner_team_id;
  return (
    <li>
      <Link to={`/matches/${m.id}`} className="match-row">
        <span className="match-time">{formatTime(m.played_at)}</span>
        <span className="match-teams">
          <span className={won(m.team1?.id) ? "team winner" : "team"}>
            <TeamName team={m.team1} />
            <b>{m.team1?.score ?? "–"}</b>
          </span>
          <span className={won(m.team2?.id) ? "team winner" : "team"}>
            <TeamName team={m.team2} />
            <b>{m.team2?.score ?? "–"}</b>
          </span>
        </span>
        <span className="match-maps">
          {m.maps.map((mp) => (
            <span key={mp.order} className="map-chip">
              {mp.map_name}{" "}
              <span className="nums">
                {mp.team1_rounds}–{mp.team2_rounds}
              </span>
            </span>
          ))}
        </span>
        <span className="match-event">
          <span>{m.event.name}</span>
          <span className="muted">{[m.stage, m.series].filter(Boolean).join(" · ")}</span>
        </span>
      </Link>
    </li>
  );
}
