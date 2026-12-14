package io.github.offlineassistant.app;

import android.net.Uri;
import android.net.http.SslError;
import android.os.Bundle;
import android.webkit.SslErrorHandler;
import android.webkit.WebView;

import androidx.activity.OnBackPressedCallback;

import com.getcapacitor.BridgeActivity;
import com.getcapacitor.BridgeWebViewClient;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(WakePlugin.class); // hands-free wake word service
        registerPlugin(TlsPinPlugin.class); // SHA-256 certificate pinning for LAN TLS
        registerPlugin(LocalModelsPlugin.class); // On-device hardware inspection & resumable model downloader
        registerPlugin(OtaPlugin.class); // Live OTA web-bundle updater (APK & Google Play)
        super.onCreate(savedInstanceState);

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

        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                if (bridge != null && bridge.getWebView() != null) {
                    bridge.getWebView().evaluateJavascript(
                        "(function(){return window.__fulatoHandleBack ? !!window.__fulatoHandleBack() : false;})()",
                        value -> {
                            if (!"true".equals(value)) {
                                moveTaskToBack(true);
                            }
                        }
                    );
                } else {
                    moveTaskToBack(true);
                }
            }
        });
    }

    @Override
    public void onResume() {
        super.onResume();
        if (this.bridge != null) {
            OtaUpdater.checkAndApplyInBackground(this, this.bridge);
        }
    }
}
