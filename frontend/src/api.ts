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

function query(params: Record<string, string | number | null | undefined>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v != null) q.set(k, String(v));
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
