"""Monochrome verification in app-owned native WebViews.

Desktop uses the same WKWebView/WebView2 runtime as the app. Android uses an
attached Android WebView with a visible fallback for manual completion.
No external browser or CDP server is required.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from urllib.parse import urlsplit

from native_verification import click_hidden_webview as _native_click

_lock = threading.Lock()
_cached: dict = {}
_failed_until = 0.0
_desktop_window = None
_ANDROID_VERIFICATION_TIMEOUT_MS = 120000


class VerificationFailed(RuntimeError):
    """A controlled native-view failure that can be shown in the player."""

    def __init__(self, code: str):
        messages = {
            "cancelled": "Monochrome verification cancelled",
            "timeout": "Monochrome verification timed out. Complete the in-app verification and retry.",
            "unavailable": "Open Mindinguflac to complete Monochrome verification.",
            "rejected": "Monochrome verification failed. Please retry the in-app check.",
        }
        super().__init__(messages.get(code, messages["rejected"]))
        self.cancelled = code == "cancelled"
        # A native-view failure is local, not a rejected upstream session.
        self.http_status = 0

_VERIFY_SCRIPT = r"""(() => {
  if (location.origin !== 'https://monochrome.st') return false;
  if (window.__mindinguMonochrome) return true;
  const state = window.__mindinguMonochrome = {state:'pending',click:false};
  const box = document.createElement('div');
  box.style.cssText='position:fixed;top:0;left:0;width:340px;height:90px;z-index:2147483647;background:white';
  document.body.appendChild(box);
  window.open = () => null;
  const fail = () => {state.state='error';state.click=false;};
  const render = () => {
    try {
      window.turnstile.render(box, {
        sitekey:'0x4AAAAAAGmew3RJQYpSCpQZ', appearance:'interaction-only',
        'before-interactive-callback':()=>{state.click=true;state.point={x:30,y:32};},
        'after-interactive-callback':()=>{state.click=false;},
        'error-callback':fail, 'timeout-callback':fail,
        callback:async token=>{
          state.click=false;
          try {
            const response=await fetch('https://api.jukebox.work/session',{
              method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token})
            });
            if (!response.ok) return fail();
            const data=await response.json();
            state.session=data.session;state.expires=data.expires;
            state.user_agent=navigator.userAgent;state.state='ready';
          } catch (_) {fail();}
        }
      });
    } catch (_) {fail();}
  };
  if (window.turnstile) render();
  else {
    const script=document.createElement('script');
    script.src='https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
    script.onload=render;script.onerror=fail;document.head.appendChild(script);
  }
  return true;
})();"""
_READ_SCRIPT = "window.__mindinguMonochrome || {state:'pending',click:false}"


def set_desktop_window(window) -> None:
    global _desktop_window
    _desktop_window = window


def current_session() -> dict:
    with _lock:
        return dict(_cached) if _cached.get("expires", 0) > time.time() + 60 else {}


def invalidate_session() -> None:
    global _cached
    with _lock:
        _cached = {}


def playback_session() -> dict:
    global _cached, _failed_until
    with _lock:
        if _cached.get("expires", 0) > time.time() + 60:
            return dict(_cached)
        if time.time() < _failed_until:
            raise RuntimeError("Monochrome verification is temporarily unavailable")
        try:
            if os.environ.get("MINDINGUFLAC_ANDROID") == "1":
                from java import jclass
                result = json.loads(str(jclass("com.mindinguflac.android.MonochromeVerification")
                                        .requestSession(_VERIFY_SCRIPT, _ANDROID_VERIFICATION_TIMEOUT_MS)))
                if result.get("error"):
                    raise VerificationFailed(str(result["error"]))
            else:
                result = _desktop_session(timeout=55)
            session = result.get("session")
            expires = float(result.get("expires") or 0)
            if (not isinstance(session, str) or not session or len(session) > 8192
                    or not time.time() + 60 < expires < time.time() + 86400
                    or not isinstance(result.get("user_agent"), str)):
                raise RuntimeError("Invalid Monochrome session")
            _cached = {"session": session, "expires": expires, "user_agent": result["user_agent"]}
            _failed_until = 0
            return dict(_cached)
        except VerificationFailed as exc:
            _failed_until = 0 if exc.cancelled else time.time() + 15
            raise
        except Exception:
            _failed_until = time.time() + 60
            raise RuntimeError("Monochrome automatic WebView verification failed") from None


def _desktop_session(timeout: float) -> dict:
    if _desktop_window is None or sys.platform not in {"darwin", "win32"}:
        raise RuntimeError("Native desktop WebView is not running")
    import webview
    deadline = time.monotonic() + timeout
    window = webview.create_window("Monochrome verification", "https://monochrome.st/",
                                   width=400, height=300, hidden=True, js_api=None)
    if window is None:
        raise RuntimeError("Could not create hidden verification WebView")
    clicks, next_click = 0, 0.0
    try:
        while time.monotonic() < deadline:
            current = urlsplit(window.get_current_url() or "")
            if current.scheme == "https" and current.netloc == "monochrome.st":
                try:
                    window.evaluate_js(_VERIFY_SCRIPT)
                    result = window.evaluate_js(_READ_SCRIPT)
                    if isinstance(result, dict):
                        if result.get("state") == "ready":
                            return result
                        if result.get("state") == "error":
                            raise RuntimeError("Provider rejected WebView verification")
                        if result.get("click") and clicks < 3 and time.monotonic() >= next_click:
                            _native_click(window, result.get("point") or {})
                            clicks += 1
                            next_click = time.monotonic() + 3
                except webview.errors.JavascriptException:
                    pass  # The document may still be finishing navigation.
            time.sleep(0.25)
        raise TimeoutError("Monochrome WebView verification timed out")
    finally:
        window.destroy()
