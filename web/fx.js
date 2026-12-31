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

  // Starfield adapted from big-things (MIT, see THIRD_PARTY.md).
  const c = $('sky'), x = c.getContext('2d');
  const rand = (a, b) => a + Math.random() * (b - a);
  let stars = [];
  const star = () => {
    const comet = Math.random() < .03;
    return { x: rand(0, c.width), y: rand(0, c.height), r: rand(.5, comet ? 2 : 1.6), v: comet ? rand(3, 6) : rand(.05, .3), a: rand(.2, .9), comet };
  };
  const draw = () => {
    x.clearRect(0, 0, c.width, c.height);
    for (const s of stars) {
      s.x += s.v; s.y -= s.v;
      if (s.x > c.width || s.y < 0) Object.assign(s, star(), { x: rand(-c.width / 2, c.width), y: c.height });
      x.fillStyle = `rgba(226,225,${s.comet ? 224 : 180},${s.a})`;
      x.beginPath(); x.arc(s.x, s.y, s.r, 0, 7); x.fill();
      if (s.comet) for (let i = 1; i < 20; i++) { x.globalAlpha = 1 - i / 20; x.fillRect(s.x - s.v * i, s.y + s.v * i, 1.5, 1.5); }
      x.globalAlpha = 1;
    }
    if (!still) requestAnimationFrame(draw);
  };
  const size = () => {
    c.width = innerWidth; c.height = innerHeight;
    stars = Array.from({ length: Math.min(300, c.width * .25 | 0) }, star);
    if (still) draw();
  };
  addEventListener('resize', size);
  size();
  if (!still) draw();
  addEventListener('scroll', () => still || $('scene').style.setProperty('--y', Math.max(0, 60 - scrollY * .1) + 'px'), { passive: true });
})();
