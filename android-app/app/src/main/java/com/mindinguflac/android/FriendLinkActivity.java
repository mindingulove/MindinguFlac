package com.mindinguflac.android;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

/** Bring the existing app task forward when a friend invitation is opened. */
public final class FriendLinkActivity extends Activity {
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Intent open = new Intent(this, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (getIntent() != null) open.setData(getIntent().getData());
        startActivity(open);
        finish();
    }
}
