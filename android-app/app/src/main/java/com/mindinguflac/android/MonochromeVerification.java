package com.mindinguflac.android;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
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

/** Hidden app-owned verification; no browser app, dialog, or JavaScript bridge. */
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
            if (task != null) task.finish("{}");
        }
    }

    public static String requestSession(String script, long timeoutMs) throws InterruptedException {
        if (Looper.myLooper() == Looper.getMainLooper()) return "{}";
        Activity current = activity.get();
        if (current == null || current.isFinishing() || current.isDestroyed()) return "{}";
        Task task = new Task(current, script);
        if (!active.compareAndSet(null, task)) return "{}";
        try {
            MAIN.post(task::start);
            task.done.await(Math.max(1000, Math.min(timeoutMs, 60000)), TimeUnit.MILLISECONDS);
            return task.result.get();
        } finally {
            active.compareAndSet(task, null);
            task.finish(task.result.get());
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
        WebView view;
        boolean injected;
        int clicks;
        long nextClick;

        Task(Activity owner, String script) { this.owner = owner; this.script = script; }

        @SuppressLint("SetJavaScriptEnabled")
        void start() {
            if (done.getCount() == 0 || owner.isFinishing() || owner.isDestroyed()) { finish("{}"); return; }
            view = new WebView(owner);
            view.getSettings().setJavaScriptEnabled(true);
            view.getSettings().setDomStorageEnabled(true);
            view.getSettings().setAllowFileAccess(false);
            view.getSettings().setAllowContentAccess(false);
            view.getSettings().setMediaPlaybackRequiresUserGesture(true);
            CookieManager.getInstance().setAcceptThirdPartyCookies(view, true);
            view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
            view.setAlpha(0f);
            view.setTranslationX(-10000f);
            float density = owner.getResources().getDisplayMetrics().density;
            owner.addContentView(view, new FrameLayout.LayoutParams(Math.round(400 * density), Math.round(300 * density)));
            view.setWebViewClient(new WebViewClient() {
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
                    if (!injected && official(url) && done.getCount() != 0) {
                        injected = true;
                        web.evaluateJavascript(script, ignored -> poll());
                    }
                }
            });
            view.loadUrl("https://monochrome.st/");
        }

        void poll() {
            if (done.getCount() == 0 || view == null) return;
            if (!official(view.getUrl())) { finish("{}"); return; }
            view.evaluateJavascript(READ, value -> {
                if (done.getCount() == 0) return;
                try {
                    JSONObject state = new JSONObject(value);
                    if ("ready".equals(state.optString("state"))) { finish(value); return; }
                    if ("error".equals(state.optString("state"))) { finish("{}"); return; }
                    if (state.optBoolean("click") && clicks < 3 && SystemClock.uptimeMillis() >= nextClick) {
                        JSONObject point = state.optJSONObject("point");
                        if (point != null) click(point.optDouble("x", -1), point.optDouble("y", -1));
                    }
                } catch (Exception ignored) { }
                MAIN.postDelayed(this::poll, 250);
            });
        }

        void click(double x, double y) {
            if (view == null || x < 0 || x >= 400 || y < 0 || y >= 300) return;
            clicks++;
            nextClick = SystemClock.uptimeMillis() + 3000;
            float density = owner.getResources().getDisplayMetrics().density;
            long now = SystemClock.uptimeMillis();
            for (int action : new int[]{MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP}) {
                MotionEvent event = MotionEvent.obtain(now, now + (action == MotionEvent.ACTION_UP ? 50 : 0),
                        action, (float) x * density, (float) y * density, 0);
                view.dispatchTouchEvent(event);
                event.recycle();
            }
        }

        void finish(String value) {
            if (done.getCount() != 0) { result.set(value); done.countDown(); }
            MAIN.post(() -> {
                if (view == null) return;
                view.stopLoading();
                if (view.getParent() instanceof ViewGroup) ((ViewGroup) view.getParent()).removeView(view);
                view.destroy();
                view = null;
            });
        }
    }
}
