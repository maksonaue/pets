'use strict';
const form = document.getElementById('login-form');
const statusBox = document.getElementById('status');
const detail = document.getElementById('status-detail');
const message = document.getElementById('form-message');
const button = document.getElementById('submit');
let healthBusy = false;
let loginBusy = false;

function showState(state) {
  statusBox.className = 'status ' + state;
  statusBox.textContent = state === 'up' ? 'Бэкенд доступен' : 'Бэкенд временно недоступен';
  detail.textContent = state === 'up'
    ? 'Сервер приложения и соединение с базой данных доступны.'
    : 'Фронтенд работает. Ожидаем восстановления бэкенда. Проверка повторяется автоматически.';
}

async function checkHealth() {
  if (healthBusy || loginBusy) return;
  healthBusy = true;
  try {
    const response = await fetch('/backend-health', {cache: 'no-store', signal: AbortSignal.timeout(4000)});
    const data = response.ok ? await response.json() : {};
    showState(response.ok && data.db === true ? 'up' : 'down');
  } catch (_) { showState('down'); }
  finally { healthBusy = false; }
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (loginBusy) return;
  loginBusy = true;
  button.disabled = true;
  message.textContent = '';
  try {
    const response = await fetch('/backend-login', {
      method: 'POST', body: new URLSearchParams(new FormData(form)),
      credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(12000)
    });
    if (!response.ok) {
      showState('down');
      message.textContent = 'Не удалось выполнить вход: сервер приложения временно недоступен. Попробуйте после восстановления.';
      return;
    }
    const destination = new URL(response.url, window.location.origin);
    if (response.redirected && destination.origin === window.location.origin && /^\/(owner|sitter|admin)(\/|$)/.test(destination.pathname)) {
      window.location.assign(destination.pathname + destination.search + destination.hash);
    } else {
      message.textContent = 'Вход не выполнен. Проверьте email и пароль.';
    }
  } catch (_) {
    showState('down');
    message.textContent = 'Нет ответа от бэкенда. Дождитесь восстановления и повторите вход.';
  } finally {
    loginBusy = false;
    button.disabled = false;
  }
});
checkHealth();
setInterval(checkHealth, 3000);
