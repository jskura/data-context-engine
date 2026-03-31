import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { RoleProvider } from './context/RoleContext.tsx';
import { EntityDetailProvider } from './context/EntityDetailContext.tsx';
import { WizardActivityProvider } from './context/WizardActivityContext.tsx';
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
import Benchmarks from './pages/Benchmarks.tsx';
import DemoNl2Sql from './pages/DemoNl2Sql.tsx';
import DemoSqlAssistant from './pages/DemoSqlAssistant.tsx';
import DemoNl2Metadata from './pages/DemoNl2Metadata.tsx';
import MetadataWizard from './pages/MetadataWizard.tsx';
import McpPlayground from './pages/McpPlayground.tsx';
import Chat from './pages/Chat.tsx';
import Admin from './pages/Admin.tsx';

export default function App() {
  return (
    <BrowserRouter>
      <RoleProvider>
        <EntityDetailProvider>
          <WizardActivityProvider>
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
              <Route path="/benchmarks" element={<Benchmarks />} />
              <Route path="/chat" element={<Chat />} />
              <Route path="/mcp" element={<McpPlayground />} />
              <Route path="/demo/nl2sql" element={<DemoNl2Sql />} />
              <Route path="/demo/sql-assistant" element={<DemoSqlAssistant />} />
              <Route path="/demo/nl2metadata" element={<DemoNl2Metadata />} />
              <Route path="/wizard" element={<MetadataWizard />} />
              <Route path="/admin" element={<Admin />} />
            </Route>
          </Routes>
          </WizardActivityProvider>
        </EntityDetailProvider>
      </RoleProvider>
    </BrowserRouter>
  );
}
