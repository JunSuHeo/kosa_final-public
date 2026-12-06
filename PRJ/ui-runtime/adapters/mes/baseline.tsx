import './boot';
import React from 'react';import{createRoot}from'react-dom/client';
import App from '../src/app/App';import{SystemConfigProvider}from'../src/app/context/SystemConfigContext';
import '../src/styles/index.css';
// Reference: original App -> original menu -> original board -> its register button.

createRoot(document.getElementById('root')!).render(<SystemConfigProvider><App/></SystemConfigProvider>);
