package io.github.offlineassistant.app;

import android.os.Bundle;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(WakePlugin.class); // hands-free wake word service
        super.onCreate(savedInstanceState);
    }
}
