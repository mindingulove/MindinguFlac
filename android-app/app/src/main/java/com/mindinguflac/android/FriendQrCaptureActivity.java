package com.mindinguflac.android;

import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.TextView;

import com.journeyapps.barcodescanner.CaptureActivity;
import com.journeyapps.barcodescanner.DecoratedBarcodeView;
import com.journeyapps.barcodescanner.Size;

/** Square QR-focused view for Mindinguflac invitations and pairing. */
public final class FriendQrCaptureActivity extends CaptureActivity {
    @Override
    protected DecoratedBarcodeView initializeContent() {
        FrameLayout root = new FrameLayout(this);
        DecoratedBarcodeView scanner = new DecoratedBarcodeView(this);
        int side = Math.round(Math.min(getResources().getDisplayMetrics().widthPixels,
                getResources().getDisplayMetrics().heightPixels) * 0.70f);
        scanner.getBarcodeView().setFramingRectSize(new Size(side, side));
        scanner.getViewFinder().setLaserVisibility(false);
        root.addView(scanner, new FrameLayout.LayoutParams(-1, -1));
        View corners = new View(this) {
            final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
            @Override protected void onDraw(Canvas canvas) {
                super.onDraw(canvas);
                paint.setColor(Color.rgb(112, 214, 150));
                paint.setStrokeWidth(5 * getResources().getDisplayMetrics().density);
                paint.setStrokeCap(Paint.Cap.ROUND);
                float left = (getWidth() - side) / 2f, top = (getHeight() - side) / 2f;
                float right = left + side, bottom = top + side, corner = side * .12f;
                canvas.drawLine(left, top, left + corner, top, paint);
                canvas.drawLine(left, top, left, top + corner, paint);
                canvas.drawLine(right, top, right - corner, top, paint);
                canvas.drawLine(right, top, right, top + corner, paint);
                canvas.drawLine(left, bottom, left + corner, bottom, paint);
                canvas.drawLine(left, bottom, left, bottom - corner, paint);
                canvas.drawLine(right, bottom, right - corner, bottom, paint);
                canvas.drawLine(right, bottom, right, bottom - corner, paint);
            }
        };
        corners.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        root.addView(corners, new FrameLayout.LayoutParams(-1, -1));
        TextView heading = new TextView(this);
        heading.setText("Scan a Mindinguflac QR code");
        heading.setTextColor(Color.WHITE);
        heading.setTextSize(21);
        heading.setGravity(Gravity.CENTER);
        heading.setBackgroundColor(0x99000000);
        int pad = Math.round(18 * getResources().getDisplayMetrics().density);
        heading.setPadding(pad, pad, pad, pad);
        FrameLayout.LayoutParams title = new FrameLayout.LayoutParams(-1, -2, Gravity.TOP);
        root.addView(heading, title);
        setContentView(root);
        return scanner;
    }
}
