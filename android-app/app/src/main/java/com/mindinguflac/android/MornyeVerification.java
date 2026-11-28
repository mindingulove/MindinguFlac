package com.mindinguflac.android;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.view.Gravity;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.LinearLayout;
import android.widget.TextView;

import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;

import java.lang.ref.WeakReference;
import java.util.Collections;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Manual signed-session verification in an app-owned dialog. */
public final class MornyeVerification {
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static volatile WeakReference<Activity> activity = new WeakReference<>(null);
    private static volatile Context appContext;
    private static volatile boolean resumed;
    public static final String ACTION_SHOW = "com.mindinguflac.android.VERIFY_MORNYE";
    private static final String CHANNEL_ID = "mornye_verification";
    private static final int NOTIFICATION_ID = 4417;
    private static final AtomicReference<String> pendingUrl = new AtomicReference<>();
    private static final AtomicReference<String> expectedState = new AtomicReference<>();
    private static final LinkedBlockingQueue<String> grants = new LinkedBlockingQueue<>();
    // These fields are used only on the UI thread.
    private static AlertDialog confirmation;
    private static AlertDialog challengeDialog;
    private static WebView challengeView;
    private static final int SURFACE = Color.rgb(23, 26, 33);
    private static final int TEXT = Color.rgb(246, 247, 251);
    private static final int MUTED = Color.rgb(164, 171, 183);
    private static final int ACCENT = Color.rgb(32, 212, 102);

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
            closeDialogs();
            activity = new WeakReference<>(null);
            resumed = false;
        }
    }

    public static void setResumed(Activity current, boolean value) {
        if (activity.get() == current) resumed = value;
    }

    /** Keep a notification in the tray and ask before opening the challenge. */
    public static boolean request(String challengeUrl, String state) {
        Context context = appContext;
        if (context == null || challengeUrl == null) return false;
        Uri uri = Uri.parse(challengeUrl);
        if (!"https".equalsIgnoreCase(uri.getScheme()) || uri.getHost() == null) return false;
        grants.clear();
        expectedState.set(state == null ? "" : state);
        pendingUrl.set(challengeUrl);
        MAIN.post(() -> {
            notifyVerificationNeeded(context);
            Activity current = activity.get();
            if (resumed && current != null && !current.isFinishing()) showPending(current);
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

    /** A notification tap (or foreground request) asks before opening WebView. */
    public static void showPending(Activity current) {
        MAIN.post(() -> {
            if (pendingUrl.get() == null || current.isFinishing() || current.isDestroyed()) return;
            if (challengeDialog != null && challengeDialog.isShowing()) return;
            if (confirmation != null && confirmation.isShowing()) return;
            LinearLayout content = dialogContent(current);
            TextView title = text(current, "Mornye verification", 20, TEXT, true);
            content.addView(title);
            TextView message = text(current, "Complete the provider verification to continue.", 14, MUTED, false);
            LinearLayout.LayoutParams messageLayout = new LinearLayout.LayoutParams(-1, -2);
            messageLayout.setMargins(0, dp(current, 10), 0, dp(current, 24));
            content.addView(message, messageLayout);
            TextView verify = text(current, "Verify", 15, Color.BLACK, true);
            verify.setGravity(Gravity.CENTER);
            verify.setBackground(rounded(ACCENT, dp(current, 24), 0));
            verify.setContentDescription("Verify");
            content.addView(verify, new LinearLayout.LayoutParams(-1, dp(current, 48)));
            AlertDialog dialog = new AlertDialog.Builder(current).setView(content).create();
            verify.setOnClickListener(v -> {
                dialog.dismiss();
                showChallenge(current);
            });
            confirmation = dialog;
            dialog.setOnDismissListener(d -> { if (confirmation == dialog) confirmation = null; });
            dialog.show();
            styleWindow(current, dialog, false);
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
        LinearLayout content = dialogContent(current);
        TextView title = text(current, "Verify Mornye provider", 20, TEXT, true);
        content.addView(title);
        int webHeight = (int) (current.getResources().getDisplayMetrics().heightPixels * 0.52f);
        LinearLayout.LayoutParams webLayout = new LinearLayout.LayoutParams(-1, webHeight);
        webLayout.setMargins(0, dp(current, 16), 0, dp(current, 16));
        content.addView(web, webLayout);
        TextView close = text(current, "Close", 15, TEXT, true);
        close.setGravity(Gravity.CENTER);
        close.setBackground(rounded(Color.rgb(42, 48, 59), dp(current, 24), 0));
        content.addView(close, new LinearLayout.LayoutParams(-1, dp(current, 48)));
        AlertDialog dialog = new AlertDialog.Builder(current).setView(content).create();
        close.setOnClickListener(v -> dialog.dismiss());
        challengeDialog = dialog;
        dialog.setOnDismissListener(d -> {
            if (challengeDialog == dialog) challengeDialog = null;
            if (challengeView == web) challengeView = null;
            web.stopLoading();
            web.destroy();
        });
        dialog.show();
        styleWindow(current, dialog, true);
        web.loadUrl(url);
    }

    private static int dp(Context context, float value) {
        return Math.round(value * context.getResources().getDisplayMetrics().density);
    }

    private static GradientDrawable rounded(int color, int radius, int stroke) {
        GradientDrawable background = new GradientDrawable();
        background.setColor(color);
        background.setCornerRadius(radius);
        if (stroke > 0) background.setStroke(stroke, 0x17ffffff);
        return background;
    }

    private static LinearLayout dialogContent(Activity current) {
        LinearLayout content = new LinearLayout(current);
        content.setOrientation(LinearLayout.VERTICAL);
        int padding = dp(current, 24);
        content.setPadding(padding, padding, padding, padding);
        content.setBackground(rounded(SURFACE, dp(current, 16), dp(current, 1)));
        return content;
    }

    private static TextView text(Activity current, String value, int size, int color, boolean bold) {
        TextView view = new TextView(current);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        if (bold) view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return view;
    }

    private static void styleWindow(Activity current, AlertDialog dialog, boolean tall) {
        Window window = dialog.getWindow();
        if (window == null) return;
        window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        int screenWidth = current.getResources().getDisplayMetrics().widthPixels;
        int width = Math.min((int) (screenWidth * 0.90f), dp(current, 520));
        int height = tall ? (int) (current.getResources().getDisplayMetrics().heightPixels * 0.8f)
                : ViewGroup.LayoutParams.WRAP_CONTENT;
        window.setLayout(width, height);
        window.setDimAmount(0.74f);
    }

    public static void finish(boolean verified) {
        Context context = appContext;
        pendingUrl.set(null);
        expectedState.set(null);
        MAIN.post(() -> {
            closeDialogs();
            if (context != null) cancelNotification(context);
        });
    }

    private static void closeDialogs() {
        if (confirmation != null) confirmation.dismiss();
        if (challengeDialog != null) challengeDialog.dismiss();
    }

    private static void cancelNotification(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager != null) manager.cancel(NOTIFICATION_ID);
    }

    private static void notifyVerificationNeeded(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager == null) return;
        if (manager.getNotificationChannel(CHANNEL_ID) == null) {
            manager.createNotificationChannel(new NotificationChannel(
                    CHANNEL_ID, "Provider verification", NotificationManager.IMPORTANCE_HIGH));
        }
        Intent open = new Intent(context, MainActivity.class)
                .setAction(ACTION_SHOW)
                .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent tap = PendingIntent.getActivity(context, NOTIFICATION_ID, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification notification = new Notification.Builder(context, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_launcher_monochrome)
                .setContentTitle("Mornye verification needed")
                .setContentText("Tap to review and complete the provider check in Mindinguflac.")
                .setContentIntent(tap)
                .setCategory(Notification.CATEGORY_STATUS)
                .setPriority(Notification.PRIORITY_HIGH)
                .setOngoing(true)
                .setAutoCancel(false)
                .build();
        manager.notify(NOTIFICATION_ID, notification);
    }
}
