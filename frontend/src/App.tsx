import { Link, NavLink, Route, Routes } from "react-router-dom";

import { LastSyncLabel } from "./components/LastSyncLabel";
import AnalysisPage from "./pages/AnalysisPage";
import MatchesPage from "./pages/MatchesPage";
import MatchPage from "./pages/MatchPage";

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
        </nav>
        <LastSyncLabel />
      </header>
      <main>
        <Routes>
          <Route path="/" element={<MatchesPage />} />
          <Route path="/matches/:id" element={<MatchPage />} />
          <Route path="/analysis" element={<AnalysisPage />} />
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
