package io.github.offlineassistant.app;

import android.Manifest;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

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

import java.util.ArrayList;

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
                .putExtra("wakeName", call.getString("wakeName", ""));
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
