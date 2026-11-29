package com.mindinguflac.android;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;

/** Native alerts for events received by the running MindinguNet peer. */
public final class FriendsNotification {
    private static final String CHANNEL = "mindingunet_messages";
    static final String EXTRA_FRIEND = "mindingunet_friend_id";
    private FriendsNotification() {}

    public static boolean show(Context context, String kind, String name, String friendId, String message) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager == null || !manager.areNotificationsEnabled()
                || (Build.VERSION.SDK_INT >= 33 && context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)) return false;
        if (manager.getNotificationChannel(CHANNEL) == null)
            manager.createNotificationChannel(new NotificationChannel(CHANNEL, "MindinguNet", NotificationManager.IMPORTANCE_DEFAULT));
        if (manager.getNotificationChannel(CHANNEL).getImportance() == NotificationManager.IMPORTANCE_NONE) return false;
        int id = 0x4d000000 | (friendId == null ? 0 : friendId.hashCode() & 0x00ffffff);
        Intent open = new Intent(context, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP)
                .putExtra(EXTRA_FRIEND, friendId == null ? "" : friendId);
        PendingIntent tap = PendingIntent.getActivity(context, id, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification notification = new Notification.Builder(context, CHANNEL)
                .setSmallIcon(R.drawable.ic_launcher_monochrome)
                .setContentTitle(name == null || name.isEmpty() ? "MindinguNet" : name)
                .setContentText(message == null || message.isEmpty() ? "New MindinguNet activity" : message)
                .setContentIntent(tap).setAutoCancel(true).build();
        manager.notify(id, notification);
        return true;
    }
}
