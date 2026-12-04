// Cada categoria tem a sua própria vista e participa no histórico do navegador.
(function () {
  const menu = document.getElementById('account-menu');
  const sections = {
    account: document.getElementById('account-section'),
    settings: document.getElementById('settings-section'),
    security: document.getElementById('security-section')
  };
  // A ordem define se a nova vista entra pela direita ou pela esquerda.
  const order = { account: 0, settings: 1, security: 2 };
  const slides = {
    forwards: [{ opacity: 0, transform: 'translateX(22px)' }, { opacity: 1, transform: 'translateX(0)' }],
    back: [{ opacity: 0, transform: 'translateX(-22px)' }, { opacity: 1, transform: 'translateX(0)' }]
  };
  let active = null;
  let direction = 1;

  function animate(view) {
    if (typeof view.animate !== 'function') return;
    const reduced = document.documentElement.dataset.motion === 'reduced' ||
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduced) return;
    view.animate(slides[direction < 0 ? 'back' : 'forwards'], { duration: 220, easing: 'ease-out' });
  }

  function showSection(focus) {
    const key = location.hash.slice(1);
    const next = Object.hasOwn(sections, key) ? key : null;
    const previous = active === null ? -1 : order[active] ?? -1;
    const current = next === null ? -1 : order[next];
    if (next !== null) direction = current < previous ? -1 : 1;
    if (active && active !== next) {
      sections[active].dispatchEvent(new Event('schoolcore:section-leave'));
    }
    menu.hidden = next !== null;
    for (const [name, section] of Object.entries(sections)) {
      section.hidden = name !== next;
    }
    active = next;
    // A nova vista aparece antes de validar a animação de entrada.
    animate(next === null ? menu : sections[next]);
    if (focus && next) sections[next].querySelector('h2').focus();
    if (focus && !next) menu.querySelector('.account-menu a').focus();
  }

  window.addEventListener('hashchange', () => showSection(true));
  showSection(false);
})();
