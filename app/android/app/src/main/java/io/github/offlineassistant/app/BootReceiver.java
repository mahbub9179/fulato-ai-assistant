package io.github.offlineassistant.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/**
 * FULATO does not silently start background services on device boot.
 * The user must open FULATO at least once before background operation runs.
 */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        // Intentionally no-op: background operation starts only after the user opens the app.
    }
}
