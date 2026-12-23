package com.mindinguflac.android;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

/** Always reachable from Settings, even if notifications are disabled or dismissed. */
public final class ReleaseUpdateActivity extends Activity {
    private TextView status;
    private Button allow;
    private boolean requestingPermission;
    private final SharedPreferences.OnSharedPreferenceChangeListener listener = (p, key) -> refresh();

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        int pad = Math.round(24 * getResources().getDisplayMetrics().density);
        body.setPadding(pad, 3 * pad, pad, pad);
        TextView title = new TextView(this);
        title.setText("App updates");
        title.setTextSize(24);
        body.addView(title);
        status = new TextView(this);
        status.setPadding(0, pad, 0, pad);
        status.setTextSize(16);
        body.addView(status);
        allow = button(body, "Allow automatic installation", () -> {
            requestingPermission = true;
            try { startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:" + getPackageName()))); }
            catch (RuntimeException e) { requestingPermission = false; toast("Open Android settings → Install unknown apps."); }
        });
        button(body, "Check and update now (uses mobile data)", () -> ReleaseUpdateJob.checkNow(this, true));
        button(body, "Open release on GitHub", () -> {
            String tag = ReleaseUpdateJob.prefs(this).getString("tag", "");
            String url = ReleaseUpdateJob.RELEASES + (ReleaseVersion.parse(tag) == null ? "latest" : "tag/" + tag);
            try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); }
            catch (RuntimeException e) {
                getSystemService(android.content.ClipboardManager.class).setPrimaryClip(
                        android.content.ClipData.newPlainText("Release", url));
                toast("No browser available. Release link copied.");
            }
        });
        button(body, "Close", this::finish);
        setContentView(body);
    }

    private Button button(LinearLayout body, String label, Runnable action) {
        Button button = new Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setOnClickListener(v -> action.run());
        body.addView(button);
        return button;
    }

    private void toast(String text) { Toast.makeText(this, text, Toast.LENGTH_LONG).show(); }

    @Override protected void onResume() {
        super.onResume();
        ReleaseUpdateJob.prefs(this).registerOnSharedPreferenceChangeListener(listener);
        refresh();
        if (requestingPermission && getPackageManager().canRequestPackageInstalls())
            ReleaseUpdateJob.checkNow(this, false);
        requestingPermission = false;
    }

    @Override protected void onPause() {
        ReleaseUpdateJob.prefs(this).unregisterOnSharedPreferenceChangeListener(listener);
        super.onPause();
    }

    private void refresh() {
        boolean allowed = getPackageManager().canRequestPackageInstalls();
        allow.setVisibility(allowed ? android.view.View.GONE : android.view.View.VISIBLE);
        status.setText("Installed " + BuildConfig.VERSION_NAME + " (build " + BuildConfig.VERSION_CODE + ")\n\n"
                + ReleaseUpdateJob.prefs(this).getString("status", "No newer update detected.")
                + "\n\nUpdates download automatically on unmetered networks. "
                + (allowed ? "Automatic installation enabled. Android may ask for confirmation."
                           : "Allow installation from Mindinguflac to install verified updates automatically."));
        Intent confirm = ReleaseInstaller.confirmation;
        if (confirm != null) {
            ReleaseInstaller.confirmation = null;
            try { startActivity(confirm); }
            catch (RuntimeException e) { toast("Tap Check and update now to retry."); }
        }
    }
}
