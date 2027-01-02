package io.github.offlineassistant.app;

import android.Manifest;
import android.content.ComponentName;
import android.content.ContentValues;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.provider.Settings;
import android.util.Base64;

import androidx.core.app.NotificationManagerCompat;
import androidx.core.content.ContextCompat;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Consumer;

/**
 * Capacitor bridge for FULATO's always-on-top Android Floating Flower Bloom.
 * Methods: PilotOverlay.start({ providerKind, apiKey, baseUrl, model, models, wakeName }),
 *          PilotOverlay.stop(), PilotOverlay.status().
 */
@CapacitorPlugin(name = "PilotOverlay", permissions = {
        @Permission(alias = "microphone", strings = { Manifest.permission.RECORD_AUDIO }),
        @Permission(alias = "notifications", strings = { "android.permission.POST_NOTIFICATIONS" }),
})
public class PilotOverlayPlugin extends Plugin {

    @PluginMethod
    public void start(PluginCall call) {
        boolean needNotes = Build.VERSION.SDK_INT >= 33 && getPermissionState("notifications") != PermissionState.GRANTED;
        if (getPermissionState("microphone") != PermissionState.GRANTED || needNotes) {
            String[] aliases = Build.VERSION.SDK_INT >= 33
                    ? new String[] { "microphone", "notifications" }
                    : new String[] { "microphone" };
            requestPermissionForAliases(aliases, call, "afterPermissions");
            return;
        }
        launchOverlay(call);
    }

    @PermissionCallback
    private void afterPermissions(PluginCall call) {
        if (getPermissionState("microphone") != PermissionState.GRANTED) {
            call.reject("Microphone permission is needed for FULATO Bloom.");
            return;
        }
        launchOverlay(call);
    }

    /** Bloom's hands and ears for notifications exist only in the APK from GitHub, not in the Play build. */
    private boolean has(Class<?> service) {
        try {
            getContext().getPackageManager().getServiceInfo(new ComponentName(getContext(), service), 0);
            return true;
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        }
    }

    @PluginMethod
    public void reach(PluginCall call) {
        String on = Settings.Secure.getString(getContext().getContentResolver(), Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
        JSObject out = new JSObject();
        out.put("available", has(BloomHands.class));
        out.put("hands", on != null && on.contains(getContext().getPackageName() + "/") && on.contains("BloomHands"));
        out.put("notes", NotificationManagerCompat.getEnabledListenerPackages(getContext()).contains(getContext().getPackageName()));
        call.resolve(out);
    }

    @PluginMethod
    public void openReach(PluginCall call) {
        try {
            getContext().startActivity(new Intent("notes".equals(call.getString("what")) ? "android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS"
                    : Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            call.resolve();
        } catch (Exception e) {
            call.reject("Android did not open its settings.");
        }
    }

    /** One request from the PC. Resolves with what Bloom says at the end, or after 80 seconds that it still works. */
    @PluginMethod
    public void task(PluginCall call) {
        String text = call.getString("text", "");
        if (text == null || text.trim().isEmpty()) { call.reject("No task."); return; }
        AtomicBoolean told = new AtomicBoolean();
        Consumer<String> tell = said -> {
            if (!told.compareAndSet(false, true)) return;
            JSObject out = new JSObject();
            out.put("text", said);
            call.resolve(out);
        };
        if (getPermissionState("microphone") != PermissionState.GRANTED) { call.reject("Start Bloom once on the phone first."); return; }
        PilotOverlayService.fromPc = tell;
        new Handler(Looper.getMainLooper()).postDelayed(() -> tell.accept("The phone is still working on it."), 80_000);
        launchOverlay(call);
    }

    // ── a file from the PC into Downloads ───────────────────────────────────
    private OutputStream keep;
    private Uri keepUri;
    private File keepFile;

    @PluginMethod
    public synchronized void keepOpen(PluginCall call) {
        drop();
        String name = call.getString("name", "file").replaceAll("[\\\\/:*?\"<>|\\x00-\\x1f]", "_");
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                ContentValues v = new ContentValues();
                v.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
                v.put(MediaStore.MediaColumns.MIME_TYPE, call.getString("mime", "application/octet-stream"));
                v.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/FULATO");
                v.put(MediaStore.MediaColumns.IS_PENDING, 1);
                keepUri = getContext().getContentResolver().insert(MediaStore.Downloads.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY), v);
                keep = keepUri == null ? null : getContext().getContentResolver().openOutputStream(keepUri);
            } else {
                File dir = getContext().getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
                keepFile = new File(dir, name.startsWith(".") ? "_" + name : name);
                keep = new FileOutputStream(keepFile);
            }
            if (keep == null) throw new IOException("no place");
            call.resolve();
        } catch (IOException | RuntimeException e) {
            drop();
            call.reject("Could not save the file. Check the free storage and try again.");
        }
    }

