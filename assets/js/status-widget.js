// Sidebar service status widget — renders /status.json (written on the VPS by scripts/status-fetch.py).
// Uses textContent only: feed text comes from third parties and is never parsed as HTML.
(function () {
    'use strict';

    var root = document.querySelector('.widget-status');
    if (!root) return;

    var list = root.querySelector('.status-list');
    var meta = root.querySelector('.status-meta');
    if (!window.fetch) {
        list.textContent = '';
        list.appendChild(document.createElement('li')).textContent = 'Status unavailable';
        return;
    }
    var src = root.getAttribute('data-status-src');
    var staleMinutes = parseInt(root.getAttribute('data-stale-minutes'), 10) || 30;
    var REFRESH_MS = 5 * 60 * 1000;

    var LABELS = {
        operational: 'Operational',
        maintenance: 'Maintenance',
        degraded: 'Degraded',
        outage: 'Outage',
        unknown: 'No data'
    };

    function el(tag, className, text) {
        var node = document.createElement(tag);
        if (className) node.className = className;
        if (text != null) node.textContent = text;
        return node;
    }

    function safeUrl(url) {
        return /^https:\/\//.test(url || '') ? url : null;
    }

    function message(text) {
        list.textContent = '';
        list.appendChild(el('li', 'status-msg', text));
        meta.textContent = '';
    }

    function render(data) {
        if (!data || !Array.isArray(data.providers)) throw new Error('bad data');
        list.textContent = '';

        data.providers.forEach(function (p) {
            var status = LABELS.hasOwnProperty(p.status) ? p.status : 'unknown';
            var li = el('li', 'status-item status-item--' + status);
            var url = safeUrl(p.url);
            var row = el(url ? 'a' : 'div', 'status-row');
            if (url) {
                row.href = url;
                row.target = '_blank';
                row.rel = 'noopener';
            }

            var incidents = Array.isArray(p.incidents) ? p.incidents : [];
            var hover = [p.summary].concat(incidents.map(function (i) { return '• ' + i.title; }));
            row.title = hover.filter(Boolean).join('\n');

            row.appendChild(el('span', 'status-dot'));
            row.appendChild(el('span', 'status-name', p.name));
            row.appendChild(el('span', 'status-state', LABELS[status]));
            li.appendChild(row);

            // Show the first incident under the name when something is wrong
            if (status !== 'operational' && status !== 'unknown' && incidents.length) {
                li.appendChild(el('span', 'status-detail', incidents[0].title));
            }
            list.appendChild(li);
        });

        var generated = new Date(data.generated);
        if (isNaN(generated)) {
            meta.textContent = '';
            return;
        }
        var ageMin = (Date.now() - generated.getTime()) / 60000;
        var time = generated.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        meta.textContent = 'Checked ' + time + (ageMin > staleMinutes ? ' · data may be out of date' : '');
        meta.classList.toggle('status-meta--stale', ageMin > staleMinutes);
    }

    function load() {
        fetch(src, { cache: 'no-cache' })
            .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
            .then(render)
            .catch(function () { message('Status unavailable'); });
    }

    load();
    setInterval(load, REFRESH_MS);
})();
