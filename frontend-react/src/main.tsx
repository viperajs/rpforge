import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { Analytics } from '@vercel/analytics/react';
import App from './App';
import './index.css';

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
