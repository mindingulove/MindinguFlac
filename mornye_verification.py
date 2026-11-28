"""Manual Mornye verification in a macOS app-owned WebKit window."""
from __future__ import annotations

import sys
import threading
import time
from urllib.parse import urlparse

# Run before page scripts so a grant returned by the page's own verify request
# can be read by the app. Never send the grant to the player or write it to logs.
_CAPTURE = r"""(() => {
  let grant = '';
  const capture = text => { try { const d = JSON.parse(text); if (d && typeof d.grant === 'string') grant = d.grant; } catch (_) {} };
  Object.defineProperty(window, '__mindinguVerificationGrant', { get: () => grant });
  const originalFetch = window.fetch;
  window.fetch = function(...args) { return originalFetch.apply(this, args).then(r => {
    try { if (new URL(r.url, location.href).origin === location.origin) r.clone().text().then(capture).catch(() => {}); } catch (_) {}
    return r;
  }); };
  const originalOpen = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function(method, url, ...args) {
    try { const target = new URL(url, location.href); if (target.origin === location.origin) this.addEventListener('load', () => { try { capture(this.responseText); } catch (_) {} }); } catch (_) {}
    return originalOpen.call(this, method, url, ...args);
  };
})();"""


def make_solver(main_window):
    """Return the Mornye solver contract, using the user's manual verification."""
    def solve(sitekey, siteurl, timeout=45, hold_open_seconds=0, cancel_event=None, browser_info=None):
        del sitekey, hold_open_seconds, browser_info
        parsed = urlparse(siteurl)
        if parsed.scheme != 'https' or not parsed.hostname:
            raise ValueError('Invalid Mornye verification URL')
        import webview
        from PyObjCTools import AppHelper
        from webview.platforms import cocoa

        closed, ready = threading.Event(), threading.Event()
        result = {'error': None}
        window = webview.create_window('Mornye verification — Mindinguflac',
                                       html='<html><body style="background:#090b10;color:white;font-family:sans-serif">Opening verification…</body></html>',
                                       width=720, height=760, min_size=(480, 480), on_top=True,
                                       background_color='#090b10')
        if window is None:
            raise RuntimeError('Could not open the Mornye verification window')

        window.events.closed += closed.set
        def install():
            try:
                instance = cocoa.BrowserView.instances[window.uid]
                script = cocoa.WebKit.WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(
                    _CAPTURE, cocoa.WebKit.WKUserScriptInjectionTimeAtDocumentStart, True)
                instance.webview.configuration().userContentController().addUserScript_(script)
                window.load_url(siteurl)
            except Exception as exc:
                result['error'] = exc
            finally:
                ready.set()
        AppHelper.callAfter(install)
        deadline = time.monotonic() + max(1, int(timeout))
        try:
            if not ready.wait(min(15, max(1, int(timeout)))):
                raise TimeoutError('Verification window did not open')
            if result['error']:
                raise RuntimeError('Could not initialize the verification window') from result['error']
            while time.monotonic() < deadline and not closed.is_set():
                if cancel_event and cancel_event.is_set():
                    raise RuntimeError('Verification cancelled')
                try:
                    current = urlparse(window.get_current_url() or '')
                    if current.scheme == 'https' and current.hostname == parsed.hostname:
                        grant = window.evaluate_js("window.__mindinguVerificationGrant || ''")
                        if isinstance(grant, str) and grant.strip():
                            return '', grant.strip()
                except Exception:
                    pass
                closed.wait(0.5)
            raise TimeoutError('Verification window closed or timed out')
        finally:
            if not closed.is_set():
                try:
                    window.destroy()
                except Exception:
                    pass
            try:
                main_window.show()
            except Exception:
                pass
    return solve


def install(main_window):
    """Install only on macOS after Mornye's utilities extension is configured."""
    if sys.platform != 'darwin':
        return False
    from mornye.extensions.utilities import load_module
    solver = load_module('solver')
    solver.solve_with_callback = make_solver(main_window)
    return True
