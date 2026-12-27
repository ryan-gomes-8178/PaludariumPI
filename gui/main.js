import './recoverDashboard.js';
import './assets/css/main.scss';
import 'bootstrap/dist/js/bootstrap.bundle.min';
import 'admin-lte/dist/js/adminlte';
import App from './App.svelte';

// Leave uncaught errors visible in the browser console without tearing down the UI.
const app = new App({ target: document.getElementById('app') });

export default app;
