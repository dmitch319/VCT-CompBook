// Types mirror backend/src/vct/api/schemas.py; the API's /docs page is the reference.
import { keepPreviousData, useQuery } from "@tanstack/react-query";

export const API_URL: string = (import.meta.env.VITE_API_URL ?? "/api").replace(/\/$/, "");

export interface EventRef {
  id: number;
  name: string;
}

export interface EventSummary extends EventRef {
  region: string | null;
  status: string | null;
  start_date: string | null;
  end_date: string | null;
  matches: number;
  last_played_at: string | null;
}

export interface MatchTeam {
  id: number;
  name: string;
  tag: string | null;
  score: number | null;
}

export interface MapScore {
  order: number;
  map_name: string;
  team1_rounds: number;
  team2_rounds: number;
  winner_team_id: number | null;
}

interface MatchHeader {
  id: number;
  event: EventRef;
  stage: string | null;
  series: string | null;
  played_at: string | null;
  best_of: number | null;
  patch: string | null;
  team1: MatchTeam | null;
  team2: MatchTeam | null;
  winner_team_id: number | null;
}

export interface MatchSummary extends MatchHeader {
  maps: MapScore[];
}

export interface MatchList {
  total: number;
  limit: number;
  offset: number;
  items: MatchSummary[];
}

export interface VetoStep {
  step: number;
  team_id: number | null;
  action: "ban" | "pick" | "decider";
  map_name: string;
}

export interface MapSide {
  team_id: number;
  won: boolean;
  agents: string[];
  archetype: string | null;
  start_side: "attack" | "defense" | null;
  rounds_won: number;
  rounds_won_attack: number | null;
  rounds_won_defense: number | null;
  rounds_won_ot: number | null;
}

export interface MapDetail extends MapScore {
  patch: string | null;
  picked_by_team_id: number | null;
  duration_seconds: number | null;
  teams: MapSide[];
}

export interface PlayerLine {
  player_id: number;
  handle: string;
  agents: string[];
  maps_played: number;
  rating: number | null;
  acs: number | null;
  kills: number | null;
  deaths: number | null;
  assists: number | null;
  kast: number | null;
  adr: number | null;
  hs_pct: number | null;
  first_kills: number | null;
  first_deaths: number | null;
}

export interface Lineup {
  team_id: number;
  players: PlayerLine[];
}

export interface Round {
  round_number: number;
  winner_team_id: number | null;
  winner_side: "attack" | "defense" | null;
  win_type: string | null;
}

export interface MatchDetail extends MatchHeader {
  veto: VetoStep[];
  maps: MapDetail[];
  selected_map: number | null;
  lineups: Lineup[];
  rounds: Round[] | null;
}

export interface LastSync {
  finished_at: string | null;
  status: "success" | "partial" | null;
  mode: string | null;
  matches_fetched: number | null;
}

/** Wins out of a sample, with its 95% confidence interval. Rates are null if total is 0. */
export interface Rate {
  wins: number;
  total: number;
  pct: number | null;
  ci_low: number | null;
  ci_high: number | null;
}

export interface CompRecord {
  maps: Rate;
  vs_others: Rate;
  attack: Rate;
  defense: Rate;
}

export interface CompRow extends CompRecord {
  map_name: string;
  agents: string[];
  archetype: string;
  teams: number;
}

export interface CompList {
  team_maps: number;
  min_maps: number;
  hidden: number;
  items: CompRow[];
}

export type Role = "Duelist" | "Initiator" | "Controller" | "Sentinel";

export interface ArchetypeRow extends CompRecord {
  archetype: string;
  teams: number;
}

export interface RoleCountRow extends CompRecord {
  role: Role;
  count: number;
  teams: number;
}

export interface ArchetypeList {
  team_maps: number;
  role_counts: RoleCountRow[];
  archetypes: ArchetypeRow[];
}

export interface TeamRow extends CompRecord {
  team_id: number;
  name: string;
  tag: string | null;
}

export interface TeamList {
  items: TeamRow[];
}

export interface AgentRow {
  agent: string;
  role: Role | null;
  /** Team-maps with the agent, out of every team-map */
  picked: Rate;
  maps: Rate;
  vs_others: Rate;
  cells: Rate[];
}

export interface AgentList {
  team_maps: number;
  breakdown: "map" | "patch";
  columns: { key: string; team_maps: number }[];
  items: AgentRow[];
}

export interface SideRow {
  map_name: string;
  maps: number;
  attack: Rate;
}

export interface SideList {
  overall: SideRow | null;
  items: SideRow[];
}

/** A comp on a map with team strength taken out, next to its raw record. Percents, 0-100. */
export interface AdjustedCompRow {
  map_name: string;
  agents: string[];
  archetype: string;
  teams: number;
  maps: Rate;
  /** What Elo alone expected its teams to win */
  expected: number;
  /** Between equally rated teams, against the map's average comp */
  adjusted: number;
  adjusted_low: number;
  adjusted_high: number;
}

export interface ModelScore {
  model: "coin" | "elo" | "comps" | "boosting";
  log_loss: number;
  brier: number;
  /** Log loss minus Elo's: negative is better */
  vs_elo: { mean: number; ci_low: number; ci_high: number } | null;
}

export interface CalibrationBin {
  predicted: number;
  actual: Rate;
}

export interface ModelEvaluation {
  events: number;
  maps: number;
  since: string;
  /** Whether knowing comps beat Elo alone on events the model hadn't seen */
  verdict: "better" | "unproven" | "worse";
  models: ModelScore[];
  calibration: CalibrationBin[];
}

