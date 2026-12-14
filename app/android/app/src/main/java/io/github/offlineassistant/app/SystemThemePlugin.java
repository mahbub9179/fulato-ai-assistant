package io.github.offlineassistant.app;

import android.graphics.Color;

import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsControllerCompat;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/** Keeps the Android status bar and navigation bar in step with the app's Light or Dark theme. */
@CapacitorPlugin(name = "SystemTheme")
public class SystemThemePlugin extends Plugin {
    @PluginMethod
    public void apply(PluginCall call) {
        final boolean dark = Boolean.TRUE.equals(call.getBoolean("dark", false));
        final int color = Color.parseColor(dark ? "#0d121b" : "#ffffff");
        getActivity().runOnUiThread(() -> {
            android.view.Window w = getActivity().getWindow();
            w.getDecorView().setBackgroundColor(color);
            // Android 15+ draws these bars transparent over the window background; older versions need the colour.
            w.setStatusBarColor(color);
            w.setNavigationBarColor(color);
            WindowInsetsControllerCompat bars = WindowCompat.getInsetsController(w, w.getDecorView());
            bars.setAppearanceLightStatusBars(!dark);
            bars.setAppearanceLightNavigationBars(!dark);
            call.resolve(new JSObject());
        });
    }
}
