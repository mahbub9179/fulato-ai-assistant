package io.github.offlineassistant.app;

import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

import androidx.core.app.NotificationCompat;
import androidx.core.content.ContextCompat;

/**
 * After the phone restarts, start listening again. Android 14+ does not allow a microphone service to start
 * from boot, so there we show a notification; one tap opens the app and listening starts again.
 */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) return;
        if (!WakeService.prefs(ctx).getBoolean("enabled", false)) return;
        try {
            if (Build.VERSION.SDK_INT >= 34) throw new IllegalStateException("mic service not allowed from boot");
            ContextCompat.startForegroundService(ctx, new Intent(ctx, WakeService.class));
        } catch (Exception e) {
            NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && nm.getNotificationChannel(WakeService.CHANNEL) == null) {
                nm.createNotificationChannel(new NotificationChannel(WakeService.CHANNEL, "Listening", NotificationManager.IMPORTANCE_LOW));
            }
            PendingIntent pi = PendingIntent.getActivity(ctx, 0, new Intent(ctx, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
            try {
                nm.notify(WakeService.NOTE_ID, new NotificationCompat.Builder(ctx, WakeService.CHANNEL)
                        .setContentTitle("MAHBUB")
                        .setContentText("Tap to start hands-free listening")
                        .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                        .setContentIntent(pi).setAutoCancel(true).build());
            } catch (SecurityException ignored) { }
        }
    }
}
