import React from 'react';
import { createRoot } from 'react-dom/client';
import '../../index.css';
import { BicycleGridWidget } from './BicycleGridWidget';

createRoot(document.getElementById('frame-root')!).render(
  <div className="bg-white">
    <BicycleGridWidget onVerified={() => {}} />
  </div>
);