export interface AdjustedCompList {
  trained_at: string | null;
  team_maps: number;
  min_maps: number;
  hidden: number;
  items: AdjustedCompRow[];
  evaluation: ModelEvaluation | null;
}

export interface TeamRating {
  team_id: number;
  name: string;
  tag: string | null;
  elo: number;
  maps: number;
  last_played_at: string;
}

export interface AnalysisOptions {
  maps: { name: string; maps: number }[];
  patches: { patch: string; maps: number }[];
  maps_without_patch: number;
}

export interface AgentMaps {
  agent: string;
  maps: number;
}

/** A stat is null if vlr.gg lists it for fewer than min_rounds of the player's rounds. */
export interface PlayerRow {
  player_id: number;
  handle: string;
  team: string;
  team_tag: string | null;
  /** Every agent they played at the events selected, most maps first */
  agents: AgentMaps[];
  rounds: number;
  maps: number;
  rating: number | null;
  acs: number | null;
  kills: number | null;
  deaths: number | null;
  assists: number | null;
  kd: number | null;
  kast: number | null;
  adr: number | null;
  hs_pct: number | null;
  kpr: number | null;
  apr: number | null;
  fkpr: number | null;
  fdpr: number | null;
}

export interface PlayerList {
  min_rounds: number;
  hidden: number;
  /** Agents played at the events selected, to filter by */
  agents: AgentMaps[];
  items: PlayerRow[];
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { signal, headers: { Accept: "application/json" } });
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // not JSON; keep the status line
    }
    throw new ApiError(res.status, message);
  }
  return (await res.json()) as T;
}

type QueryValue = string | number | number[] | null | undefined;

/** Missing values are left out; a list repeats its parameter. */
function query(params: Record<string, QueryValue>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v != null) for (const item of [v].flat()) q.append(k, String(item));
  }
  const s = q.toString();
  return s ? `?${s}` : "";
}

export const PAGE_SIZE = 20;

export function useMatches(event: number | null, page: number) {
  return useQuery({
    queryKey: ["matches", { event, page }],
    queryFn: ({ signal }) =>
      getJson<MatchList>(
        `/matches${query({ event, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE })}`,
        signal,
      ),
    placeholderData: keepPreviousData, // keep the old page on screen while the next loads
  });
}

export function useMatch(id: number, map: number | null) {
  return useQuery({
    queryKey: ["match", id, { map }],
    queryFn: ({ signal }) => getJson<MatchDetail>(`/matches/${id}${query({ map })}`, signal),
    enabled: id > 0,
    placeholderData: keepPreviousData, // switching maps keeps the header in place
  });
}

export function useEvents() {
  return useQuery({
    queryKey: ["events"],
    queryFn: ({ signal }) => getJson<EventSummary[]>("/events", signal),
    staleTime: 10 * 60_000,
  });
}

export function useLastSync() {
  return useQuery({
    queryKey: ["last-sync"],
    queryFn: ({ signal }) => getJson<LastSync>("/meta/last-sync", signal),
    refetchInterval: 10 * 60_000,
  });
}

/** What every analysis view filters by; null, or no events, means all. */
export interface AnalysisFilters {
  map: string | null;
  event: number[];
  /** NO_PATCH for maps with no patch listed */
  patch: string | null;
}

export const NO_PATCH = "none";

/** What a team list is for: one comp, one archetype, or a role count. */
export type CompGroup = { comp: string } | { archetype: string } | { role: Role; count: number };

function useAnalysis<T>(path: string, params: Record<string, QueryValue>) {
  return useQuery({
    queryKey: ["analysis", path, params],
    queryFn: ({ signal }) => getJson<T>(`/analysis/${path}${query(params)}`, signal),
    placeholderData: keepPreviousData, // keep the old rows on screen while a filter changes
  });
}

export const useComps = (filters: AnalysisFilters, minMaps: number) =>
  useAnalysis<CompList>("comps", { ...filters, min_maps: minMaps });

export const useArchetypes = (filters: AnalysisFilters) =>
  useAnalysis<ArchetypeList>("archetypes", { ...filters });

export const useTeamsOn = (group: CompGroup, filters: AnalysisFilters) =>
  useAnalysis<TeamList>("teams", { ...group, ...filters });

export const useAgents = (filters: AnalysisFilters, breakdown: "map" | "patch") =>
  useAnalysis<AgentList>("agents", { ...filters, breakdown });

export const useSides = (filters: AnalysisFilters) => useAnalysis<SideList>("sides", { ...filters });

export const useAdjustedComps = (map: string | null, minMaps: number) =>
  useAnalysis<AdjustedCompList>("adjusted", { map, min_maps: minMaps });

export const useStrength = () => useAnalysis<{ items: TeamRating[] }>("strength", {});

export function useAnalysisOptions() {
  return useQuery({
    queryKey: ["analysis-options"],
    queryFn: ({ signal }) => getJson<AnalysisOptions>("/analysis/options", signal),
    staleTime: 10 * 60_000,
  });
}

/** No events means all of them; no agent means every agent. */
export function usePlayers(event: number[], agent: string | null, minRounds: number) {
  return useQuery({
    queryKey: ["players", { event, agent, minRounds }],
    queryFn: ({ signal }) =>
      getJson<PlayerList>(`/players${query({ event, agent, min_rounds: minRounds })}`, signal),
    placeholderData: keepPreviousData, // keep the old rows on screen while a filter changes
  });
}
