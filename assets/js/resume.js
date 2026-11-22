// Section reveal and skill-bar animation for /resume/ (layouts/_default/resume.html).
// Moved out of an inline <script> so the Content-Security-Policy does not need 'unsafe-inline'.
(function () {
  const sections = document.querySelectorAll('.cv-section');
  const sObs = new IntersectionObserver(entries => {
    entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('visible'); sObs.unobserve(e.target); }});
  }, { threshold: 0.1 });
  sections.forEach(s => sObs.observe(s));

  const fills = document.querySelectorAll('.cv-skill-fill');
  const fObs = new IntersectionObserver(entries => {
    entries.forEach(e => { if (e.isIntersecting) { e.target.style.width = e.target.dataset.w + '%'; fObs.unobserve(e.target); }});
  }, { threshold: 0.5 });
  fills.forEach((f, i) => { f.style.transitionDelay = (i * 120) + 'ms'; fObs.observe(f); });
})();
