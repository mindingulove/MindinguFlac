"""Mornye verification with a hidden first attempt and visible manual fallback."""
from __future__ import annotations

import sys
import threading
import time
from urllib.parse import urlparse
from native_verification import TURNSTILE_POINT_SCRIPT, click_hidden_webview

# Run before page scripts so a grant returned by the page's own verify request
# can be read by the app. Never send the grant to the player or write it to logs.
_CAPTURE = r"""(() => {
  window.open = () => null;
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
    """Return Mornye's grant contract, revealing stalled checks for manual input."""
    def solve(sitekey, siteurl, timeout=45, hold_open_seconds=0, cancel_event=None, browser_info=None):
        del sitekey, hold_open_seconds, browser_info
        parsed = urlparse(siteurl)
        if parsed.scheme != 'https' or not parsed.hostname:
            raise ValueError('Invalid Mornye verification URL')
        import webview
        closed, ready = threading.Event(), threading.Event()
        result = {'error': None, 'manual': False}
        window = webview.create_window('Mornye verification — Mindinguflac',
                                       html='<html><body style="background:#090b10;color:white;font-family:sans-serif">Opening verification…</body></html>',
                                       width=720, height=760, min_size=(480, 480), hidden=True,
                                       background_color='#090b10')
        if window is None:
            raise RuntimeError('Could not open the Mornye verification window')

        window.events.closed += closed.set

        def install_capture():
            try:
                if sys.platform == 'darwin':
                    from webview.platforms import cocoa
                    instance = cocoa.BrowserView.instances[window.uid]
                    script = cocoa.WebKit.WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(
                        _CAPTURE, cocoa.WebKit.WKUserScriptInjectionTimeAtDocumentStart, True)
                    instance.webview.configuration().userContentController().addUserScript_(script)
                else:
                    from webview.platforms.winforms import BrowserView
                    core = BrowserView.instances[window.uid].browser.webview.CoreWebView2
                    result['script'] = core.AddScriptToExecuteOnDocumentCreatedAsync(
                        'if (window === window.top) {' + _CAPTURE + '}')
            except Exception as exc:
                result['error'] = exc
            finally:
                ready.set()

        from mornye_runtime import verification_pending, verification_manual
        verification_pending.set()
        deadline = time.monotonic() + max(1, int(timeout))
        try:
            # Wait for the placeholder so the native browser exists before
            # registering the document-start script, including on WebView2.
            if not window.events.loaded.wait(min(15, max(1, int(timeout)))):
                raise TimeoutError('Verification browser did not initialize')
            if sys.platform == 'darwin':
                from PyObjCTools import AppHelper
                dispatch = AppHelper.callAfter
            else:
                from System import Action
                from webview.platforms.winforms import BrowserView
                form = BrowserView.instances[window.uid]
                def dispatch(callback):
                    form.BeginInvoke(Action(callback))

            dispatch(install_capture)
            if not ready.wait(max(0, deadline - time.monotonic())):
                raise TimeoutError('Verification window did not open')
            if result['error']:
                raise RuntimeError('Could not initialize the verification window') from result['error']
            if 'script' in result and not result['script'].Wait(max(0, int((deadline - time.monotonic()) * 1000))):
                raise TimeoutError('Verification script did not initialize')
            window.load_url(siteurl)
            automatic_deadline = time.monotonic() + 10
            clicks, next_click = 0, 0.0

            def reveal():
                try:
                    if not closed.is_set():
                        window.restore()
                        window.show()
                        verification_manual.set()
                except Exception as exc:
                    result['error'] = exc

            while time.monotonic() < deadline and not closed.is_set():
                if cancel_event and cancel_event.is_set():
                    raise RuntimeError('Verification cancelled')
                try:
                    current = urlparse(window.get_current_url() or '')
                    if current.scheme == 'https' and current.hostname == parsed.hostname:
                        grant = window.evaluate_js("window.__mindinguVerificationGrant || ''")
                        if isinstance(grant, str) and grant.strip():
                            return '', grant.strip()
                        if not result['manual'] and clicks < 1 and time.monotonic() >= next_click:
                            point = window.evaluate_js(TURNSTILE_POINT_SCRIPT)
                            if isinstance(point, dict):
                                click_hidden_webview(window, point, width=720, height=760)
                                clicks += 1
                                next_click = time.monotonic() + 3
                except Exception:
                    pass
                now = time.monotonic()
                if not result['manual'] and (now >= automatic_deadline or (clicks and now >= next_click)):
                    result['manual'] = True
                    deadline = max(deadline, now + 120)
                    dispatch(reveal)
                if result['error']:
                    raise RuntimeError('Could not display the verification window') from result['error']
                closed.wait(0.5)
            raise TimeoutError('Verification window closed or timed out')
        finally:
            verification_manual.clear()
            verification_pending.clear()
            if not closed.is_set():
                try:
                    window.destroy()
                except Exception:
                    pass
    return solve


def install(main_window):
    """Install the native solver with a manual fallback after Mornye's utilities are configured."""
    if sys.platform not in ('darwin', 'win32'):
        return False
    from mornye.extensions.utilities import load_module
    solver = load_module('solver')
    solver.solve_with_callback = make_solver(main_window)
    return True
