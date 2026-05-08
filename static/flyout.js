/**
 * PC Monitor — Embeddable Flyout Sidebar
 *
 * Drop this <script> tag into any web app to add a slide-out
 * performance monitor panel on the right edge of the page.
 *
 * Usage:
 *   <script src="http://127.0.0.1:5555/static/flyout.js"></script>
 *
 * Options (set before the script loads):
 *   window.PC_MONITOR_URL   = "http://127.0.0.1:5555"  // monitor origin
 *   window.PC_MONITOR_SIDE  = "right"                   // "left" or "right"
 *   window.PC_MONITOR_KEY   = "F9"                      // toggle key
 *   window.PC_MONITOR_WIDTH = 300                        // panel width in px
 */
(function () {
  'use strict';

  const URL   = (window.PC_MONITOR_URL   || 'http://127.0.0.1:5555').replace(/\/+$/, '');
  const SIDE  = (window.PC_MONITOR_SIDE  || 'right');
  const KEY   = (window.PC_MONITOR_KEY   || 'F9');
  const WIDTH = (window.PC_MONITOR_WIDTH || 300);

  /* ---- prevent double-init ---- */
  if (document.getElementById('pc-mon-flyout')) return;

  /* ---- styles ---- */
  const style = document.createElement('style');
  style.textContent = `
    #pc-mon-flyout {
      position: fixed; top: 0; ${SIDE}: 0;
      width: ${WIDTH}px; height: 100vh;
      z-index: 2147483647;
      transform: translateX(${SIDE === 'right' ? '100%' : '-100%'});
      transition: transform .28s cubic-bezier(.4,0,.2,1),
                  box-shadow .28s ease;
      box-shadow: none;
      pointer-events: auto;
    }
    #pc-mon-flyout.open {
      transform: translateX(0);
      box-shadow: ${SIDE === 'right' ? '-' : ''}4px 0 24px rgba(0,0,0,.45);
    }
    #pc-mon-flyout iframe {
      width: 100%; height: 100%; border: none;
      background: #100e1a; border-radius: 0;
    }
    #pc-mon-tab {
      position: fixed; top: 50%; ${SIDE}: 0;
      transform: translateY(-50%);
      z-index: 2147483646;
      width: 28px; height: 72px;
      background: #161b22; border: 1px solid #30363d;
      ${SIDE === 'right'
        ? 'border-right: none; border-radius: 8px 0 0 8px;'
        : 'border-left: none; border-radius: 0 8px 8px 0;'}
      cursor: pointer;
      display: flex; align-items: center; justify-content: center;
      flex-direction: column; gap: 3px;
      transition: background .2s, ${SIDE} .28s cubic-bezier(.4,0,.2,1);
      opacity: .7;
    }
    #pc-mon-tab:hover { background: #1c2129; opacity: 1; }
    #pc-mon-tab.open {
      ${SIDE}: ${WIDTH}px;
      opacity: 1;
    }
    #pc-mon-tab svg { width: 14px; height: 14px; }
    #pc-mon-tab .label {
      writing-mode: vertical-rl;
      font: 700 8px/1 'Segoe UI', system-ui, sans-serif;
      letter-spacing: 1.2px; text-transform: uppercase;
      color: #8b949e;
    }
    /* scrim behind panel on narrow screens */
    #pc-mon-scrim {
      position: fixed; inset: 0;
      background: rgba(0,0,0,.35);
      z-index: 2147483646;
      opacity: 0; pointer-events: none;
      transition: opacity .28s ease;
    }
    #pc-mon-scrim.open { opacity: 1; pointer-events: auto; }
  `;
  document.head.appendChild(style);

  /* ---- scrim (click to close) ---- */
  const scrim = document.createElement('div');
  scrim.id = 'pc-mon-scrim';
  document.body.appendChild(scrim);

  /* ---- flyout panel ---- */
  const panel = document.createElement('div');
  panel.id = 'pc-mon-flyout';
  const iframe = document.createElement('iframe');
  iframe.src = URL;
  iframe.title = 'PC Performance Monitor';
  iframe.loading = 'lazy';
  panel.appendChild(iframe);
  document.body.appendChild(panel);

  /* ---- edge tab ---- */
  const tab = document.createElement('div');
  tab.id = 'pc-mon-tab';
  tab.title = `Toggle PC Monitor (${KEY})`;
  tab.innerHTML = `
    <svg viewBox="0 0 24 24" fill="none" stroke="#58a6ff" stroke-width="2"
         stroke-linecap="round" stroke-linejoin="round">
      <polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>
    </svg>
    <span class="label">MON</span>
  `;
  document.body.appendChild(tab);

  /* ---- toggle logic ---- */
  let open = false;
  function toggle() {
    open = !open;
    panel.classList.toggle('open', open);
    tab.classList.toggle('open', open);
    scrim.classList.toggle('open', open);
  }

  tab.addEventListener('click', toggle);
  scrim.addEventListener('click', toggle);

  document.addEventListener('keydown', (e) => {
    if (e.key === KEY && !e.ctrlKey && !e.altKey && !e.shiftKey && !e.metaKey) {
      e.preventDefault();
      toggle();
    }
  });
})();
