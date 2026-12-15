// The columns every win-rate table shares, so a rate always comes with its range and sample.
import type { CompRecord, Rate } from "../api";
import { rangeText, stat } from "../format";
import type { Column } from "./DataTable";
import { RateCell } from "./RateCells";

export function winColumns<T extends { maps: Rate }>(): Column<T>[] {
  return [
    {
      key: "win",
      label: "Win rate",
      title: "Maps won out of maps played",
      value: (r) => r.maps.pct,
      render: (r) => <b>{stat(r.maps.pct, 1, "%")}</b>,
    },
    {
      key: "range",
      label: "95% range",
      title:
        "Where the true win rate plausibly lies. Sorts by the low end for the best-proven, or the high end for the worst-proven.",
      value: (r, desc) => (desc ? r.maps.ci_low : r.maps.ci_high),
      render: (r) => rangeText(r.maps),
    },
    {
      key: "maps",
      label: "Maps",
      title: "Sample size: one per team per map played",
      value: (r) => r.maps.total,
      render: (r) => r.maps.total,
    },
    {
      key: "wl",
      label: "W–L",
      title: "Maps won and lost. Sorts by wins.",
      value: (r) => r.maps.wins,
      render: (r) => `${r.maps.wins}–${r.maps.total - r.maps.wins}`,
    },
  ];
}

export function noMirrorsColumn<T extends { vs_others: Rate }>(title: string): Column<T> {
  return {
    key: "nomirror",
    label: "No mirrors",
    title,
    value: (r) => r.vs_others.pct,
    render: (r) => <RateCell rate={r.vs_others} unit="maps" />,
  };
}

export function sideColumns<T extends CompRecord>(): Column<T>[] {
  return [
    {
      key: "atk",
      label: "ATK",
      title: "Attack rounds won, overtime not included",
      value: (r) => r.attack.pct,
      render: (r) => <RateCell rate={r.attack} unit="rounds" />,
    },
    {
      key: "def",
      label: "DEF",
      title: "Defense rounds won, overtime not included",
      value: (r) => r.defense.pct,
      render: (r) => <RateCell rate={r.defense} unit="rounds" />,
    },
  ];
}
