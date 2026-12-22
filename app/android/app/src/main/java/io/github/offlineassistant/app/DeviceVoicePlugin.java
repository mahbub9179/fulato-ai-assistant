package io.github.offlineassistant.app;

import android.Manifest;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import android.util.Base64;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/**
 * The phone's own voice services: speech to text (the web view has none) and text to speech, spoken into a file so the
 * Video Studio can put it on the timeline. Nothing is sent to FULATO; the phone's speech service does the work.
 */
@CapacitorPlugin(name = "DeviceVoice", permissions = {@Permission(alias = "mic", strings = {Manifest.permission.RECORD_AUDIO})})
public class DeviceVoicePlugin extends Plugin {
    private final Handler ui = new Handler(Looper.getMainLooper());
    private SpeechRecognizer ears;
    private TextToSpeech tts;
    private boolean ttsReady;
    private final List<PluginCall> waiting = new ArrayList<>();
    private final Map<String, PluginCall> speaking = new ConcurrentHashMap<>();
    private int count;

    // ---------------------------------------------------------------- listening

    @PluginMethod
    public void available(PluginCall call) {
        call.resolve(new JSObject().put("listen", SpeechRecognizer.isRecognitionAvailable(getContext())));
    }

    @PluginMethod
    public void listen(PluginCall call) {
        if (!SpeechRecognizer.isRecognitionAvailable(getContext())) {
            call.reject("This phone has no speech service. Install or turn on Speech Services by Google.", "unavailable");
        } else if (getPermissionState("mic") != PermissionState.GRANTED) {
            requestPermissionForAlias("mic", call, "micAnswered");
        } else {
            startListening(call);
        }
    }

    @PermissionCallback
    private void micAnswered(PluginCall call) {
        if (getPermissionState("mic") == PermissionState.GRANTED) startListening(call);
        else call.reject("Microphone permission denied", "not-allowed");
    }

