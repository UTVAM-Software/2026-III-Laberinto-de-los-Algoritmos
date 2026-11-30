/* Mantiene la partida y sus controles en la pestaña actual. */
(() => {
  const buttons = document.querySelectorAll('[data-fullscreen]');
  if (!buttons.length) return;
  let pending = false;
  const fallback = () => document.body.classList.contains('presentation-mode');
  const sync = () => {
    const native = Boolean(document.fullscreenElement);
    document.body.classList.toggle('screen-mode', native || fallback());
    buttons.forEach(button => {
      button.textContent = native ? 'Salir de pantalla completa' : fallback() ? 'Salir de vista ampliada' : 'Pantalla completa';
      button.setAttribute('aria-pressed', String(native || fallback()));
      button.disabled = pending;
    });
  };
  buttons.forEach(button => button.addEventListener('click', async () => {
    if (pending) return;
    pending = true;
    sync();
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else if (fallback()) document.body.classList.remove('presentation-mode');
      else if (document.fullscreenEnabled && document.documentElement.requestFullscreen) {
        try { await document.documentElement.requestFullscreen(); }
        catch { document.body.classList.add('presentation-mode'); }
      } else document.body.classList.add('presentation-mode');
    } catch {
      // Una salida rechazada no debe dejar una promesa sin manejar.
    } finally {
      // Si el navegador rechaza salir, se conserva el estado real y puede reintentarse.
      pending = false;
      sync();
    }
  }));
  document.addEventListener('fullscreenchange', sync);
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      document.body.classList.remove('presentation-mode');
      sync();
    }
  });
  sync();
})();

/* Ajusta el tablero dinámico al alto disponible sin reducir preguntas ni cortar controles. */
(() => {
  const stage = document.getElementById?.('stage');
  if (!stage || typeof ResizeObserver === 'undefined') return;
  let frame;
  const fit = () => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => {
      const maze = stage.querySelector(':scope.is-board .maze');
      if (!maze) return;
      const bounds = maze.getBoundingClientRect();
      const stageBounds = stage.getBoundingClientRect();
      const after = stageBounds.bottom - bounds.bottom;
      const available = window.innerHeight - (bounds.top + window.scrollY) - after - 32;
      // Pantallas muy bajas conservan legibilidad y desplazamiento vertical.
      const size = Math.max(200, Math.min(520, available));
      const value = `${Math.floor(size)}px`;
      if (stage.style.getPropertyValue('--board-size') !== value) stage.style.setProperty('--board-size', value);
    });
  };
  new ResizeObserver(fit).observe(stage);
  new MutationObserver(fit).observe(stage, {childList: true, subtree: true});
  window.addEventListener('resize', fit);
  document.addEventListener('fullscreenchange', fit);
  fit();
})();
