// Picks the screen and theme from the address (?screen=home|write|present&theme=dark) and draws the icons.
(function () {
  var q = new URLSearchParams(location.search);
  document.body.dataset.show = q.get('screen') || 'home';
  if (q.get('theme') === 'dark') document.documentElement.dataset.theme = 'dark';
  var P = {
    book: '<path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z"/><path d="M5 17a3 3 0 0 1 3-3h11"/>',
    binder: '<rect x="4" y="3" width="11" height="18" rx="2"/><rect x="12" y="8" width="8" height="7" rx="1.5" fill="currentColor" stroke="none"/>',
    cal: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    chart: '<path d="M4 20V10M10 20V4M16 20v-7M21 20H3"/>',
    pen: '<path d="M4 20l1-4L16 5l3 3L8 19z"/><path d="M14 7l3 3"/>',
    slides: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M12 16v4M8 20h8"/>',
    play: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M10.5 8v4l3.5-2z" fill="currentColor"/><path d="M8 20h8"/>',
    share: '<path d="M12 15V4M8 8l4-4 4 4M5 13v6h14v-6"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    right: '<path d="M9 5l7 7-7 7"/>',
    left: '<path d="M15 5l-7 7 7 7"/>',
    down: '<path d="M6 9l6 6 6-6"/>',
    more: '<circle cx="5" cy="12" r="1.3" fill="currentColor"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/><circle cx="19" cy="12" r="1.3" fill="currentColor"/>',
    clock: '<circle cx="12" cy="13" r="7.5"/><path d="M12 9v4l2.5 2M9.5 3h5"/>',
    spark: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 16v4M17 18h4"/>',
    list: '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    study: '<path d="M3 6l9-3 9 3-9 3z"/><path d="M7 8v6c2 2 8 2 10 0V8M21 6v6"/>',
    img: '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M4 17l5-4 4 3 3-2 4 3"/>',
    quote: '<path d="M5 17c2-1 3-3 3-6H5V6h5v6c0 3-2 5-5 5zM14 17c2-1 3-3 3-6h-3V6h5v6c0 3-2 5-5 5z"/>',
    cmd: '<path d="M9 9h6v6H9zM9 9V6.5A2.5 2.5 0 1 0 6.5 9H9M15 9V6.5A2.5 2.5 0 1 1 17.5 9H15M9 15v2.5A2.5 2.5 0 1 1 6.5 15H9M15 15v2.5a2.5 2.5 0 1 0 2.5-2.5H15"/>',
    undo: '<path d="M8 6L4 10l4 4"/><path d="M4 10h10a5 5 0 0 1 0 10h-3"/>',
    hl: '<path d="M14 4l6 6-9 9H5v-6z"/><path d="M3 21h18"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>'
  };
  document.querySelectorAll('i[data-i]').forEach(function (el) {
    var s = '<svg class="i ' + (el.className || '') + '" viewBox="0 0 24 24">' + (P[el.dataset.i] || '') + '</svg>';
    el.outerHTML = s;
  });
})();
