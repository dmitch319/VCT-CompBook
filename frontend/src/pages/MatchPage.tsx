import { Link, useParams, useSearchParams } from "react-router-dom";

import {
  type Lineup,
  type MapDetail,
  type MatchDetail,
  type MatchTeam,
  type Round,
  useMatch,
} from "../api";
import { ErrorMessage, Loading } from "../components/Status";
import { TeamName } from "../components/TeamName";
import { diff, formatDate, formatDuration, formatTime, positiveInt, stat } from "../format";

/** One match, like vlr.gg's match page. ?map=N picks a map; no map means all maps. */
export default function MatchPage() {
  const id = positiveInt(useParams().id ?? null);
  const [params] = useSearchParams();
  const map = positiveInt(params.get("map"));
  const match = useMatch(id ?? 0, map);

  if (id == null) return <ErrorMessage error={new Error("Not a match ID")} />;
  if (match.isPending) return <Loading />;
  if (match.isError) return <ErrorMessage error={match.error} />;

  const m = match.data;
  const shown = m.selected_map == null ? m.maps : m.maps.filter((x) => x.order === m.selected_map);
  return (
    <div className={match.isPlaceholderData ? "loading-dim" : undefined}>
      <MatchHeader m={m} />
      <MapTabs m={m} />
      <div className="map-cards">
        {shown.map((mp) => (
          <MapCard key={mp.order} m={m} map={mp} />
        ))}
      </div>
      {m.rounds && m.rounds.length > 0 && <Rounds m={m} rounds={m.rounds} />}
      {m.lineups.map((lu) => (
        <LineupTable key={lu.team_id} lineup={lu} team={teamById(m, lu.team_id)} allMaps={m.selected_map == null} />
      ))}
    </div>
  );
}

function teamById(m: MatchDetail, id: number | null): MatchTeam | null {
  if (id == null) return null;
  return [m.team1, m.team2].find((t) => t?.id === id) ?? null;
}

/** Which team a team ID is: 1, 2, or 0 if neither. Drives the team colours. */
function side(m: MatchDetail, id: number | null): 0 | 1 | 2 {
  if (id != null && id === m.team1?.id) return 1;
  if (id != null && id === m.team2?.id) return 2;
  return 0;
}

function tag(m: MatchDetail, id: number | null): string {
  const t = teamById(m, id);
  return t ? (t.tag ?? t.name) : "";
}

function MatchHeader({ m }: { m: MatchDetail }) {
  // A pick the pipeline couldn't tie to a team still has the team on its map
  const pickedBy = new Map(m.maps.map((mp) => [mp.map_name, mp.picked_by_team_id]));
  const veto = m.veto
    .map((v) => {
      if (v.action === "decider") return `${v.map_name} remains`;
      const team = v.team_id ?? (v.action === "pick" ? (pickedBy.get(v.map_name) ?? null) : null);
      return `${team == null ? "?" : tag(m, team)} ${v.action} ${v.map_name}`;
    })
    .join("; ");
  return (
    <section className="panel match-header">
      <div className="match-meta">
        <Link to={`/?event=${m.event.id}`}>{m.event.name}</Link>
        <span className="muted">{[m.stage, m.series].filter(Boolean).join(" · ")}</span>
        <span className="muted">
          {formatDate(m.played_at)} {formatTime(m.played_at)}
          {m.patch && ` · Patch ${m.patch}`}
          {m.best_of && ` · Bo${m.best_of}`}
        </span>
      </div>
      <div className="scoreline">
        <div className={`score-team t1${m.winner_team_id === m.team1?.id ? " winner" : ""}`}>
          <TeamName team={m.team1} />
        </div>
        <div className="score nums">
          <span className={m.winner_team_id === m.team1?.id ? "winner" : ""}>{m.team1?.score ?? "–"}</span>
          <span className="muted">:</span>
          <span className={m.winner_team_id === m.team2?.id ? "winner" : ""}>{m.team2?.score ?? "–"}</span>
        </div>
        <div className={`score-team t2${m.winner_team_id === m.team2?.id ? " winner" : ""}`}>
          <TeamName team={m.team2} />
        </div>
      </div>
      {veto && <p className="veto muted">{veto}</p>}
    </section>
  );
}

function MapTabs({ m }: { m: MatchDetail }) {
  return (
    <nav className="map-tabs" aria-label="Maps">
      <Link to="?" className={m.selected_map == null ? "active" : ""} replace>
        All maps
      </Link>
      {m.maps.map((mp) => (
        <Link
          key={mp.order}
          to={`?map=${mp.order}`}
          className={m.selected_map === mp.order ? "active" : ""}
          replace
        >
          <span className="muted">{mp.order}</span> {mp.map_name}{" "}
          <span className="nums">
            {mp.team1_rounds}–{mp.team2_rounds}
          </span>
        </Link>
      ))}
    </nav>
  );
}

