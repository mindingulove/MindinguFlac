package com.mindinguflac.android;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicBoolean;

/** Periodic checks plus an unmetered download job when the network changes. */
public final class ReleaseUpdateJob extends JobService {
    private static final int CHECK = 4418, NOTICE = 4419, DOWNLOAD = 4420;
    private static final String CHANNEL = "release_updates";
    private static final String API = "https://api.github.com/repos/mindingulove/MindinguFlac/releases/latest";
    static final String RELEASES = "https://github.com/mindingulove/MindinguFlac/releases/";
    static final String APPLY_UPDATE = "com.mindinguflac.android.APPLY_UPDATE";
    static final String NEEDS_PERMISSION = "Verified update ready. Tap to allow installation.";
    private static final AtomicBoolean manualPending = new AtomicBoolean();
    private static final AtomicBoolean checking = new AtomicBoolean();
    private volatile Thread worker;

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(CHANNEL, MODE_PRIVATE);
    }

    static File apk(Context c) { return new File(c.getCacheDir(), "release-update.apk"); }

    public static void schedule(Context context) {
        Context app = context.getApplicationContext();
        scheduleJob(app, CHECK);
        checkNow(app, false);
    }

    private static void scheduleJob(Context c, int id) {
        JobScheduler scheduler = c.getSystemService(JobScheduler.class);
        if (scheduler == null || scheduler.getPendingJob(id) != null) return;
        JobInfo.Builder job = new JobInfo.Builder(id, new ComponentName(c, ReleaseUpdateJob.class))
                .setRequiredNetworkType(id == CHECK ? JobInfo.NETWORK_TYPE_ANY : JobInfo.NETWORK_TYPE_UNMETERED)
                .setPersisted(true);
        if (id == CHECK) job.setPeriodic(12 * 60 * 60 * 1000L);
        try { scheduler.schedule(job.build()); }
        catch (RuntimeException e) { Log.w("ReleaseUpdate", "Could not schedule check", e); }
    }

    static void checkNow(Context c, boolean manual) {
        Context app = c.getApplicationContext();
        new Thread(() -> check(app, manual), "release-update-check").start();
    }

    @Override public boolean onStartJob(JobParameters params) {
        worker = new Thread(() -> {
            boolean retry = !check(getApplicationContext(), false);
            if (!Thread.currentThread().isInterrupted()) jobFinished(params, retry);
        }, "release-update-job");
        worker.start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters params) {
        if (worker != null) worker.interrupt();
        return true;
    }

    private static HttpURLConnection connect(String url) throws IOException {
        HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
        conn.setConnectTimeout(15000);
        conn.setReadTimeout(30000);
        conn.setRequestProperty("User-Agent", "Mindinguflac/" + BuildConfig.VERSION_NAME);
        conn.setRequestProperty("Accept-Encoding", "identity");
        try {
            if (conn.getResponseCode() != 200 || !"https".equals(conn.getURL().getProtocol()))
                throw new IOException("Unexpected release response");
            return conn;
        } catch (IOException e) { conn.disconnect(); throw e; }
    }

    private static JSONObject latest() throws Exception {
        HttpURLConnection conn = connect(API);
        try (InputStream in = conn.getInputStream()) {
            ByteArrayOutputStream body = new ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            int count;
            while ((count = in.read(buffer)) != -1) {
                if (body.size() + count > 262144) throw new IOException("Oversized response");
                body.write(buffer, 0, count);
            }
            return new JSONObject(body.toString(StandardCharsets.UTF_8.name()));
        } finally { conn.disconnect(); }
    }

    private static boolean check(Context c, boolean manual) {
        if (manual) manualPending.set(true);
        if (!checking.compareAndSet(false, true)) return false;
        manual = manualPending.getAndSet(false);
        SharedPreferences p = prefs(c);
        boolean available = false;
        try {
            if (manual && !p.contains("session")) status(c, "Checking for updates…", false);
            JSONObject release = latest();
            String tag = release.getString("tag_name");
            if (release.optBoolean("draft") || release.optBoolean("prerelease")
                    || ReleaseVersion.parse(tag) == null || !(RELEASES + "tag/" + tag).equals(release.getString("html_url")))
                throw new IOException("Unexpected release");
            JSONArray assets = release.getJSONArray("assets");
            JSONObject asset = null;
            int build = -1;
            for (int i = 0; i < assets.length(); i++) {
                JSONObject item = assets.getJSONObject(i);
                int code = ReleaseVersion.assetBuild(item.optString("name"), tag);
                if (code > build && "uploaded".equals(item.optString("state"))) {
                    asset = item;
                    build = code;
                }
            }
            if (asset == null && ReleaseVersion.compare(tag, BuildConfig.VERSION_NAME) > 0) {
                status(c, "Waiting for the Android download to be published.", false);
                return true;
            }
            if (asset == null || build <= BuildConfig.VERSION_CODE ||
                    !ReleaseVersion.updateAvailable(tag, BuildConfig.VERSION_NAME, build, BuildConfig.VERSION_CODE)) {
                clear(c);
                return true;
            }
            available = true;
            String url = RELEASES + "download/" + tag + "/" + asset.getString("name");
            String digest = asset.getString("digest");
            long size = asset.getLong("size");
            if (!url.equals(asset.getString("browser_download_url")) || !digest.matches("sha256:[a-f0-9]{64}")
                    || size <= 0 || size > 512L * 1024 * 1024) throw new IOException("Invalid APK metadata");
            p.edit().putString("tag", tag).putInt("build", build).apply();
            File file = apk(c);
            if (!ReleaseInstaller.matches(file, size, digest)) {
                if (!manual && c.getSystemService(ConnectivityManager.class).isActiveNetworkMetered()) {
                    scheduleJob(c, DOWNLOAD);
                    status(c, "Waiting for Wi-Fi. Tap to update using mobile data.", true);
                    return true;
                }
                download(c, url, size, manual);
                if (!ReleaseInstaller.matches(file, size, digest)) {
                    file.delete();
                    throw new IOException("APK checksum mismatch");
                }
            }
            ReleaseInstaller.verify(c, file, tag, build);
            if (!c.getPackageManager().canRequestPackageInstalls()) {
                status(c, NEEDS_PERMISSION, true);
            } else {
                ReleaseInstaller.install(c, file, build, manual);
            }
            return true;
        } catch (Exception e) {
            Log.w("ReleaseUpdate", "Update failed", e);
            String message = e instanceof SecurityException ? "Update identity check failed. Kept your installed app."
                    : "Update interrupted. Tap to retry.";
            status(c, message, available || manual);
            return false;
        } finally {
            checking.set(false);
            if (manualPending.get()) checkNow(c, false);
        }
    }

    private static void download(Context c, String url, long size, boolean manual) throws Exception {
        File file = apk(c);
        long total = 0;
        int last = -1;
        HttpURLConnection conn = connect(url);
        try (InputStream in = conn.getInputStream(); FileOutputStream out = new FileOutputStream(file)) {
            byte[] buffer = new byte[65536];
            int count;
            while ((count = in.read(buffer)) != -1) {
                total += count;
                if (Thread.currentThread().isInterrupted() || total > size) throw new IOException("Download stopped");
                int percent = (int) (total * 100 / size);
                if (percent / 5 != last) {
                    if (!manual && c.getSystemService(ConnectivityManager.class).isActiveNetworkMetered()) {
                        scheduleJob(c, DOWNLOAD);
                        throw new IOException("Metered connection");
                    }
                    status(c, "Downloading update… " + percent + "%", true);
                    last = percent / 5;
                }
                out.write(buffer, 0, count);
            }
            if (total != size) throw new IOException("Incomplete APK");
        } finally { conn.disconnect(); }
    }

    static void clear(Context c) {
        apk(c).delete();
        prefs(c).edit().clear().apply();
        c.getSystemService(NotificationManager.class).cancel(NOTICE);
    }

    static void status(Context c, String message, boolean notify) {
        SharedPreferences p = prefs(c);
        p.edit().putString("status", message).apply();
        if (!notify) return;
        NotificationManager manager = c.getSystemService(NotificationManager.class);
        if (manager == null || !manager.areNotificationsEnabled()) return;
        manager.createNotificationChannel(new NotificationChannel(CHANNEL, "App updates", NotificationManager.IMPORTANCE_DEFAULT));
        Intent open = new Intent(c, ReleaseUpdateActivity.class).setAction(APPLY_UPDATE).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent tap = PendingIntent.getActivity(c, NOTICE, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        String title = "Mindinguflac " + p.getString("tag", "update");
        Notification notification = new Notification.Builder(c, CHANNEL)
                .setSmallIcon(R.drawable.ic_launcher_monochrome)
                .setContentTitle(title).setContentText(message)
                .setStyle(new Notification.BigTextStyle().bigText(message))
                .setOnlyAlertOnce(true).setContentIntent(tap).setAutoCancel(false).build();
        try { manager.notify(NOTICE, notification); } catch (SecurityException ignored) {}
    }
}
