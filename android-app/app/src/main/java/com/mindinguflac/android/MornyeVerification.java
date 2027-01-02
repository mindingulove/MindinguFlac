package com.mindinguflac.android;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.NotificationManager;
import android.content.Context;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;

import java.lang.ref.WeakReference;
import java.util.Collections;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Hidden signed-session verification with a visible manual fallback. */
public final class MornyeVerification {
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static volatile WeakReference<Activity> activity = new WeakReference<>(null);
    private static volatile Context appContext;
    private static volatile boolean resumed;
    public static final String ACTION_SHOW = "com.mindinguflac.android.VERIFY_MORNYE";
    private static final int NOTIFICATION_ID = 4417;
    private static final AtomicReference<String> pendingUrl = new AtomicReference<>();
    private static final AtomicReference<String> expectedState = new AtomicReference<>();
    private static final LinkedBlockingQueue<String> grants = new LinkedBlockingQueue<>();
    // These fields are used only on the UI thread.
    private static WebView challengeView;
    private static AlertDialog challengeDialog;
    private static volatile boolean manual;

    // Observe only same-origin responses the challenge page already receives.
    // The grant is passed to the Java bridge, never to the player or a log.
    private static final String CAPTURE_SCRIPT = "(() => {"
            + "const capture=t=>{try{const d=JSON.parse(t);"
            + "if(d&&typeof d.grant==='string'&&d.grant.trim()&&window.MindinguMornye)"
            + "window.MindinguMornye.postMessage(d.grant);}catch(_){}};"
            + "const f=window.fetch;window.fetch=function(...a){return f.apply(this,a).then(r=>{"
            + "try{if(new URL(r.url,location.href).origin===location.origin)"
            + "r.clone().text().then(capture).catch(()=>{});}catch(_){}return r;});};"
            + "const o=XMLHttpRequest.prototype.open;XMLHttpRequest.prototype.open=function(m,u,...a){"
            + "try{if(new URL(u,location.href).origin===location.origin)"
            + "this.addEventListener('load',()=>{try{capture(this.responseText);}catch(_){}});}catch(_){}"
            + "return o.call(this,m,u,...a);};})();";

    private MornyeVerification() {}

    public static void attach(Activity current) {
        activity = new WeakReference<>(current);
        appContext = current.getApplicationContext();
    }

    public static void detach(Activity current) {
        if (activity.get() == current) {
            closeView();
            activity = new WeakReference<>(null);
            resumed = false;
        }
    }

    public static void setResumed(Activity current, boolean value) {
        if (activity.get() != current) return;
        resumed = value;
        if (value && pendingUrl.get() != null) showPending(current);
    }

    /** Start in the background; reveal the same WebView if input is needed. */
    public static boolean request(String challengeUrl, String state) {
        Context context = appContext;
        if (context == null || challengeUrl == null || activity.get() == null) return false;
        Uri uri = Uri.parse(challengeUrl);
        if (!"https".equalsIgnoreCase(uri.getScheme()) || uri.getHost() == null) return false;
        grants.clear();
        manual = false;
        expectedState.set(state == null ? "" : state);
        pendingUrl.set(challengeUrl);
        MAIN.post(() -> {
            Activity current = activity.get();
            if (current != null && !current.isFinishing()) showPending(current);
        });
        return true;
    }

    public static void deliver(Uri link) {
        if (link == null || !"mornye".equalsIgnoreCase(link.getScheme())
                || !"session-grant".equalsIgnoreCase(link.getHost())) return;
        deliverGrant(link.getQueryParameter("grant"), link.getQueryParameter("state"));
    }

    private static void deliverGrant(String grant, String state) {
        String expected = expectedState.get();
        if (grant == null || grant.trim().isEmpty() || expected == null || !expected.equals(state)) return;
        grants.offer(grant.trim());
    }

    public static String awaitGrant(long timeoutMs) throws InterruptedException {
        String grant = grants.poll(timeoutMs, TimeUnit.MILLISECONDS);
        return grant == null ? "" : grant;
    }

    public static boolean isManual() { return manual; }
    public static boolean isPending() { return pendingUrl.get() != null; }

    public static void showPending(Activity current) {
        MAIN.post(() -> {
            if (activity.get() != current || pendingUrl.get() == null) return;
            if (challengeView == null) showChallenge(current);
            else if (manual) revealChallenge(current, challengeView);
        });
    }

