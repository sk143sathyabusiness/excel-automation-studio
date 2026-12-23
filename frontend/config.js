/* Studio backend address.
   Local use: leave empty. The page calls the same Studio server.
   Cloud use: set this to your Render service URL, for example:
   window.EAS_API_BASE = 'https://excel-studio-api.onrender.com';
   You can also add ?api=https://your-api.onrender.com to the page URL.
   The local Studio server is served over http and enforces its own security
   policy (connect-src 'self'), so an http page always talks to its own
   origin; only the https deployment (Cloudflare Pages) uses the cloud URL. */
window.EAS_API_BASE = location.protocol === 'http:' ? '' : 'https://excel-automation-studio.onrender.com';
(function () {
  var q = new URLSearchParams(location.search).get('api');
  if (q) window.EAS_API_BASE = q;
  window.EAS_API_BASE = String(window.EAS_API_BASE || '').replace(/\/+$/, '');
})();
