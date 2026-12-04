import { Outlet, Route, Routes } from 'react-router-dom';
import { AppLayout } from './components/AppLayout';
import { OverviewPage } from './pages/OverviewPage';
import { BondPricingPage } from './pages/BondPricingPage';
import { CashFlowExplorerPage } from './pages/CashFlowExplorerPage';
import { BatchPricingPage } from './pages/BatchPricingPage';
import { RiskAnalyticsPage } from './pages/RiskAnalyticsPage';
import { DemandElasticityPage } from './pages/DemandElasticityPage';
import { MarketDataPage } from './pages/MarketDataPage';
import { PerformancePage } from './pages/PerformancePage';
import { ValidationPage } from './pages/ValidationPage';

import { DemoSummaryPage } from './pages/DemoSummaryPage';

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route element={<><OverviewPage /><Outlet /></>}>
          <Route index element={null} />
          <Route path="demo-summary" element={<DemoSummaryPage />} />
        </Route>
        <Route path="pricing" element={<BondPricingPage />} />
        <Route path="cashflows" element={<CashFlowExplorerPage />} />
        <Route path="batch" element={<BatchPricingPage />} />
        <Route path="risk" element={<RiskAnalyticsPage />} />
        <Route path="demand" element={<DemandElasticityPage />} />
        <Route path="market" element={<MarketDataPage />} />
        <Route path="performance" element={<PerformancePage />} />
        <Route path="validation" element={<ValidationPage />} />
      </Route>
    </Routes>
  );
}
