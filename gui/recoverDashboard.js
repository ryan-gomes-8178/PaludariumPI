// Recover Home Screen links saved by the old global error handler.
// Run before the router reads the initial hash.
if (window.location.hash === '#/error') {
  window.history.replaceState(window.history.state, '', '#/dashboard/');
}
