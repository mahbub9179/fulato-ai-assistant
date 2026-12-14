package io.github.offlineassistant.app;

import android.Manifest;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import androidx.core.content.ContextCompat;

import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

/** JavaScript bridge: Wake.start({ base, token }), Wake.stop(), Wake.status(). */
@CapacitorPlugin(name = "Wake", permissions = {
        @Permission(alias = "microphone", strings = { Manifest.permission.RECORD_AUDIO }),
        @Permission(alias = "notifications", strings = { "android.permission.POST_NOTIFICATIONS" }),
})
public class WakePlugin extends Plugin {

    /** False in the Google Play build, whose manifest leaves WakeService out. */
    private boolean available() {
        Intent i = new Intent(getContext(), WakeService.class);
        return getContext().getPackageManager().resolveService(i, 0) != null;
    }

    @PluginMethod
    public void start(PluginCall call) {
        if (!available()) {
            JSObject off = new JSObject();
            off.put("running", false);
            off.put("available", false);
            call.resolve(off);
            return;
        }
        boolean needNotes = Build.VERSION.SDK_INT >= 33 && getPermissionState("notifications") != PermissionState.GRANTED;
        if (getPermissionState("microphone") != PermissionState.GRANTED || needNotes) {
            String[] aliases = Build.VERSION.SDK_INT >= 33 ? new String[] { "microphone", "notifications" } : new String[] { "microphone" };
            requestPermissionForAliases(aliases, call, "afterPermission");
            return;
        }
        begin(call);
    }

    @PermissionCallback
    private void afterPermission(PluginCall call) {
        if (getPermissionState("microphone") != PermissionState.GRANTED) {
            call.reject("Microphone permission is needed for hands-free listening");
            return;
        }
        begin(call);
    }

    private void begin(PluginCall call) {
        String base = call.getString("base", "");
        String fp = call.getString("fingerprint", "");
        String host = TlsPinStore.extractHost(base);
        String normFp = TlsPinStore.normalize(fp);
        if (!host.isEmpty() && !normFp.isEmpty()) {
            TlsPinStore.save(getContext(), host, normFp);
        }
        Intent i = new Intent(getContext(), WakeService.class)
                .putExtra("base", base)
                .putExtra("token", call.getString("token", ""))
                .putExtra("session", call.getString("session", ""))
                .putExtra("fingerprint", normFp);
        try {
            ContextCompat.startForegroundService(getContext(), i);
        } catch (Exception e) {
            call.reject("Could not start listening: " + e.getMessage());
            return;
        }
        JSObject r = new JSObject();
        r.put("running", true);
        call.resolve(r);
    }

    @PluginMethod
    public void stop(PluginCall call) {
        WakeService.prefs(getContext()).edit().putBoolean("enabled", false).apply();
        getContext().stopService(new Intent(getContext(), WakeService.class));
        call.resolve();
    }

    @PluginMethod
    public void status(PluginCall call) {
        JSObject r = new JSObject();
        r.put("running", WakeService.running);
        r.put("available", available());
        call.resolve(r);
    }

    @PluginMethod
    public void checkVoicePermissions(PluginCall call) {
        JSObject r = new JSObject();
        r.put("microphone", getPermissionState("microphone").toString());
        r.put("notifications", Build.VERSION.SDK_INT >= 33
                ? getPermissionState("notifications").toString()
                : "granted");
        call.resolve(r);
    }

    @PluginMethod
    public void requestVoicePermissions(PluginCall call) {
        String[] aliases = Build.VERSION.SDK_INT >= 33
                ? new String[] { "microphone", "notifications" }
                : new String[] { "microphone" };
        requestPermissionForAliases(aliases, call, "afterVoicePermissions");
    }

    @PermissionCallback
    private void afterVoicePermissions(PluginCall call) {
        checkVoicePermissions(call);
    }

    @PluginMethod
    public void openAppSettings(PluginCall call) {
        String target = call.getString("target", "app");
        String pkg = getContext().getPackageName();
        Intent i;
        try {
            if ("notifications".equals(target) && Build.VERSION.SDK_INT >= 26) {
                i = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                        .putExtra(Settings.EXTRA_APP_PACKAGE, pkg);
            } else if ("background_service".equals(target) && Build.VERSION.SDK_INT >= 23) {
                i = new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS);
            } else if ("default_assistant".equals(target)) {
                i = new Intent(Settings.ACTION_VOICE_INPUT_SETTINGS);
            } else {
                i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.fromParts("package", pkg, null));
            }
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(i);
            call.resolve();
        } catch (Exception primary) {
            try {
                Intent fallback = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.fromParts("package", pkg, null));
                fallback.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getContext().startActivity(fallback);
                call.resolve();
            } catch (Exception e) {
                call.reject("Could not open settings: " + e.getMessage());
            }
        }
    }
}
