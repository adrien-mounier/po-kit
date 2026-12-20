// One subject at a time. A click or Enter on a subject opens it; up and down go from one subject
// to the next; Escape comes back to the list. Without this script the page shows every subject
// under the list, and nothing is lost.
(function () {
  document.documentElement.classList.add('js');
  var slide = document.getElementById('s1');
  var overview = slide.querySelector('.overview'), split = slide.querySelector('.split');
  var rows = [].slice.call(overview.querySelectorAll('.subject.row'));
  var rail = [].slice.call(split.querySelectorAll('.rail a'));
  var panes = [].slice.call(split.querySelectorAll('.pane'));
  var cur = -1;
  split.hidden = true;

  function open(i, quiet) {
    if (!panes[i]) return;
    cur = i;
    overview.hidden = true; split.hidden = false;
    panes.forEach(function (p, n) { p.classList.toggle('is-on', n === i); });
    rail.forEach(function (a, n) { if (n === i) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); });
    panes[i].querySelector('.scroll').scrollTop = 0;
    panes[i].querySelectorAll('[data-step]').forEach(function (button) {
      button.disabled = !panes[i + +button.dataset.step];
    });
    if (location.hash !== '#' + panes[i].id) history.replaceState(null, '', '#' + panes[i].id);
    if (!quiet) rail[i].focus({ preventScroll: true });
    rail[i].scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' });
  }
  function close() {
    var was = cur; cur = -1;
    split.hidden = true; overview.hidden = false;
    if (location.hash.indexOf('#sujet-') === 0) history.replaceState(null, '', '#s1');
    if (was > -1) rows[was].focus({ preventScroll: true });
  }

  slide.addEventListener('click', function (e) {
    var row = e.target.closest('.subject.row'), a = e.target.closest('.rail a'), step = e.target.closest('[data-step]');
    if (row) { e.preventDefault(); open(rows.indexOf(row)); }
    else if (a) { e.preventDefault(); open(rail.indexOf(a)); }
    else if (step) open(cur + +step.dataset.step);
    else if (e.target.closest('.back')) { e.preventDefault(); close(); }
  });

  // On the last row of the list, down is left to the browser: it goes on to the next screen.
  document.addEventListener('keydown', function (e) {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.target.closest && e.target.closest('summary, input, textarea, select, [contenteditable]')) return;
    // A subject may remain selected while the PO visits another screen. Its keys do not own it.
    var box = slide.getBoundingClientRect();
    if (box.bottom <= 0 || box.top >= innerHeight || Math.abs(box.top) > innerHeight / 2) return;
    var dir = e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : e.key === 'ArrowUp' || e.key === 'ArrowLeft' ? -1 : 0;
    if (e.key === 'Escape' && cur > -1) { e.preventDefault(); close(); return; }
    if (!dir) return;
    if (cur > -1) { if (panes[cur + dir]) { e.preventDefault(); open(cur + dir); } return; }
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') return;
    var at = rows.indexOf(document.activeElement);
    if (at > -1 && rows[at + dir]) { e.preventDefault(); rows[at + dir].focus(); }
  });

  // An address that names a subject opens it.
  var named = panes.map(function (p) { return '#' + p.id; }).indexOf(location.hash);
  if (named > -1) open(named, true);
  window.addEventListener('hashchange', function () {
    var index = panes.map(function (p) { return '#' + p.id; }).indexOf(location.hash);
    if (index > -1) open(index, true);
    else if (location.hash === '#s1') close();
  });
})();
