package io.github.offlineassistant.app;

import android.content.Intent;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Bundle;
import android.os.SystemClock;
import android.webkit.SslErrorHandler;
import android.webkit.WebView;

import androidx.activity.OnBackPressedCallback;

import com.getcapacitor.BridgeActivity;
import com.getcapacitor.BridgeWebViewClient;

public class MainActivity extends BridgeActivity {
    private OnBackPressedCallback backCallback;
    private long lastBackEventMs = 0L;

    private void dispatchFulatoBack() {
        long now = SystemClock.uptimeMillis();
        if (now - lastBackEventMs < 180L) {
            return; // Prevent duplicate back events from rapid or double-dispatched presses
        }
        lastBackEventMs = now;
        if (bridge != null && bridge.getWebView() != null) {
            bridge.getWebView().evaluateJavascript(
                "(function(){try{return window.__fulatoHandleBack ? String(!!window.__fulatoHandleBack()) : 'false';}catch(e){return 'false';}})()",
                value -> {
                    // value is JSON-encoded string: "\"true\"" or "\"false\""
                    if ("\"false\"".equals(value) || "false".equals(value)) {
                        moveTaskToBack(true);
                    }
                }
            );
        } else {
            moveTaskToBack(true);
        }
    }

    private void ensureTopBackCallback() {
        if (backCallback != null) {
            backCallback.remove();
        }
        backCallback = new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                dispatchFulatoBack();
            }
        };
        // Register at the top of the LIFO dispatcher stack so FULATO's handler runs before Capacitor's default plugin callback
        getOnBackPressedDispatcher().addCallback(this, backCallback);
    }

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(WakePlugin.class); // hands-free wake word service
        registerPlugin(TlsPinPlugin.class); // SHA-256 certificate pinning for LAN TLS
        registerPlugin(LocalModelsPlugin.class); // On-device hardware inspection & resumable model downloader
        registerPlugin(OtaPlugin.class); // Live OTA web-bundle updater (APK & Google Play)
        registerPlugin(SecureVaultPlugin.class); // Hardware-backed Android Keystore AES-256-GCM vault
        registerPlugin(SystemThemePlugin.class); // Status and navigation bars follow the Light/Dark theme
        registerPlugin(VideoSaverPlugin.class); // Finished Video Studio exports go to the gallery
        registerPlugin(DeviceVoicePlugin.class); // The phone's own speech to text and text to speech
        registerPlugin(PilotOverlayPlugin.class); // Always-on-top floating FULATO Pilot over all phone apps
        registerPlugin(ShareReceiverPlugin.class); // Receive text, links, images & PDFs shared into FULATO
        super.onCreate(savedInstanceState);
        ShareReceiverPlugin.handleIncomingIntent(this, getIntent());

        if (this.bridge != null) {
            this.bridge.setWebViewClient(new BridgeWebViewClient(this.bridge) {
                @Override
                public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                    String host = "";
                    if (error != null && error.getUrl() != null) {
                        Uri u = Uri.parse(error.getUrl());
                        if (u.getHost() != null) {
                            host = u.getHost();
                        }
                    }
                    if (error != null && TlsPinStore.matches(MainActivity.this, host, error.getCertificate())) {
                        handler.proceed();
                    } else {
                        handler.cancel();
                    }
                }
            });
            OtaUpdater.applySavedIfNewer(this, this.bridge);
            OtaUpdater.checkAndApplyInBackground(this, this.bridge);
        }

        ensureTopBackCallback();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        ShareReceiverPlugin.handleIncomingIntent(this, intent);
    }

    @Override
    public void onResume() {
        super.onResume();
        ensureTopBackCallback();
        if (this.bridge != null) {
            OtaUpdater.checkAndApplyInBackground(this, this.bridge);
        }
    }
}