    @SuppressLint("SetJavaScriptEnabled")
    private static void showChallenge(Activity current) {
        String url = pendingUrl.get();
        if (url == null || current.isFinishing() || current.isDestroyed()) return;
        Uri parsed = Uri.parse(url);
        String origin = "https://" + parsed.getHost() + (parsed.getPort() == -1 ? "" : ":" + parsed.getPort());
        String state = expectedState.get();
        WebView web = new WebView(current);
        challengeView = web;
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(false);
        web.getSettings().setMediaPlaybackRequiresUserGesture(true);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);
        web.setWebChromeClient(new WebChromeClient());
        boolean canBridge = WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER);
        boolean documentStart = WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT);
        if (canBridge) {
            WebViewCompat.addWebMessageListener(web, "MindinguMornye", Collections.singleton(origin),
                    (view, message, sourceOrigin, isMainFrame, replyProxy) -> {
                        if (isMainFrame && "https".equalsIgnoreCase(sourceOrigin.getScheme())
                                && parsed.getHost().equalsIgnoreCase(sourceOrigin.getHost())
                                && (parsed.getPort() == -1 ? 443 : parsed.getPort())
                                   == (sourceOrigin.getPort() == -1 ? 443 : sourceOrigin.getPort())
                                && url.equals(pendingUrl.get())) deliverGrant(message.getData(), state);
                    });
            if (documentStart) WebViewCompat.addDocumentStartJavaScript(web, CAPTURE_SCRIPT, Collections.singleton(origin));
        }
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri target = request.getUrl();
                if ("mornye".equalsIgnoreCase(target.getScheme())) {
                    deliver(target);
                    return true;
                }
                return !"https".equalsIgnoreCase(target.getScheme());
            }
            @Override public void onPageStarted(WebView view, String pageUrl, android.graphics.Bitmap favicon) {
                super.onPageStarted(view, pageUrl, favicon);
                if (canBridge && !documentStart && pageUrl != null && pageUrl.startsWith(origin + "/")) {
                    view.evaluateJavascript(CAPTURE_SCRIPT, null);
                }
            }
        });
        // Keep the first attempt attached and rendering outside the player.
        web.setAlpha(0f);
        web.setTranslationX(-10000f);
        web.setImportantForAccessibility(android.view.View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        float density = current.getResources().getDisplayMetrics().density;
        current.addContentView(web, new android.widget.FrameLayout.LayoutParams(
                Math.round(720 * density), Math.round(760 * density)));
        web.loadUrl(url);
        pollCheckbox(web, 0, 0, 0);
    }

    private static void revealChallenge(Activity current, WebView web) {
        manual = true;
        if (!resumed || current.isFinishing() || current.isDestroyed() || challengeDialog != null) return;
        if (web.getParent() instanceof android.view.ViewGroup)
            ((android.view.ViewGroup)web.getParent()).removeView(web);
        web.setAlpha(1f);
        web.setTranslationX(0f);
        web.setImportantForAccessibility(android.view.View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        AlertDialog dialog = new AlertDialog.Builder(current)
                .setTitle("Complete provider CAPTCHA")
                .setView(web)
                .setNegativeButton("Cancel", (ignored, which) -> finish(false))
                .create();
        challengeDialog = dialog;
        dialog.setOnCancelListener(ignored -> finish(false));
        dialog.show();
        if (dialog.getWindow() != null) dialog.getWindow().setLayout(
                android.view.ViewGroup.LayoutParams.MATCH_PARENT,
                android.view.ViewGroup.LayoutParams.MATCH_PARENT);
    }

    private static final String POINT_SCRIPT = "(() => {"
            + "if(Array.from(document.querySelectorAll('[name=\"cf-turnstile-response\"]')).some(e=>e.value))return null;"
            + "for(const e of document.querySelectorAll('iframe[src*=\"challenges.cloudflare.com\"],.cf-turnstile,[data-sitekey],[name=\"cf-turnstile-response\"]')){"
            + "const c=e.matches('input,textarea')?e.parentElement:e;if(!c)continue;const r=c.getBoundingClientRect();"
            + "if(r.width>=60&&r.height>=35&&r.top>=0&&r.left>=0)return {x:r.left+30,y:r.top+Math.min(32,r.height/2)};}return null;})()";

    private static void pollCheckbox(WebView web, int checks, int clicks, long nextClick) {
        new Handler(Looper.getMainLooper()).postDelayed(() -> {
            if (challengeView != web || pendingUrl.get() == null || !grants.isEmpty() || manual) return;
            if (checks >= 20 || (clicks > 0 && android.os.SystemClock.uptimeMillis() >= nextClick)) {
                Activity current = activity.get();
                if (current != null) revealChallenge(current, web);
                return;
            }
            Uri expected = Uri.parse(pendingUrl.get());
            Uri loaded = Uri.parse(web.getUrl() == null ? "" : web.getUrl());
            if (!"https".equals(loaded.getScheme()) || !expected.getHost().equals(loaded.getHost())
                    || expected.getPort() != loaded.getPort()) {
                pollCheckbox(web, checks + 1, clicks, nextClick);
                return;
            }
            web.evaluateJavascript(POINT_SCRIPT, value -> {
                int count = clicks;
                long next = nextClick;
                try {
                    org.json.JSONObject point = new org.json.JSONObject(value);
                    double x = point.optDouble("x", -1), y = point.optDouble("y", -1);
                    if (clicks < 1 && android.os.SystemClock.uptimeMillis() >= nextClick
                            && x >= 0 && x < 720 && y >= 0 && y < 760) {
                        count++;
                        next = android.os.SystemClock.uptimeMillis() + 3000;
                        float density = web.getResources().getDisplayMetrics().density;
                        long now = android.os.SystemClock.uptimeMillis();
                        for (int action : new int[]{android.view.MotionEvent.ACTION_DOWN, android.view.MotionEvent.ACTION_UP}) {
                            android.view.MotionEvent event = android.view.MotionEvent.obtain(now, now + (action == 1 ? 50 : 0),
                                    action, (float)x * density, (float)y * density, 0);
                            web.dispatchTouchEvent(event);event.recycle();
                        }
                    }
                } catch (Exception ignored) { }
                pollCheckbox(web, checks + 1, count, next);
            });
        }, 500);
    }

    public static void finish(boolean verified) {
        Context context = appContext;
        manual = false;
        pendingUrl.set(null);
        expectedState.set(null);
        MAIN.post(() -> {
            closeView();
            if (context != null) cancelNotification(context);
        });
    }

    private static void closeView() {
        AlertDialog dialog = challengeDialog;
        challengeDialog = null;
        if (dialog != null) {
            dialog.setOnCancelListener(null);
            dialog.dismiss();
        }
        WebView web = challengeView;
        challengeView = null;
        if (web != null) {
            web.stopLoading();
            if (web.getParent() instanceof android.view.ViewGroup)
                ((android.view.ViewGroup)web.getParent()).removeView(web);
            web.destroy();
        }
    }

    private static void cancelNotification(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager != null) manager.cancel(NOTIFICATION_ID);
    }

}