function MapCard({ m, map }: { m: MatchDetail; map: MapDetail }) {
  const picked = map.picked_by_team_id == null ? "Decider" : `${tag(m, map.picked_by_team_id)} pick`;
  return (
    <section className="panel map-card">
      <header>
        <Link to={`?map=${map.order}`} replace className="map-name">
          {map.map_name}
        </Link>
        <span className="muted">
          {picked}
          {map.duration_seconds != null && ` · ${formatDuration(map.duration_seconds)}`}
          {map.patch && map.patch !== m.patch && ` · Patch ${map.patch}`}
        </span>
      </header>
      {map.teams.map((t) => (
        <div key={t.team_id} className={`comp-row t${side(m, t.team_id)}${t.won ? " winner" : ""}`}>
          <span className="comp-team">{tag(m, t.team_id)}</span>
          <span className="comp-score nums">{t.rounds_won}</span>
          <span className="comp-agents">
            {t.agents.map((a) => (
              <span key={a} className="agent">
                {a}
              </span>
            ))}
          </span>
          <span className="comp-meta muted">
            {t.archetype && <span title="Duelists-Initiators-Controllers-Sentinels">{t.archetype}</span>}
            {t.rounds_won_attack != null && t.rounds_won_defense != null && (
              <span title={`Started on ${t.start_side ?? "?"}`}>
                <span className="atk">{t.rounds_won_attack} ATK</span> /{" "}
                <span className="def">{t.rounds_won_defense} DEF</span>
                {t.rounds_won_ot ? ` / ${t.rounds_won_ot} OT` : ""}
              </span>
            )}
          </span>
        </div>
      ))}
    </section>
  );
}

function Rounds({ m, rounds }: { m: MatchDetail; rounds: Round[] }) {
  return (
    <section className="panel rounds">
      <h2>Rounds</h2>
      <ol className="round-strip">
        {rounds.map((r) => {
          const label = [
            `Round ${r.round_number}`,
            r.winner_team_id != null && `won by ${tag(m, r.winner_team_id)}`,
            r.winner_side && `on ${r.winner_side}`,
            r.win_type && `(${r.win_type})`,
          ]
            .filter(Boolean)
            .join(" ");
          return (
            <li
              key={r.round_number}
              className={`round t${side(m, r.winner_team_id)}${r.round_number === 13 ? " half" : ""}`}
              title={label}
              aria-label={label}
            >
              <span className="round-no">{r.round_number}</span>
              <span className="round-type">{winTypeIcon(r.win_type)}</span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function winTypeIcon(winType: string | null): string {
  switch (winType) {
    case "boom":
      return "💥";
    case "defuse":
      return "✂";
    case "time":
      return "⏱";
    case "elim":
      return "✕";
    default:
      return "";
  }
}

function LineupTable({ lineup, team, allMaps }: { lineup: Lineup; team: MatchTeam | null; allMaps: boolean }) {
  return (
    <section className="panel lineup">
      <h2>{team?.name ?? "Unknown team"}</h2>
      <div className="table-scroll">
        <table className="stats">
          <thead>
            <tr>
              <th className="player">Player</th>
              <th className="agents">{allMaps ? "Agents" : "Agent"}</th>
              <th title="Rating">R</th>
              <th title="Average combat score">ACS</th>
              <th title="Kills">K</th>
              <th title="Deaths">D</th>
              <th title="Assists">A</th>
              <th title="Kills minus deaths">+/–</th>
              <th title="Rounds with a kill, assist, survival or trade">KAST</th>
              <th title="Average damage per round">ADR</th>
              <th title="Headshot percentage">HS%</th>
              <th title="First kills">FK</th>
              <th title="First deaths">FD</th>
              <th title="First kills minus first deaths">FK +/–</th>
            </tr>
          </thead>
          <tbody>
            {lineup.players.map((p) => {
              const kd = diff(p.kills, p.deaths);
              const fk = diff(p.first_kills, p.first_deaths);
              return (
                <tr key={p.player_id}>
                  <td className="player">{p.handle}</td>
                  <td className="agents" title={p.agents.join(", ")}>
                    {[...new Set(p.agents)].join(", ")}
                  </td>
                  <td>{stat(p.rating, 2)}</td>
                  <td>{stat(p.acs)}</td>
                  <td>{stat(p.kills)}</td>
                  <td>{stat(p.deaths)}</td>
                  <td>{stat(p.assists)}</td>
                  <td className={signClass(kd)}>{kd}</td>
                  <td>{stat(p.kast, 0, "%")}</td>
                  <td>{stat(p.adr)}</td>
                  <td>{stat(p.hs_pct, 0, "%")}</td>
                  <td>{stat(p.first_kills)}</td>
                  <td>{stat(p.first_deaths)}</td>
                  <td className={signClass(fk)}>{fk}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function signClass(d: string): string | undefined {
  if (d.startsWith("+")) return "pos";
  if (d.startsWith("-")) return "neg";
  return undefined;
}
