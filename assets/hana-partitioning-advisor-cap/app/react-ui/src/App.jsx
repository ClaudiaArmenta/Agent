import { useState } from 'react';
import '@ui5/webcomponents-react/dist/Assets.js';
import {
  ShellBar,
  SideNavigation, SideNavigationItem,
  FlexBox
} from '@ui5/webcomponents-react';

import ConnectionRegistry from './views/ConnectionRegistry.jsx';
import FindingsHistory    from './views/FindingsHistory.jsx';
import ActiveAlerts       from './views/ActiveAlerts.jsx';
import TrendChart         from './views/TrendChart.jsx';

const VIEWS = {
  connections: { label: 'Connection Registry', icon: 'connected',     component: ConnectionRegistry },
  findings:    { label: 'Findings History',    icon: 'document-text',  component: FindingsHistory },
  alerts:      { label: 'Active Alerts',       icon: 'alert',          component: ActiveAlerts },
  trend:       { label: 'Trend Chart',         icon: 'line-chart',     component: TrendChart },
};

export default function App() {
  const [activeView, setActiveView] = useState('connections');
  const ActiveComponent = VIEWS[activeView].component;

  return (
    <div style={{ height: '100vh', display: 'flex', flexDirection: 'column' }}>
      {/* App Header */}
      <ShellBar primaryTitle="HANA Partitioning Advisor" />

      {/* Layout: sidebar + content */}
      <FlexBox style={{ flex: 1, overflow: 'hidden' }}>
        {/* Side Navigation */}
        <div style={{ width: '220px', borderRight: '1px solid #e5e5e5', flexShrink: 0, overflowY: 'auto', padding: '0.5rem 0' }}>
          <SideNavigation
            onSelectionChange={e => {
              const item = e.detail.item;
              // Prefer data-key attribute; fall back to the item's text content mapped to keys
              const key = item?.getAttribute?.('data-key') ?? item?.dataset?.key;
              if (key && VIEWS[key]) setActiveView(key);
            }}
          >
            {Object.entries(VIEWS).map(([key, { label, icon }]) => (
              <SideNavigationItem
                key={key}
                data-key={key}
                text={label}
                icon={icon}
                selected={activeView === key}
              />
            ))}
          </SideNavigation>
        </div>

        {/* Main Content */}
        <div style={{ flex: 1, overflowY: 'auto' }}>
          <ActiveComponent />
        </div>
      </FlexBox>
    </div>
  );
}
