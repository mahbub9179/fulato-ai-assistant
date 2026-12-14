package io.github.offlineassistant.app;

import android.app.Activity;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * Exposes live OTA web-bundle update status & on-demand check/apply to the Capacitor UI.
 * Works identically on direct APK installs and Google Play Store installs (web assets only).
 */
@CapacitorPlugin(name = "FulatoOta")
public class OtaPlugin extends Plugin {

    @PluginMethod
    public void getStatus(PluginCall call) {
        Activity act = getActivity();
        if (act == null) {
            call.reject("Activity unavailable");
            return;
        }
        JSObject ret = new JSObject();
        ret.put("installedVersion", OtaUpdater.appVersion(act));
        ret.put("activeVersion", OtaUpdater.activeVersion(act));
        call.resolve(ret);
    }

    @PluginMethod
    public void checkAndApply(PluginCall call) {
        Activity act = getActivity();
        if (act == null) {
            call.reject("Activity unavailable");
            return;
        }
        new Thread(() -> {
            OtaUpdater.CheckResult res = OtaUpdater.runCheckAndApply(act, getBridge());
            JSObject ret = new JSObject();
            ret.put("current_version", res.currentVersion);
            ret.put("latest_version", res.latestVersion);
            ret.put("update_available", res.updateAvailable);
            ret.put("applied_now", res.appliedNow);
            ret.put("release_url", res.releaseUrl);
            ret.put("error", res.error);
            call.resolve(ret);
        }, "fulato-ota-manual").start();
    }
}
