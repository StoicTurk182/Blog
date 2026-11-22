// Swap the "no-js" class on <html> for "js" before first render.
// Loaded synchronously in <head> by layouts/_default/baseof.html.
// Moved out of an inline <script> so the Content-Security-Policy does not need 'unsafe-inline'.
(function (d, e) { d[e] = d[e].replace("no-js", "js"); })(document.documentElement, "className");
