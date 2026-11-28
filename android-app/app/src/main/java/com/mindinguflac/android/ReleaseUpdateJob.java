package com.mindinguflac.android;

import android.Manifest;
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
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;

import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Pattern;

/** Periodically checks public releases, including when the app is not open. */
public final class ReleaseUpdateJob extends JobService {
    private static final int JOB_ID = 4418;
    private static final int NOTIFICATION_ID = 4419;
    private static final String CHANNEL = "release_updates";
    private static final String API = "https://api.github.com/repos/mindingulove/MindinguFlac/releases/latest";
    private static final String PREFIX = "https://github.com/mindingulove/MindinguFlac/releases/tag/";
    private static final Pattern TAG = Pattern.compile("v?\\d+\\.\\d+\\.\\d+");
    private static final AtomicBoolean checking = new AtomicBoolean(false);

    public static void schedule(Context context) {
        Context app = context.getApplicationContext();
        JobScheduler scheduler = app.getSystemService(JobScheduler.class);
        if (scheduler != null) {
            try {
                JobInfo job = new JobInfo.Builder(JOB_ID, new ComponentName(app, ReleaseUpdateJob.class))
                        .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                        .setPeriodic(12 * 60 * 60 * 1000L)
                        .setPersisted(true)
                        .build();
                scheduler.schedule(job);
            } catch (RuntimeException ignored) {}
        }
        new Thread(() -> check(app), "release-update-check").start();
    }

    @Override public boolean onStartJob(JobParameters params) {
        new Thread(() -> {
            try { check(getApplicationContext()); }
            finally { jobFinished(params, false); }
        }, "release-update-job").start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters params) { return false; }

    private static int[] version(String value) {
        if (value == null || !TAG.matcher(value).matches()) return null;
        String[] parts = value.replaceFirst("^v", "").split("\\.");
        try { return new int[]{Integer.parseInt(parts[0]), Integer.parseInt(parts[1]), Integer.parseInt(parts[2])}; }
        catch (NumberFormatException ex) { return null; }
    }

    private static boolean newer(String latest, String current) {
        int[] a = version(latest), b = version(current);
        if (a == null || b == null) return false;
        for (int i = 0; i < 3; i++) if (a[i] != b[i]) return a[i] > b[i];
        return false;
    }

    private static void check(Context context) {
        if (!checking.compareAndSet(false, true)) return;
        HttpURLConnection connection = null;
        try {
            connection = (HttpURLConnection) new URL(API).openConnection();
            connection.setConnectTimeout(8000);
            connection.setReadTimeout(8000);
            connection.setRequestProperty("Accept", "application/vnd.github+json");
            connection.setRequestProperty("User-Agent", "Mindinguflac/" + BuildConfig.VERSION_NAME);
            if (connection.getResponseCode() != 200) return;
            ByteArrayOutputStream data = new ByteArrayOutputStream();
            try (InputStream input = connection.getInputStream()) {
                byte[] buffer = new byte[4096];
                int count;
                while ((count = input.read(buffer)) != -1 && data.size() < 262144) data.write(buffer, 0, count);
            }
            JSONObject release = new JSONObject(data.toString(StandardCharsets.UTF_8.name()));
            String tag = release.optString("tag_name", ""), url = release.optString("html_url", "");
            if (release.optBoolean("draft") || release.optBoolean("prerelease")
                    || !newer(tag, BuildConfig.VERSION_NAME) || !url.equals(PREFIX + tag)) return;
            if (context.getSharedPreferences("release_updates", MODE_PRIVATE).getString("notified", "").equals(tag)) return;
            if (showNotification(context, tag, url))
                context.getSharedPreferences("release_updates", MODE_PRIVATE).edit().putString("notified", tag).apply();
        } catch (Exception ignored) {
            // An offline or rate-limited check is retried at the next scheduled run.
        } finally {
            if (connection != null) connection.disconnect();
            checking.set(false);
        }
    }

    static boolean showNotification(Context context, String tag, String url) {
        if (!TAG.matcher(tag).matches() || !url.equals(PREFIX + tag)) return false;
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager == null || !manager.areNotificationsEnabled()
                || (Build.VERSION.SDK_INT >= 33 && context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)) return false;
        if (manager.getNotificationChannel(CHANNEL) == null) {
            manager.createNotificationChannel(new NotificationChannel(CHANNEL, "App updates", NotificationManager.IMPORTANCE_DEFAULT));
        }
        if (manager.getNotificationChannel(CHANNEL).getImportance() == NotificationManager.IMPORTANCE_NONE) return false;
        Intent open = new Intent(Intent.ACTION_VIEW, Uri.parse(url)).addCategory(Intent.CATEGORY_BROWSABLE);
        PendingIntent tap = PendingIntent.getActivity(context, NOTIFICATION_ID, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification notification = new Notification.Builder(context, CHANNEL)
                .setSmallIcon(R.drawable.ic_launcher_monochrome)
                .setContentTitle("Mindinguflac " + tag.replaceFirst("^v", "") + " is available")
                .setContentText("Tap to view the release and downloads.")
                .setContentIntent(tap).setAutoCancel(true).build();
        manager.notify(NOTIFICATION_ID, notification);
        return true;
    }
}
