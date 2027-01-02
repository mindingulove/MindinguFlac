"""Bounded native input for app-owned hidden verification WebViews."""
from __future__ import annotations
import json
import sys
import time

TURNSTILE_POINT_SCRIPT = r"""(() => {
  if (Array.from(document.querySelectorAll('[name="cf-turnstile-response"]')).some(e=>e.value)) return null;
  const selectors='iframe[src*="challenges.cloudflare.com"],.cf-turnstile,[data-sitekey],[name="cf-turnstile-response"]';
  for (const element of document.querySelectorAll(selectors)) {
    const candidate=element.matches('input,textarea') ? element.parentElement : element;
    if (!candidate) continue;
    const rect=candidate.getBoundingClientRect();
    if (rect.width>=60 && rect.height>=35 && rect.top>=0 && rect.left>=0)
      return {x:rect.left+30,y:rect.top+Math.min(32,rect.height/2)};
  }
  return null;
})()"""

def click_hidden_webview(window, point: dict, width: int = 400, height: int = 300) -> None:
    """Send bounded native input only to this hidden verification WebView."""
    x, y = float(point.get("x", -1)), float(point.get("y", -1))
    if not (0 <= x < width and 0 <= y < height):
        return
    if sys.platform == "darwin":
        from PyObjCTools import AppHelper
        from webview.platforms.cocoa import BrowserView
        from AppKit import NSEvent, NSLeftMouseDown, NSLeftMouseUp

        def click():
            instance = BrowserView.instances.get(window.uid)
            if instance is None:
                return
            view = instance.webview
            location = view.convertPoint_toView_((x, view.bounds().size.height - y), None)
            for event_type, method in ((NSLeftMouseDown, view.mouseDown_), (NSLeftMouseUp, view.mouseUp_)):
                event = NSEvent.mouseEventWithType_location_modifierFlags_timestamp_windowNumber_context_eventNumber_clickCount_pressure_(
                    event_type, location, 0, time.monotonic(), view.window().windowNumber(), None, 0, 1,
                    1.0 if event_type == NSLeftMouseDown else 0.0)
                method(event)
        AppHelper.callAfter(click)
    elif sys.platform == "win32":
        from System import Action
        from webview.platforms.winforms import BrowserView
        instance = BrowserView.instances[window.uid]

        def click():
            core = instance.browser.webview.CoreWebView2
            for event_type in ("mousePressed", "mouseReleased"):
                core.CallDevToolsProtocolAsync("Input.dispatchMouseEvent", json.dumps({
                    "type": event_type, "x": x, "y": y, "button": "left", "clickCount": 1,
                }))
        instance.BeginInvoke(Action(click))
