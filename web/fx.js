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

  // Parallax background and matrix rain.
  addEventListener('scroll', () => still || document.querySelector('.blob').style.setProperty('--y', scrollY * -.15 + 'px'), { passive: true });
  const c = $('rain'), x = c.getContext('2d');
  let drops = [];
  const size = () => { c.width = innerWidth; c.height = innerHeight; drops = Array.from({ length: Math.ceil(c.width / 16) }, () => Math.random() * c.height); };
  size(); addEventListener('resize', size);
  if (!still) setInterval(() => {
    if (document.hidden) return;
    x.fillStyle = '#14141430'; x.fillRect(0, 0, c.width, c.height);
    x.fillStyle = '#2bee34'; x.font = '14px monospace';
    drops.forEach((y, i) => { x.fillText((Math.random() * 16 | 0).toString(16), i * 16, y); drops[i] = y > c.height && Math.random() > .97 ? 0 : y + 16; });
  }, 70);
})();
