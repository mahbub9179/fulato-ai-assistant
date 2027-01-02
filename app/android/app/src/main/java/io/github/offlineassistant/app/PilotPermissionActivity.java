package io.github.offlineassistant.app;

import android.Manifest;
import android.app.Activity;
import android.os.Bundle;

/** Invisible: shows only the phone's own question about contacts, then goes on with what was asked. */
public class PilotPermissionActivity extends Activity {
    static volatile Runnable next;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (state == null) requestPermissions(new String[] { Manifest.permission.READ_CONTACTS }, 1);
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        super.onRequestPermissionsResult(code, names, results);
        Runnable go = next;
        next = null;
        finish();
        if (go != null) go.run();
    }
}
