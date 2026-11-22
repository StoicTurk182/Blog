// Client-side search for /search/ (layouts/_default/search.html). Requires Fuse.js loaded first.
// Moved out of an inline <script> so the Content-Security-Policy does not need 'unsafe-inline'.
// Results are built with DOM methods and textContent, so the ?q= value and the index content
// are always shown as text and never parsed as HTML (fixes a reflected XSS in the old version).
(function () {
    var fuse = null;
    var input = document.getElementById('search-input');
    var resultsDiv = document.getElementById('search-results');
    if (!input || !resultsDiv) return;

    // DOMParser builds an inert document: no scripts run and no images load while stripping tags
    function stripHtml(html) {
        var doc = new DOMParser().parseFromString(html, 'text/html');
        return doc.body.textContent || '';
    }

    function el(tag, className, text) {
        var node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    function performSearch(query) {
        resultsDiv.textContent = '';
        if (!query || query.length < 2) return;
        if (!fuse) return;

        var results = fuse.search(query);
        if (results.length === 0) {
            resultsDiv.appendChild(el('p', 'no-results', 'No matches found for "' + query + '"'));
            return;
        }

        resultsDiv.appendChild(el('p', 'results-count', 'Found ' + results.length + ' results'));

        results.slice(0, 15).forEach(function (result) {
            var item = result.item;
            var row = el('div', 'search-result');

            if (item.image) {
                var img = el('img', 'search-result-image');
                img.src = item.image;
                img.alt = '';
                img.loading = 'lazy';
                row.appendChild(img);
            }

            var content = el('div', 'search-result-content');
            var heading = el('h3', 'search-result-title');
            var link = el('a', null, stripHtml(item.title || 'Untitled'));
            link.href = item.permalink;
            heading.appendChild(link);
            content.appendChild(heading);
            content.appendChild(el('p', 'search-result-summary',
                stripHtml(item.summary || item.content || '').substring(0, 160) + '...'));
            row.appendChild(content);

            resultsDiv.appendChild(row);
        });
    }

    fetch('/index.json')
        .then(function (response) { return response.json(); })
        .then(function (data) {
            fuse = new Fuse(data, {
                keys: [
                    { name: 'title', weight: 0.9 },
                    { name: 'summary', weight: 0.5 },
                    { name: 'content', weight: 0.2 }
                ],
                threshold: 0.4,       // Fuzzy matching (0.4 is optimal)
                distance: 1000,       // Allow matches deep in long text
                ignoreLocation: true
            });

            var query = new URLSearchParams(window.location.search).get('q');
            if (query) {
                input.value = query;
                performSearch(query);
            }
        });

    input.addEventListener('input', function (e) {
        performSearch(e.target.value);
    });
})();
