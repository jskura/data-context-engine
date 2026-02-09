import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { RoleProvider } from './context/RoleContext.tsx';
import { EntityDetailProvider } from './context/EntityDetailContext.tsx';
import Layout from './components/shell/Layout.tsx';
import Overview from './pages/Overview.tsx';
import Explore from './pages/Explore.tsx';
import Graph from './pages/Graph.tsx';
import Lineage from './pages/Lineage.tsx';
import Glossary from './pages/Glossary.tsx';
import Paths from './pages/Paths.tsx';
import Governance from './pages/Governance.tsx';
import Patterns from './pages/Patterns.tsx';
import Health from './pages/Health.tsx';
import Context from './pages/Context.tsx';

export default function App() {
  return (
    <BrowserRouter>
      <RoleProvider>
        <EntityDetailProvider>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/" element={<Overview />} />
              <Route path="/explore" element={<Explore />} />
              <Route path="/graph" element={<Graph />} />
              <Route path="/lineage" element={<Lineage />} />
              <Route path="/glossary" element={<Glossary />} />
              <Route path="/paths" element={<Paths />} />
              <Route path="/governance" element={<Governance />} />
              <Route path="/patterns" element={<Patterns />} />
              <Route path="/health" element={<Health />} />
              <Route path="/context" element={<Context />} />
            </Route>
          </Routes>
        </EntityDetailProvider>
      </RoleProvider>
    </BrowserRouter>
  );
}
