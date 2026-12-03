import React from 'react';
import { createRoot } from 'react-dom/client';
import '../../index.css';
import { GridApp } from './GridApp';

createRoot(document.getElementById('root')!).render(<GridApp />);
