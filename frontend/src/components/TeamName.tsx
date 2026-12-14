import type { MatchTeam } from "../api";

/** Full name, or the tag on narrow screens (CSS picks which). */
export function TeamName({ team }: { team: MatchTeam | null }) {
  if (!team) return <span className="team-name">TBD</span>;
  return (
    <span className="team-name" title={team.name}>
      <span className="full">{team.name}</span>
      <span className="short">{team.tag ?? team.name}</span>
    </span>
  );
}
