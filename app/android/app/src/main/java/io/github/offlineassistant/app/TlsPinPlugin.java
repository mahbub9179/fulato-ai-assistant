package io.github.offlineassistant.app;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/** Capacitor bridge for managing the pinned SHA-256 TLS certificate fingerprint. */
@CapacitorPlugin(name = "TlsPin")
public class TlsPinPlugin extends Plugin {

    @PluginMethod
    public void setPin(PluginCall call) {
        String host = call.getString("host", "").trim();
        String norm = TlsPinStore.normalize(call.getString("fingerprint", ""));
        if (host.isEmpty() || norm.isEmpty()) {
            call.reject("A valid host and 64-character SHA-256 fingerprint are required");
            return;
        }
        TlsPinStore.save(getContext(), host, norm);
        JSObject r = new JSObject();
        r.put("ok", true);
        r.put("host", host.toLowerCase());
        r.put("fingerprint", norm);
        call.resolve(r);
    }

    @PluginMethod
    public void clearPin(PluginCall call) {
        TlsPinStore.clear(getContext());
        call.resolve();
    }

    @PluginMethod
    public void getPin(PluginCall call) {
        JSObject r = new JSObject();
        r.put("host", TlsPinStore.pinnedHost(getContext()));
        r.put("fingerprint", TlsPinStore.pinnedFingerprint(getContext()));
        call.resolve(r);
    }
}