    private void startListening(final PluginCall call) {
        final String lang = call.getString("lang", Locale.getDefault().toLanguageTag());
        ui.post(() -> {
            closeEars();
            ears = SpeechRecognizer.createSpeechRecognizer(getContext());
            ears.setRecognitionListener(new RecognitionListener() {
                @Override public void onReadyForSpeech(Bundle params) { notifyListeners("start", new JSObject()); }
                @Override public void onBeginningOfSpeech() {}
                @Override public void onRmsChanged(float rmsdB) {}
                @Override public void onBufferReceived(byte[] buffer) {}
                @Override public void onEndOfSpeech() {}
                @Override public void onEvent(int eventType, Bundle params) {}
                @Override public void onPartialResults(Bundle b) { say(b, false); }
                @Override public void onResults(Bundle b) { say(b, true); done(""); }
                @Override public void onError(int error) { done(name(error)); }
            });
            Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang);
            i.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
            i.putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, getContext().getPackageName());
            try {
                ears.startListening(i);
                call.resolve();
            } catch (RuntimeException e) {
                closeEars();
                call.reject("The phone's speech service could not start.", "service-not-allowed");
            }
        });
    }

    private void say(Bundle b, boolean last) {
        ArrayList<String> r = b == null ? null : b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        if (r != null && !r.isEmpty() && r.get(0) != null && !r.get(0).isEmpty())
            notifyListeners("text", new JSObject().put("text", r.get(0)).put("final", last));
    }

    private void done(String error) {
        closeEars();
        notifyListeners("end", new JSObject().put("error", error));
    }

    /** The same error names a browser gives. */
    private static String name(int e) {
        switch (e) {
            case SpeechRecognizer.ERROR_NO_MATCH:
            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT: return "no-speech";
            case SpeechRecognizer.ERROR_AUDIO: return "audio-capture";
            case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS: return "not-allowed";
            case SpeechRecognizer.ERROR_NETWORK:
            case SpeechRecognizer.ERROR_NETWORK_TIMEOUT:
            case SpeechRecognizer.ERROR_SERVER: return "network";
            case SpeechRecognizer.ERROR_CLIENT: return "aborted";
            case 12: // ERROR_LANGUAGE_NOT_SUPPORTED (Android 12)
            case 13: return "language-not-supported"; // ERROR_LANGUAGE_UNAVAILABLE
            default: return "service-not-allowed";
        }
    }

    private void closeEars() {
        if (ears != null) {
            SpeechRecognizer old = ears;
            ears = null;
            try { old.destroy(); } catch (RuntimeException ignored) { }
        }
    }

    /** Finishes with what was heard so far. */
    @PluginMethod
    public void stopListening(PluginCall call) {
        ui.post(() -> {
            if (ears != null) ears.stopListening();
            call.resolve();
        });
    }

    @PluginMethod
    public void cancelListening(PluginCall call) {
        ui.post(() -> {
            if (ears != null) done("aborted");
            call.resolve();
        });
    }

    // ---------------------------------------------------------------- speaking

    /** Runs the call when the speech engine is ready. */
    private synchronized void withTts(PluginCall call) {
        if (ttsReady) { serve(call); return; }
        waiting.add(call);
        if (tts != null) return;
        tts = new TextToSpeech(getContext(), status -> {
            List<PluginCall> all;
            synchronized (this) {
                ttsReady = status == TextToSpeech.SUCCESS;
                all = new ArrayList<>(waiting);
                waiting.clear();
                if (!ttsReady) tts = null;
            }
            if (ttsReady) tts.setOnUtteranceProgressListener(new Progress());
            for (PluginCall c : all) {
                if (ttsReady) serve(c);
                else c.reject("This phone has no text to speech engine. Install or turn on Speech Services by Google.");
            }
        });
    }

    private void serve(PluginCall call) {
        try {
            if ("voices".equals(call.getMethodName())) sendVoices(call);
            else synth(call);
        } catch (RuntimeException e) {
            call.reject("The phone's voice could not be used.");
        }
    }

    @PluginMethod
    public void voices(PluginCall call) { withTts(call); }

    @PluginMethod
    public void speak(PluginCall call) { withTts(call); }

    private void sendVoices(PluginCall call) {
        JSArray out = new JSArray();
        Set<Voice> all = tts.getVoices();
        if (all != null) for (Voice v : all) {
            Set<String> f = v.getFeatures();
            if (f != null && f.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED)) continue;
            out.put(new JSObject().put("id", v.getName()).put("lang", v.getLocale().toLanguageTag())
                .put("name", v.getLocale().getDisplayName(Locale.ENGLISH)).put("online", v.isNetworkConnectionRequired()));
        }
        call.resolve(new JSObject().put("voices", out));
    }

    private void synth(PluginCall call) {
        String text = call.getString("text", ""), voice = call.getString("voice", ""), lang = call.getString("lang", "");
        if (text == null || text.trim().isEmpty()) { call.reject("Type what to say."); return; }
        if (text.length() > TextToSpeech.getMaxSpeechInputLength()) { call.reject("That text is too long."); return; }
        boolean set = false;
        if (voice != null && !voice.isEmpty() && tts.getVoices() != null)
            for (Voice v : tts.getVoices()) if (v.getName().equals(voice)) { set = tts.setVoice(v) == TextToSpeech.SUCCESS; break; }
        if (!set) {
            Locale l = lang == null || lang.isEmpty() ? Locale.getDefault() : Locale.forLanguageTag(lang);
            if (tts.setLanguage(l) < TextToSpeech.LANG_AVAILABLE) {
                call.reject("The phone has no voice for " + l.getDisplayLanguage(Locale.ENGLISH) + ". Add it in the phone's Text-to-speech settings.");
                return;
            }
        }
        Float rate = call.getFloat("rate", 1f);
        tts.setSpeechRate(rate == null ? 1f : Math.max(0.4f, Math.min(2.5f, rate)));
        String id = "fulato-" + (++count);
        File f = new File(getContext().getCacheDir(), id + ".wav");
        speaking.put(id, call);
        if (tts.synthesizeToFile(text, new Bundle(), f, id) != TextToSpeech.SUCCESS) finish(id, false);
    }

    private class Progress extends UtteranceProgressListener {
        @Override public void onStart(String id) {}
        @Override public void onDone(String id) { finish(id, true); }
        @Override public void onError(String id) { finish(id, false); }
        @Override public void onError(String id, int code) { finish(id, false); }
    }

    private void finish(String id, boolean ok) {
        PluginCall call = speaking.remove(id);
        File f = new File(getContext().getCacheDir(), id + ".wav");
        try {
            if (call == null) return;
            if (!ok || f.length() < 100) { call.reject("The phone could not make that voice. Try another voice, or connect to the internet."); return; }
            ByteArrayOutputStream b = new ByteArrayOutputStream((int) f.length());
            try (FileInputStream in = new FileInputStream(f)) {
                byte[] q = new byte[65536];
                for (int n; (n = in.read(q)) > 0; ) b.write(q, 0, n);
            }
            call.resolve(new JSObject().put("wav", Base64.encodeToString(b.toByteArray(), Base64.NO_WRAP)));
        } catch (java.io.IOException e) {
            call.reject("The phone could not save that voice.");
        } finally {
            //noinspection ResultOfMethodCallIgnored
            f.delete();
        }
    }

    @Override
    protected void handleOnDestroy() {
        closeEars();
        if (tts != null) { tts.shutdown(); tts = null; ttsReady = false; }
        for (PluginCall c : new HashMap<>(speaking).values()) c.reject("Stopped.");
        speaking.clear();
    }
}
