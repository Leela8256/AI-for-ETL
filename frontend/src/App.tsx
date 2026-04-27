import React from 'react';
import { useStore } from './store';
import { Screen1 } from './components/Screen1/Screen1';
import { Screen2 } from './components/Screen2/Screen2';
import { Screen3 } from './components/Screen3/Screen3';

export default function App() {
  const { screen } = useStore();

  return (
    <div className="app">
      <div className="topbar">
        <div className="brand">
          Pipeline <span>Copilot</span>
        </div>
        <div className="version">Ship to Prod · April 24 2026</div>
      </div>

      {screen === 'input' && <Screen1 />}
      {screen === 'running' && <Screen2 />}
      {screen === 'artifacts' && <Screen3 />}
    </div>
  );
}
