import { createRoot } from 'react-dom/client';
import { App } from './App';
import './app.css';

try { const t = localStorage.getItem('unclash-theme'); if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t; } catch { /* private window */ }
createRoot(document.getElementById('root')!).render(<App />);
