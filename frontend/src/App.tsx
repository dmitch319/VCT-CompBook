import { lazy, Suspense } from "react";
import { Link, NavLink, Route, Routes } from "react-router-dom";

import { LastSyncLabel } from "./components/LastSyncLabel";
import { Loading } from "./components/Status";
import MatchesPage from "./pages/MatchesPage";
import MatchPage from "./pages/MatchPage";

// Loaded when opened: they bring the chart library, which the match pages don't need
const AnalysisPage = lazy(() => import("./pages/AnalysisPage"));
const PlayersPage = lazy(() => import("./pages/PlayersPage"));

export default function App() {
  return (
    <div className="app">
      <header className="site-header">
        <Link to="/" className="brand">
          <img src="/favicon.svg" alt="" width={24} height={24} />
          VCT CompBook
        </Link>
        <nav>
          <NavLink to="/" end>
            Matches
          </NavLink>
          <NavLink to="/analysis">Analysis</NavLink>
          <NavLink to="/players">Players</NavLink>
        </nav>
        <LastSyncLabel />
      </header>
      <main>
        <Routes>
          <Route path="/" element={<MatchesPage />} />
          <Route path="/matches/:id" element={<MatchPage />} />
          <Route
            path="/analysis"
            element={
              <Suspense fallback={<Loading />}>
                <AnalysisPage />
              </Suspense>
            }
          />
          <Route
            path="/players"
            element={
              <Suspense fallback={<Loading />}>
                <PlayersPage />
              </Suspense>
            }
          />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
      <footer className="site-footer">
        Data from <a href="https://www.vlr.gg">vlr.gg</a>. Not affiliated with Riot Games.
      </footer>
    </div>
  );
}

function NotFound() {
  return (
    <div className="panel message">
      <h1>Page not found</h1>
      <Link to="/">Back to matches</Link>
    </div>
  );
}
