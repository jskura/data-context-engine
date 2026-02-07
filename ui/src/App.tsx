import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { RoleProvider } from './context/RoleContext.tsx';
import { EntityDetailProvider } from './context/EntityDetailContext.tsx';
import Layout from './components/shell/Layout.tsx';
import Overview from './pages/Overview.tsx';
import Explore from './pages/Explore.tsx';

export default function App() {
  return (
    <BrowserRouter>
      <RoleProvider>
        <EntityDetailProvider>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/" element={<Overview />} />
              <Route path="/explore" element={<Explore />} />
            </Route>
          </Routes>
        </EntityDetailProvider>
      </RoleProvider>
    </BrowserRouter>
  );
}
