// Keep every link visible when scripts are unavailable.
(() => {
  const menu = document.querySelector('nav.menu');
  if (!menu) return;
  const trigger = menu.querySelector('.nav-short button');
  const links = menu.querySelector('ul');
  const narrow = matchMedia('(max-width: 820px)');
  function toggle(open) {
    menu.classList.toggle('expanded', open);
    trigger.setAttribute('aria-expanded', String(open));
  }
  trigger.addEventListener('click', () => toggle(!menu.classList.contains('expanded')));
  menu.addEventListener('keydown', event => {
    if (event.key === 'Escape' && narrow.matches && menu.classList.contains('expanded')) {
      toggle(false);
      trigger.focus();
    }
  });
  links.addEventListener('click', event => {
    if (narrow.matches && event.target.closest('a')) toggle(false);
  });
  if (narrow.addEventListener) narrow.addEventListener('change', () => toggle(false));
  menu.classList.add('ready');
})();
