(function () {
  const translate = (key) => window.schoolcoreI18n ? window.schoolcoreI18n.t(key) : key;
  const section = document.getElementById('security-section');
  const unlock = document.getElementById('security-unlock-form');
  const controls = document.getElementById('security-controls');
  const status = document.getElementById('security-status');
  const current = document.getElementById('security-current-password');
  const email = document.getElementById('security-email');
  const password = document.getElementById('security-new-password');
  const confirm = document.getElementById('security-confirm-password');
  let timer;
  let unlocked = false;
  let generation = 0;
  let statusKey = '';

  function setStatus(key = '') {
    // Keeping the key allows retranslating when the language changes.
    statusKey = key;
    status.textContent = key ? translate(key) : '';
  }

  function reset(message = '') {
    // Invalidate delayed responses and clear passwords from the fields.
    generation++;
    clearTimeout(timer);
    unlocked = false;
    controls.hidden = true;
    unlock.hidden = false;
    current.value = email.value = password.value = confirm.value = '';
    setStatus(message);
  }
  window.addEventListener('schoolcore:language', () => setStatus(statusKey));
  function lock() {
    const wasUnlocked = unlocked;
    reset();
    // Even if this request fails, the server limits how long the unlock lasts.
    if (wasUnlocked) fetch('../../api/security/lock', { method: 'POST', keepalive: true }).catch(() => {});
  }
  section.addEventListener('schoolcore:section-leave', lock);
  window.addEventListener('pagehide', lock);

  async function post(path, data) {
    return fetch('../../api/security/' + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
  }
  async function forbiddenMessage(response) {
    const data = await response.json().catch(() => ({}));
    if (data.detail === 'Invalid origin') return 'The server rejected this address. Ask your administrator to check APP_ORIGIN.';
    if (data.detail === 'Reauthentication required') return 'Acesso expirado. Confirma novamente a password.';
    return 'Não foi possível verificar. Tenta novamente.';
  }
  unlock.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = unlock.querySelector('button');
    button.disabled = true;
    const attempt = generation;
    setStatus('A verificar…');
    try {
      const response = await post('unlock', { password: current.value });
      current.value = '';
      // The section may have been closed while the server was checking the password.
      if (attempt !== generation || section.hidden) {
        if (response.ok) fetch('../../api/security/lock', { method: 'POST', keepalive: true }).catch(() => {});
        return;
      }
      if (!response.ok) {
        const message = response.status === 403 ? await forbiddenMessage(response)
          : response.status === 429 ? 'Demasiadas tentativas. Aguarda e tenta novamente.'
          : response.status === 401 ? 'Password incorreta ou sessão expirada.' : 'Não foi possível verificar. Tenta novamente.';
        if (attempt === generation) setStatus(message);
        return;
      }
      unlocked = true;
      unlock.hidden = true;
      controls.hidden = false;
      setStatus();
      timer = setTimeout(() => { lock(); setStatus('Acesso expirado. Confirma novamente a password.'); }, 300000);
      email.focus();
    } catch (error) { if (attempt === generation) setStatus('Não foi possível contactar o servidor.'); }
    finally { button.disabled = false; }
  });
  document.getElementById('security-email-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = event.currentTarget.querySelector('button');
    button.disabled = true;
    try {
      const response = await post('email', { email: email.value });
      if (response.status === 403) { reset(await forbiddenMessage(response)); return; }
      if (!response.ok) throw new Error();
      const data = await response.json();
      window.dispatchEvent(new CustomEvent('schoolcore:email-changed', { detail: data.email }));
      email.value = '';
      setStatus('Email atualizado.');
    } catch (error) { setStatus('Não foi possível alterar o email.'); }
    finally { button.disabled = false; }
  });
  document.getElementById('security-password-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    if (password.value !== confirm.value) { setStatus('As passwords não coincidem.'); return; }
    if (!window.confirm(translate('Alterar a password e terminar todas as sessões?'))) return;
    const button = event.currentTarget.querySelector('button');
    button.disabled = true;
    try {
      const response = await post('password', { password: password.value });
      if (response.status === 403) { reset(await forbiddenMessage(response)); return; }
      if (!response.ok) throw new Error();
      reset();
      (window.self !== window.top ? window.top : window).location.replace('/pages/login/index.html');
    } catch (error) { setStatus('Não foi possível confirmar a alteração. Tenta iniciar sessão com a nova password.'); }
    finally { button.disabled = false; }
  });
})();
