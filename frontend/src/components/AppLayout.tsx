import { NavLink, Outlet } from 'react-router-dom';
import {
  Banknote,
  BarChart3,
  Coins,
  ClipboardCheck,
  Gauge,
  LayoutDashboard,
  LineChart,
  Radio,
  ShieldCheck,
  Table2,
  TrendingUp,
  Workflow,
} from 'lucide-react';
import { useBackendStatus } from '../hooks/useBackendStatus';
import { StatusBadge } from './StatusBadge';

const NAV = [
  { to: '/demo-summary', label: 'Execution Summary', icon: ClipboardCheck },
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/pricing', label: 'Bond Pricing', icon: Coins },
  { to: '/cashflows', label: 'Cash Flow Explorer', icon: Workflow },
  { to: '/batch', label: 'Portfolio Batch Pricing', icon: Table2 },
  { to: '/risk', label: 'Risk Analytics', icon: TrendingUp },
  { to: '/demand', label: 'Demand Elasticity', icon: LineChart },
  { to: '/market', label: 'Market Data', icon: Radio },
  { to: '/performance', label: 'Performance Benchmarks', icon: Gauge },
  { to: '/validation', label: 'Validation & Methodology', icon: ShieldCheck },
];

export function AppLayout() {
  const backend = useBackendStatus();
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <BarChart3 size={20} />
          </div>
          <div>
            <div className="brand-name">BondEngine</div>
            <div className="brand-sub">Fixed Income Analytics</div>
          </div>
        </div>

        <nav className="nav" aria-label="Primary">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `nav-link ${isActive ? 'nav-link--active' : ''}`}>
              <Icon size={16} aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="connection" title={backend.health?.prototype_notice ?? ''}>
            <span className={`dot dot--${backend.state === 'connected' ? 'ok' : backend.state === 'connecting' ? 'warn' : 'error'}`} />
            <span className="connection-label">
              {backend.state === 'connected' ? 'Backend connected' : backend.state === 'connecting' ? 'Checking backend…' : 'Backend offline'}
            </span>
          </div>
          {backend.health ? (
            <div className="connection-meta">
              v{backend.health.version} · {backend.health.engine_phase}
            </div>
          ) : null}
          <button type="button" className="btn btn--small btn--ghost" onClick={backend.refresh}>
            Re-check
          </button>
          <div className="provenance-note">
            <Banknote size={12} aria-hidden="true" /> Synthetic sample data only · Not an official Yubi product
          </div>
        </div>
      </aside>

      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}

export function BackendBadge() {
  const backend = useBackendStatus();
  return <StatusBadge status={backend.state === 'connected' ? 'connected' : backend.state === 'connecting' ? 'connecting' : 'offline'} />;
}
