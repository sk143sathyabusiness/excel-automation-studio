/* Studio backend address.
   Local use: leave empty. The page calls the same Studio server.
   Cloud use: set this to your Render service URL, for example:
   window.EAS_API_BASE = 'https://excel-studio-api.onrender.com';
   You can also add ?api=https://your-api.onrender.com to the page URL. */
window.EAS_API_BASE = 'https://excel-automation-studio.onrender.com';
(function () {
  var q = new URLSearchParams(location.search).get('api');
  if (q) window.EAS_API_BASE = q;
  window.EAS_API_BASE = String(window.EAS_API_BASE || '').replace(/\/+$/, '');
})();
