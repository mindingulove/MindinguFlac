package com.mindinguflac.android;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.IBinder;
import android.util.Log;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

public final class FriendsPeerService extends Service {
    private static final String CHANNEL = "mindingunet_background";
    static volatile boolean activityVisible;

    public static final class Restart extends android.content.BroadcastReceiver {
        @Override public void onReceive(Context context, Intent intent) {
            if (Intent.ACTION_MY_PACKAGE_REPLACED.equals(intent.getAction())) ReleaseUpdateJob.clear(context);
            else if (!Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) return;
            if (!enabled(context)) return;
            try { applyPreference(context); }
            catch (RuntimeException e) { Log.w("MindinguNet", "Will resume on next app launch", e); }
        }
    }

    static boolean enabled(Context context) {
        return context.getSharedPreferences(CHANNEL, MODE_PRIVATE).getBoolean("enabled", true);
    }

    public static boolean shouldPoll() {
        return activityVisible || enabled(((AndroidPlatform) Python.getPlatform()).getApplication());
    }

    static synchronized Python runtime(Context context) {
        if (!Python.isStarted()) Python.start(new AndroidPlatform(context.getApplicationContext()));
        return Python.getInstance();
    }

    static void applyPreference(Context context) {
        Intent intent = new Intent(context, FriendsPeerService.class);
        if (enabled(context)) context.startForegroundService(intent);
        else context.stopService(intent);
    }

    static void setEnabled(Context context, boolean value) {
        context.getSharedPreferences(CHANNEL, MODE_PRIVATE).edit().putBoolean("enabled", value).apply();
        applyPreference(context);
    }

    @Override public void onCreate() {
        super.onCreate();
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CHANNEL, "Background messaging", NotificationManager.IMPORTANCE_LOW));
        Intent open = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        Notification notice = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_launcher_monochrome)
                .setContentTitle("MindinguNet is running")
                .setContentText("Checking for messages and Jam invites")
                .setContentIntent(PendingIntent.getActivity(this, 4821, open, PendingIntent.FLAG_IMMUTABLE))
                .setOngoing(true).build();
        startForeground(4821, notice);
        new Thread(() -> {
            try {
                runtime(this).getModule("android_runtime.bootstrap").callAttr("start_peer", getFilesDir().getAbsolutePath());
            } catch (RuntimeException failure) {
                Log.e("MindinguNet", "Could not start background peer", failure);
                stopSelf();
            }
        }, "mindingunet-start").start();
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (enabled(this)) return START_STICKY;
        stopSelf();
        return START_NOT_STICKY;
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
