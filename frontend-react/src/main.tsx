import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { Analytics } from '@vercel/analytics/react';
import { bootstrapApi } from './lib/api';
import { startPresence } from './lib/presence';
import App from './App';
import './index.css';

// Start waking the API now — visitors who go straight to log in otherwise
// pay the full cold-start wait on the submit button.
bootstrapApi();
// Time-on-site heartbeat for the admin panel (see lib/presence.ts).
startPresence();

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
      {/* Vercel Web Analytics — cookieless, first-party page views. It is a
          no-op in development and only collects once Web Analytics is enabled
          for this project in the Vercel dashboard. */}
      <Analytics />
    </BrowserRouter>
  </React.StrictMode>
);
