package com.mindinguflac.android;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.lang.ref.WeakReference;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import java.util.concurrent.atomic.AtomicBoolean;

/** App-owned verification with a visible fallback when the check needs input. */
public final class MonochromeVerification {
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static volatile WeakReference<Activity> activity = new WeakReference<>(null);
    private static final AtomicReference<Task> active = new AtomicReference<>();
    private static final String READ = "window.__mindinguMonochrome || {state:'pending',click:false}";

    private MonochromeVerification() {}

    public static void attach(Activity current) { activity = new WeakReference<>(current); }

    public static void detach(Activity current) {
        if (activity.get() == current) {
            activity = new WeakReference<>(null);
            Task task = active.get();
            if (task != null) task.finish("{\"error\":\"cancelled\"}");
        }
    }

    public static String requestSession(String script, long timeoutMs) throws InterruptedException {
        if (Looper.myLooper() == Looper.getMainLooper()) return "{\"error\":\"unavailable\"}";
        Activity current = activity.get();
        if (current == null || current.isFinishing() || current.isDestroyed()) return "{\"error\":\"unavailable\"}";
        Task task = new Task(current, script);
        if (!active.compareAndSet(null, task)) return "{\"error\":\"unavailable\"}";
        try {
            MAIN.post(task::start);
            if (!task.done.await(Math.max(1000, Math.min(timeoutMs, 120000)), TimeUnit.MILLISECONDS))
                task.finish("{\"error\":\"timeout\"}");
            return task.result.get();
        } finally {
            active.compareAndSet(task, null);
            task.finish("{\"error\":\"cancelled\"}");
        }
    }

    private static boolean official(String value) {
        Uri url = Uri.parse(value == null ? "" : value);
        return "https".equals(url.getScheme()) && "monochrome.st".equals(url.getHost())
                && (url.getPort() == -1 || url.getPort() == 443);
    }

    private static final class Task {
        final Activity owner;
        final String script;
        final CountDownLatch done = new CountDownLatch(1);
        final AtomicReference<String> result = new AtomicReference<>("{}");
        final AtomicBoolean completed = new AtomicBoolean();
        WebView view;
        AlertDialog dialog;
        boolean injected;
        boolean manual;
        int generation;

        Task(Activity owner, String script) { this.owner = owner; this.script = script; }

        @SuppressLint("SetJavaScriptEnabled")
        void start() {
            if (completed.get() || owner.isFinishing() || owner.isDestroyed()) { finish("{\"error\":\"unavailable\"}"); return; }
            view = new WebView(owner);
            view.getSettings().setJavaScriptEnabled(true);
            view.getSettings().setDomStorageEnabled(true);
            view.getSettings().setAllowFileAccess(false);
            view.getSettings().setAllowContentAccess(false);
            view.getSettings().setMediaPlaybackRequiresUserGesture(true);
            view.setWebChromeClient(new WebChromeClient());
            CookieManager.getInstance().setAcceptCookie(true);
            CookieManager.getInstance().setAcceptThirdPartyCookies(view, true);
            view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
            view.setAlpha(0f);
            view.setTranslationX(-10000f);
            float density = owner.getResources().getDisplayMetrics().density;
            owner.addContentView(view, new FrameLayout.LayoutParams(Math.round(400 * density), Math.round(300 * density)));
            view.setWebViewClient(new WebViewClient() {
                @Override public void onPageStarted(WebView web, String url, android.graphics.Bitmap favicon) {
                    generation++;
                    injected = false;
                }
                @Override public boolean shouldOverrideUrlLoading(WebView web, WebResourceRequest request) {
                    return request.isForMainFrame() && !official(request.getUrl().toString());
                }
                @Override public WebResourceResponse shouldInterceptRequest(WebView web, WebResourceRequest request) {
                    Uri url = request.getUrl();
                    String path = url.getPath() == null ? "" : url.getPath();
                    // Verification loads no audio, even if the landing page changes.
                    if (("api.jukebox.work".equals(url.getHost()) && path.startsWith("/v2/"))
                            || path.matches("(?i).*\\.(flac|mp3|m4a|aac|ogg|wav|mp4)$")) {
                        return new WebResourceResponse("text/plain", "UTF-8", new ByteArrayInputStream(new byte[0]));
                    }
                    return null;
                }
                @Override public void onPageFinished(WebView web, String url) {
                    if (!injected && official(url) && !completed.get()) {
                        injected = true;
                        int page = generation;
                        web.evaluateJavascript(script, ignored -> poll(page));
                    }
                }
                @Override public void onReceivedError(WebView web, WebResourceRequest request, WebResourceError error) {
                    if (request.isForMainFrame()) finish("{\"error\":\"unavailable\"}");
                }
            });
            view.loadUrl("https://monochrome.st/");
            MAIN.postDelayed(() -> {
                if (!completed.get() && !manual && view != null) {
                    reveal();
                    // Restart the challenge after making the WebView visible.
                    if (!completed.get()) view.reload();
                }
            }, 10000);
        }

        void poll(int page) {
            if (completed.get() || view == null || page != generation || !injected) return;
            if (!official(view.getUrl())) { finish("{\"error\":\"unavailable\"}"); return; }
            view.evaluateJavascript(READ, value -> {
                if (completed.get() || page != generation) return;
                try {
                    JSONObject state = new JSONObject(value);
                    if ("ready".equals(state.optString("state"))) { finish(value); return; }
                    boolean failed = "error".equals(state.optString("state"));
                    if (!manual && (failed || state.optBoolean("click"))) {
                        reveal();
                        if (!completed.get()) view.reload();
                        return;
                    }
                    if (failed) { finish("{\"error\":\"rejected\"}"); return; }
                } catch (Exception ignored) { }
                MAIN.postDelayed(() -> poll(page), 250);
            });
        }

        void reveal() {
            if (completed.get() || view == null || manual) return;
            if (owner.isFinishing() || owner.isDestroyed()) { finish("{\"error\":\"unavailable\"}"); return; }
            manual = true;
            if (view.getParent() instanceof ViewGroup) ((ViewGroup) view.getParent()).removeView(view);
            view.setAlpha(1f);
            view.setTranslationX(0f);
            view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
            dialog = new AlertDialog.Builder(owner)
                    .setTitle("Complete Monochrome verification")
                    .setView(view)
                    .setNegativeButton("Cancel", (ignored, which) -> finish("{\"error\":\"cancelled\"}"))
                    .create();
            dialog.setOnCancelListener(ignored -> finish("{\"error\":\"cancelled\"}"));
            dialog.show();
            if (dialog.getWindow() != null) dialog.getWindow().setLayout(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
        }

        void finish(String value) {
            if (!completed.compareAndSet(false, true)) return;
            result.set(value);
            done.countDown();
            MAIN.post(() -> {
                if (dialog != null) { dialog.dismiss(); dialog = null; }
                if (view == null) return;
                view.stopLoading();
                if (view.getParent() instanceof ViewGroup) ((ViewGroup) view.getParent()).removeView(view);
                view.destroy();
                view = null;
            });
        }
    }
}