    @PluginMethod
    public synchronized void keepWrite(PluginCall call) {
        try {
            if (keep == null) throw new IOException("closed");
            keep.write(Base64.decode(call.getString("data", ""), Base64.DEFAULT));
            call.resolve();
        } catch (IOException | RuntimeException e) {
            drop();
            call.reject("Could not save the file. Check the free storage and try again.");
        }
    }

    @PluginMethod
    public synchronized void keepDone(PluginCall call) {
        try {
            if (keep == null) throw new IOException("closed");
            keep.close();
            keep = null;
            if (keepUri != null) {
                ContentValues v = new ContentValues();
                v.put(MediaStore.MediaColumns.IS_PENDING, 0);
                getContext().getContentResolver().update(keepUri, v, null, null);
            }
            keepUri = null;
            keepFile = null;
            call.resolve();
        } catch (IOException | RuntimeException e) {
            drop();
            call.reject("Could not save the file. Check the free storage and try again.");
        }
    }

    @PluginMethod
    public synchronized void keepCancel(PluginCall call) { drop(); call.resolve(); }

    /** Takes away a file that did not arrive whole. */
    private void drop() {
        try { if (keep != null) keep.close(); } catch (IOException ignored) {}
        keep = null;
        if (keepUri != null) getContext().getContentResolver().delete(keepUri, null, null);
        if (keepFile != null) keepFile.delete();
        keepUri = null;
        keepFile = null;
    }

    private void launchOverlay(PluginCall call) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && !Settings.canDrawOverlays(getContext())) {
            try {
                Intent permIntent = new Intent(
                        Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                        Uri.parse("package:" + getContext().getPackageName())
                );
                permIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getContext().startActivity(permIntent);
            } catch (Exception ignored) {}
            JSObject out = new JSObject();
            out.put("running", false);
            out.put("needsOverlayPermission", true);
            call.resolve(out);
            return;
        }

        Intent svc = new Intent(getContext(), PilotOverlayService.class)
                .putExtra("providerKind", call.getString("providerKind", ""))
                .putExtra("apiKey", call.getString("apiKey", ""))
                .putExtra("baseUrl", call.getString("baseUrl", ""))
                .putExtra("model", call.getString("model", ""))
                .putExtra("wakeName", call.getString("wakeName", ""))
                .putExtra("task", call.getString("text", ""));
        try {
            ArrayList<String> models = new ArrayList<>();
            for (Object m : call.getArray("models", new JSArray()).toList()) models.add(String.valueOf(m));
            svc.putStringArrayListExtra("models", models);
        } catch (Exception ignored) {}
        try {
            ContextCompat.startForegroundService(getContext(), svc);
        } catch (Exception e) {
            call.reject("Could not start Bloom overlay: " + e.getMessage());
            return;
        }
        if (!call.getString("text", "").isEmpty()) return;  // task() answers when the work is done
        JSObject out = new JSObject();
        out.put("running", true);
        out.put("overlay", true);
        call.resolve(out);
    }

    @PluginMethod
    public void stop(PluginCall call) {
        getContext().stopService(new Intent(getContext(), PilotOverlayService.class));
        JSObject out = new JSObject();
        out.put("running", false);
        call.resolve(out);
    }

    @PluginMethod
    public void status(PluginCall call) {
        JSObject out = new JSObject();
        out.put("running", PilotOverlayService.isRunning);
        out.put("canDrawOverlays", Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(getContext()));
        call.resolve(out);
    }
}
