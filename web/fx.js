(() => {
  const $ = id => document.getElementById(id);
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  document.documentElement.classList.add('js');

  const menu = $('menu'), nav = $('nav');
  const toggle = open => {
    menu.setAttribute('aria-expanded', open);
    nav.classList.toggle('open', open);
    nav.inert = !open;
  };
  menu.onclick = () => toggle(menu.getAttribute('aria-expanded') !== 'true');
  nav.onclick = () => toggle(false);
  addEventListener('keydown', e => e.key === 'Escape' && toggle(false));

  const seen = new IntersectionObserver(list => list.forEach(e => e.isIntersecting && e.target.classList.add('in')));
  document.querySelectorAll('.reveal').forEach(el => seen.observe(el));

  const track = $('track');
  document.querySelectorAll('[data-go]').forEach(b => b.onclick = () => track.scrollBy({ left: b.dataset.go * 312, behavior: 'smooth' }));
  $('wrap').onclick = () => document.querySelectorAll('pre').forEach(p => p.classList.toggle('wrap'));

  const cmd = './convert --offline --target box';
  let n = still ? cmd.length : 0;
  (function type() { $('type').textContent = cmd.slice(0, n); if (n++ < cmd.length) setTimeout(type, 60); })();
})();
