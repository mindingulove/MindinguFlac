package com.mindinguflac.android;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.os.Build;
import java.io.File;
import java.io.FileInputStream;
import java.io.OutputStream;
import java.security.MessageDigest;
import java.util.Arrays;

/** Session callbacks come only through the explicit installer PendingIntent. */
public final class ReleaseInstaller extends BroadcastReceiver {
    static volatile Intent confirmation;

    static boolean matches(File file, long size, String digest) throws Exception {
        if (!file.isFile() || file.length() != size) return false;
        MessageDigest sha = MessageDigest.getInstance("SHA-256");
        try (FileInputStream in = new FileInputStream(file)) {
            byte[] buffer = new byte[65536];
            int count;
            while ((count = in.read(buffer)) != -1) sha.update(buffer, 0, count);
        }
        StringBuilder value = new StringBuilder("sha256:");
        for (byte b : sha.digest()) value.append(String.format(java.util.Locale.ROOT, "%02x", b & 255));
        return digest.equals(value.toString());
    }

    @SuppressWarnings("deprecation")
    static void verify(Context c, File file, String tag, int build) throws Exception {
        PackageManager pm = c.getPackageManager();
        int flags = Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
        PackageInfo installed = pm.getPackageInfo(c.getPackageName(), flags);
        PackageInfo next = pm.getPackageArchiveInfo(file.getPath(), flags);
        if (next == null || !installed.packageName.equals(next.packageName)
                || ReleaseVersion.compare(tag, next.versionName) != 0 || build <= BuildConfig.VERSION_CODE
                || (Build.VERSION.SDK_INT >= 28 ? next.getLongVersionCode() : next.versionCode) != build)
            throw new SecurityException("Unexpected APK identity");
        if (Build.VERSION.SDK_INT >= 28) {
            if (next.signingInfo == null || installed.signingInfo == null ||
                    !Arrays.equals(installed.signingInfo.getApkContentsSigners(), next.signingInfo.getApkContentsSigners()))
                throw new SecurityException("Wrong signer");
        } else if (installed.signatures == null || !Arrays.equals(installed.signatures, next.signatures)) {
            throw new SecurityException("Wrong signer");
        }
    }

    static void install(Context c, File file, int build, boolean manual) throws Exception {
        PackageInstaller installer = c.getPackageManager().getPackageInstaller();
        android.content.SharedPreferences prefs = ReleaseUpdateJob.prefs(c);
        int previous = prefs.getInt("session", -1);
        if (previous >= 0 && installer.getSessionInfo(previous) != null) {
            boolean installing = "Installing verified update…".equals(prefs.getString("status", ""));
            if ((!manual || confirmation != null || installing) && prefs.getInt("installBuild", -1) == build &&
                    System.currentTimeMillis() - prefs.getLong("started", 0) < 86400000L) {
                ReleaseUpdateJob.status(c, "Update waiting for Android. Tap to continue.", true);
                return;
            }
            installer.abandonSession(previous);
        }
        confirmation = null;
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(c.getPackageName());
        params.setSize(file.length());
        if (Build.VERSION.SDK_INT >= 31)
            params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        if (Build.VERSION.SDK_INT >= 33)
            params.setPackageSource(PackageInstaller.PACKAGE_SOURCE_DOWNLOADED_FILE);
        int id = installer.createSession(params);
        try (PackageInstaller.Session session = installer.openSession(id)) {
            try (FileInputStream in = new FileInputStream(file);
                 OutputStream out = session.openWrite("base.apk", 0, file.length())) {
                byte[] data = new byte[65536];
                int count;
                while ((count = in.read(data)) != -1) out.write(data, 0, count);
                session.fsync(out);
            }
            Intent callback = new Intent(c, ReleaseInstaller.class).putExtra("session", id);
            int flags = PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_MUTABLE;
            PendingIntent result = PendingIntent.getBroadcast(c, id, callback, flags);
            prefs.edit().putInt("session", id).putInt("installBuild", build)
                    .putLong("started", System.currentTimeMillis()).apply();
            ReleaseUpdateJob.status(c, "Installing verified update…", true);
            session.commit(result.getIntentSender());
        } catch (Exception e) {
            installer.abandonSession(id);
            throw e;
        }
    }

    @Override public void onReceive(Context c, Intent intent) {
        android.content.SharedPreferences prefs = ReleaseUpdateJob.prefs(c);
        if (intent.getIntExtra("session", -1) != prefs.getInt("session", -2)) return;
        int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            confirmation = intent.getParcelableExtra(Intent.EXTRA_INTENT);
            ReleaseUpdateJob.status(c, "Android needs confirmation. Tap to install.", true);
            return;
        }
        confirmation = null;
        prefs.edit().remove("session").apply();
        if (status == PackageInstaller.STATUS_SUCCESS) {
            ReleaseUpdateJob.clear(c);
            return;
        }
        String message;
        switch (status) {
            case PackageInstaller.STATUS_FAILURE_STORAGE: message = "Free up storage and retry."; break;
            case PackageInstaller.STATUS_FAILURE_BLOCKED: message = "Android blocked installation. Check installation permission."; break;
            case PackageInstaller.STATUS_FAILURE_CONFLICT: message = "Package conflict. Keep the installed app and check its signer."; break;
            case PackageInstaller.STATUS_FAILURE_INVALID:
                ReleaseUpdateJob.apk(c).delete();
                message = "Android rejected the APK. Tap to download again."; break;
            case PackageInstaller.STATUS_FAILURE_ABORTED: message = "Installation cancelled. Tap to retry."; break;
            default: message = "Installation failed (" + status + "). Tap to retry.";
        }
        ReleaseUpdateJob.status(c, message, true);
    }
}
