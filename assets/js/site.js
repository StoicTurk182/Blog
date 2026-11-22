// Site-wide behaviour, loaded at the end of <body> by layouts/_default/baseof.html.
// Replaces the inline <script> blocks and onclick/onchange attributes that were in the
// templates, so the Content-Security-Policy does not need 'unsafe-inline' in script-src.

// Fade the page in on load and on back/forward cache restore (pageshow)
window.addEventListener('pageshow', function () {
    // Shorter, faster transition (200ms) with a cubic-bezier for a "snappy" feel
    document.body.style.transition = 'opacity 200ms cubic-bezier(0.23, 1, 0.32, 1)';
    requestAnimationFrame(function () {
        document.body.style.opacity = '1';
    });
});

// 10px gap compensation
(function () {
    // Move BODY up 10px to compensate for mystery gap
    document.body.style.transform = 'translateY(-10px)';

    // Move container back down to preserve internal spacing
    var container = document.querySelector('.container--outer');
    if (container) {
        container.style.transform = 'translateY(10px)';
    }

    // Ensure no visual glitches
    document.body.style.position = 'relative';
    if (container) {
        container.style.position = 'relative';
    }
})();

// TOC anchor offset: keeps --header-offset equal to the sticky header height
(function () {
    var header = document.querySelector('.header');
    if (!header) return;
    var root = document.documentElement;

    function setOffset(height) {
        root.style.setProperty('--header-offset', Math.ceil(height) + 'px');
    }

    // Measure once now
    setOffset(header.getBoundingClientRect().height);

    // Re-align if the page was opened with #heading in the URL
    if (location.hash) {
        var target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
        if (target) target.scrollIntoView();
    }

    // Track later size changes (window resize, nav wrap, text zoom)
    if ('ResizeObserver' in window) {
        new ResizeObserver(function (entries) {
            var e = entries[0];
            setOffset(e.borderBoxSize && e.borderBoxSize[0]
                ? e.borderBoxSize[0].blockSize
                : e.target.getBoundingClientRect().height);
        }).observe(header);
    }
})();

// Clickable cards: <article data-href="..."> on the home page (index.html) and tools list (tools.html).
// Clicks on a real link or control inside the card keep their own behaviour.
document.addEventListener('click', function (e) {
    var card = e.target.closest('[data-href]');
    if (!card || e.target.closest('a, button, input, select, textarea')) return;
    window.location.href = card.getAttribute('data-href');
});

// Category filter dropdown on list pages (list.html)
(function () {
    var filter = document.getElementById('category-filter');
    if (!filter) return;
    filter.addEventListener('change', function () {
        if (filter.value) window.location.href = filter.value;
    });
})();
