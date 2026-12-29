package io.github.offlineassistant.app;

import android.animation.ValueAnimator;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.drawable.GradientDrawable;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.media.AudioManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.provider.AlarmClock;
import android.provider.Settings;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.view.animation.LinearInterpolator;
import android.widget.LinearLayout;
import android.widget.TextView;

import androidx.core.app.NotificationCompat;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Always-on-top system-wide FULATO Floating Flower Pilot for Android.
 * Stays floating above every app even when FULATO is minimized or closed.
 */
public class PilotOverlayService extends Service {
    public static volatile boolean isRunning = false;

    public static final String ACTION_STOP = "io.github.offlineassistant.app.PILOT_STOP";
    private static final String CHANNEL_ID = "fulato_pilot_overlay";
    private static final int NOTIF_ID = 4209;

    private WindowManager windowManager;
    private WindowManager.LayoutParams overlayParams;
    private LinearLayout rootLayout;
    private FlowerOrbView flowerView;
    private TextView statusText;
    private View dotView;

    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final ExecutorService executor = Executors.newSingleThreadExecutor();

    private SpeechRecognizer speechRecognizer;
    private TextToSpeech tts;
    private volatile boolean ttsReady = false;
    private volatile boolean speaking = false;
    private volatile boolean busy = false;
    private volatile boolean destroyed = false;

    // Kept strictly in memory — never logged or persisted to disk.
    private String providerKind = "";
    private String apiKey = "";
    private String baseUrl = "";
    private String modelName = "";
    private String wakeName = "";

    private static final String SYSTEM_PROMPT =
            "You are FULATO Mobile Pilot running on an Android phone. " +
            "Reply ONLY with a single compact JSON object (no markdown fences): " +
            "{\"action\":\"...\",\"reply\":\"<1 concise spoken sentence in the user's exact language>\", ...}. " +
            "Actions: " +
            "open_app (app), open_url (url), youtube_search (query), google_search (query), " +
            "set_alarm (hour, minute, label), set_timer (seconds, label), " +
            "volume (direction: up|down|mute), flashlight (on: true|false), " +
            "open_settings (section: wifi|bluetooth|display|sound|battery|home), " +
            "call_dial (number), share_text (text), or reply (general Q&A). " +
            "ALWAYS match the user's spoken language (Bengali->Bengali, English->English, Hindi->Hindi, etc.) in reply.";

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        isRunning = true;
        destroyed = false;
        windowManager = (WindowManager) getSystemService(WINDOW_SERVICE);
        initNotificationChannel();
        startForegroundCompat();
        initOverlayUi();
        initTts();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (intent != null) {
            String pk = intent.getStringExtra("providerKind");
            String ak = intent.getStringExtra("apiKey");
            String bu = intent.getStringExtra("baseUrl");
            String md = intent.getStringExtra("model");
            String wn = intent.getStringExtra("wakeName");
            if (pk != null) providerKind = pk.trim().toLowerCase(Locale.US);
            if (ak != null) apiKey = ak.trim();
            if (bu != null) baseUrl = bu.trim();
            if (md != null) modelName = md.trim();
            if (wn != null) wakeName = wn.trim();
        }
        setStatus(wakeName.isEmpty() ? "Listening" : "Say \"" + wakeName + "\"", false);
        mainHandler.removeCallbacks(restartListenTask);
        mainHandler.postDelayed(restartListenTask, 350);
        return START_NOT_STICKY;
    }

    private void initNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(
                    CHANNEL_ID,
                    "FULATO Pilot",
                    NotificationManager.IMPORTANCE_LOW
            );
            ch.setDescription("Floating voice assistant overlay");
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.createNotificationChannel(ch);
        }
    }

    private void startForegroundCompat() {
        Intent stopIntent = new Intent(this, PilotOverlayService.class).setAction(ACTION_STOP);
        int piFlags = Build.VERSION.SDK_INT >= Build.VERSION_CODES.M
                ? PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
                : PendingIntent.FLAG_UPDATE_CURRENT;
        PendingIntent stopPi = PendingIntent.getService(this, 1, stopIntent, piFlags);

        Intent openIntent = new Intent(this, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent openPi = PendingIntent.getActivity(this, 2, openIntent, piFlags);

        Notification notif = new NotificationCompat.Builder(this, CHANNEL_ID)
                .setSmallIcon(R.mipmap.ic_launcher)
                .setContentTitle("FULATO Pilot is active")
                .setContentText("Floating over your screen — speak anytime")
                .setOngoing(true)
                .setContentIntent(openPi)
                .addAction(0, "Stop Pilot", stopPi)
                .build();

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
        } else {
            startForeground(NOTIF_ID, notif);
        }
    }

    private int dp(float v) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

    private void initOverlayUi() {
        if (windowManager == null) return;
        rootLayout = new LinearLayout(this);
        rootLayout.setOrientation(LinearLayout.VERTICAL);
        rootLayout.setGravity(Gravity.CENTER_HORIZONTAL);
        rootLayout.setPadding(dp(4), dp(4), dp(4), dp(4));

        flowerView = new FlowerOrbView(this);
        LinearLayout.LayoutParams orbLp = new LinearLayout.LayoutParams(dp(64), dp(64));
        rootLayout.addView(flowerView, orbLp);

        // Compact English status pill + X close button
        LinearLayout pill = new LinearLayout(this);
        pill.setOrientation(LinearLayout.HORIZONTAL);
        pill.setGravity(Gravity.CENTER_VERTICAL);
        pill.setPadding(dp(10), dp(4), dp(6), dp(4));
        GradientDrawable pillBg = new GradientDrawable();
        pillBg.setColor(Color.argb(220, 15, 23, 42));
        pillBg.setCornerRadius(dp(999));
        pillBg.setStroke(dp(1), Color.argb(46, 255, 255, 255));
        pill.setBackground(pillBg);

        dotView = new View(this);
        GradientDrawable dotBg = new GradientDrawable();
        dotBg.setShape(GradientDrawable.OVAL);
        dotBg.setColor(Color.parseColor("#2DD4BF"));
        dotView.setBackground(dotBg);
        LinearLayout.LayoutParams dotLp = new LinearLayout.LayoutParams(dp(7), dp(7));
        dotLp.rightMargin = dp(6);
        pill.addView(dotView, dotLp);

        statusText = new TextView(this);
        statusText.setText("Listening");
        statusText.setTextColor(Color.parseColor("#F8FAFC"));
        statusText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f);
        statusText.setSingleLine(true);
        pill.addView(statusText);

        TextView closeBtn = new TextView(this);
        closeBtn.setText("✕");
        closeBtn.setTextColor(Color.parseColor("#CBD5E1"));
        closeBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f);
        closeBtn.setGravity(Gravity.CENTER);
        GradientDrawable xBg = new GradientDrawable();
        xBg.setShape(GradientDrawable.OVAL);
        xBg.setColor(Color.argb(28, 255, 255, 255));
        closeBtn.setBackground(xBg);
        LinearLayout.LayoutParams xLp = new LinearLayout.LayoutParams(dp(22), dp(22));
        xLp.leftMargin = dp(7);
        closeBtn.setOnClickListener(v -> stopSelf());
        pill.addView(closeBtn, xLp);

        LinearLayout.LayoutParams pillLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
        );
        pillLp.topMargin = dp(4);
        rootLayout.addView(pill, pillLp);

        int overlayType = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                : WindowManager.LayoutParams.TYPE_PHONE;

        overlayParams = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                overlayType,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                PixelFormat.TRANSLUCENT
        );
        overlayParams.gravity = Gravity.TOP | Gravity.CENTER_HORIZONTAL;
        overlayParams.x = 0;
        overlayParams.y = dp(42);

        // Smooth drag anywhere + tap to listen/stop
        flowerView.setOnTouchListener(new View.OnTouchListener() {
            private int startX, startY;
            private float downRawX, downRawY;
            private boolean dragged;

            @Override
            public boolean onTouch(View v, MotionEvent ev) {
                switch (ev.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        startX = overlayParams.x;
                        startY = overlayParams.y;
                        downRawX = ev.getRawX();
                        downRawY = ev.getRawY();
                        dragged = false;
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        float dx = ev.getRawX() - downRawX;
                        float dy = ev.getRawY() - downRawY;
                        if (Math.hypot(dx, dy) > dp(6)) dragged = true;
                        if (dragged) {
                            overlayParams.x = startX + Math.round(dx);
                            overlayParams.y = Math.max(dp(12), startY + Math.round(dy));
                            try {
                                windowManager.updateViewLayout(rootLayout, overlayParams);
                            } catch (Exception ignored) {}
                        }
                        return true;
                    case MotionEvent.ACTION_UP:
                        if (!dragged) {
                            onOrbTap();
                        }
                        return true;
                    default:
                        return false;
                }
            }
        });

        try {
            windowManager.addView(rootLayout, overlayParams);
        } catch (Exception e) {
            stopSelf();
        }
    }

    private void onOrbTap() {
        if (speaking) {
            try {
                if (tts != null) tts.stop();
            } catch (Exception ignored) {}
            speaking = false;
            setStatus("Listening", false);
            scheduleListen(250);
            return;
        }
        if (!busy) {
            startListeningOnce();
        }
    }

    private void setStatus(String text, boolean active) {
        mainHandler.post(() -> {
            if (statusText != null) statusText.setText(text);
            if (dotView != null && dotView.getBackground() instanceof GradientDrawable) {
                ((GradientDrawable) dotView.getBackground()).setColor(
                        Color.parseColor(active ? "#38BDF8" : "#2DD4BF")
                );
            }
            if (flowerView != null) flowerView.setActive(active);
        });
    }

    private void initTts() {
        tts = new TextToSpeech(this, status -> {
            if (status == TextToSpeech.SUCCESS) {
                ttsReady = true;
                tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                    @Override
                    public void onStart(String utteranceId) {
                        speaking = true;
                        setStatus("Speaking…", true);
                    }

                    @Override
                    public void onDone(String utteranceId) {
                        speaking = false;
                        setStatus(wakeName.isEmpty() ? "Listening" : "Say \"" + wakeName + "\"", false);
                        scheduleListen(400);
                    }

                    @Override
                    public void onError(String utteranceId) {
                        speaking = false;
                        setStatus("Listening", false);
                        scheduleListen(500);
                    }
                });
            }
        });
    }

    private void speak(String text) {
        String msg = text == null ? "" : text.trim();
        if (msg.isEmpty() || destroyed) {
            scheduleListen(350);
            return;
        }
        if (!ttsReady || tts == null) {
            scheduleListen(500);
            return;
        }
        mainHandler.post(() -> {
            try {
                Locale loc = Locale.US;
                if (Pattern.compile("[\\u0980-\\u09FF]").matcher(msg).find()) {
                    loc = new Locale("bn", "BD");
                } else if (Pattern.compile("[\\u0900-\\u097F]").matcher(msg).find()) {
                    loc = new Locale("hi", "IN");
                } else if (Pattern.compile("[\\u0600-\\u06FF]").matcher(msg).find()) {
                    loc = new Locale("ar", "SA");
                }
                int res = tts.setLanguage(loc);
                if (res == TextToSpeech.LANG_MISSING_DATA || res == TextToSpeech.LANG_NOT_SUPPORTED) {
                    tts.setLanguage(Locale.getDefault());
                }
                speaking = true;
                setStatus("Speaking…", true);
                Bundle b = new Bundle();
                tts.speak(msg, TextToSpeech.QUEUE_FLUSH, b, "pilot_" + System.currentTimeMillis());
            } catch (Exception e) {
                speaking = false;
                scheduleListen(500);
            }
        });
    }

    private final Runnable restartListenTask = this::startListeningOnce;

    private void scheduleListen(long delayMs) {
        if (destroyed) return;
        mainHandler.removeCallbacks(restartListenTask);
        mainHandler.postDelayed(restartListenTask, delayMs);
    }

    private void startListeningOnce() {
        if (destroyed || speaking || busy) return;
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            setStatus("Mic ready", false);
            return;
        }
        try {
            if (speechRecognizer != null) {
                try { speechRecognizer.destroy(); } catch (Exception ignored) {}
            }
            speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this);
            speechRecognizer.setRecognitionListener(new RecognitionListener() {
                @Override public void onReadyForSpeech(Bundle params) {
                    setStatus(wakeName.isEmpty() ? "Listening" : "Say \"" + wakeName + "\"", false);
                }
                @Override public void onBeginningOfSpeech() { setStatus("Hearing…", true); }
                @Override public void onRmsChanged(float rmsdB) {
                    if (flowerView != null) flowerView.setAudioLevel(Math.max(0f, Math.min(1f, (rmsdB + 2f) / 12f)));
                }
                @Override public void onBufferReceived(byte[] buffer) {}
                @Override public void onEndOfSpeech() { setStatus("Thinking…", true); }
                @Override public void onError(int error) {
                    if (flowerView != null) flowerView.setAudioLevel(0f);
                    if (!destroyed && !speaking && !busy) {
                        setStatus(wakeName.isEmpty() ? "Listening" : "Say \"" + wakeName + "\"", false);
                        scheduleListen(error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY ? 1200 : 650);
                    }
                }
                @Override public void onResults(Bundle results) {
                    if (flowerView != null) flowerView.setAudioLevel(0f);
                    ArrayList<String> list = results != null
                            ? results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                            : null;
                    String spoken = (list != null && !list.isEmpty()) ? list.get(0).trim() : "";
                    if (spoken.isEmpty()) {
                        scheduleListen(450);
                        return;
                    }
                    handleSpokenCommand(spoken);
                }
                @Override public void onPartialResults(Bundle partialResults) {}
                @Override public void onEvent(int eventType, Bundle params) {}
            });

            Intent recIntent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            recIntent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            recIntent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.getDefault().toLanguageTag());
            recIntent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
            recIntent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false);
            speechRecognizer.startListening(recIntent);
        } catch (Exception e) {
            scheduleListen(1500);
        }
    }

    private void handleSpokenCommand(String raw) {
        String text = raw.trim();
        String low = text.toLowerCase(Locale.US);

        if (low.equals("stop") || low.equals("cancel") || low.equals("close pilot") || text.equals("থামো")) {
            stopSelf();
            return;
        }
        if (!wakeName.isEmpty()) {
            String wl = wakeName.toLowerCase(Locale.US);
            if (!low.contains(wl)) {
                scheduleListen(350);
                return;
            }
            text = text.replaceAll("(?i)" + Pattern.quote(wakeName), "").trim();
            if (text.isEmpty()) {
                speak("Yes, I am listening.");
                return;
            }
            low = text.toLowerCase(Locale.US);
        }

        // Instant local phone fast-path (0 ms, works even without API key)
        if (tryInstantPhoneAction(text, low)) {
            return;
        }

        if (apiKey.isEmpty()) {
            speak("Please add an API key in FULATO Settings to use voice AI.");
            return;
        }

        busy = true;
        setStatus("Thinking…", true);
        final String finalQuery = text;
        executor.execute(() -> {
            try {
                String rawReply = callAiApi(finalQuery);
                dispatchAiResponse(rawReply);
            } catch (Exception e) {
                busy = false;
                speak("Sorry, I could not reach the AI service right now.");
            }
        });
    }

    private boolean tryInstantPhoneAction(String text, String low) {
        if (low.startsWith("open ")) {
            String target = text.substring(5).trim();
            if (target.equalsIgnoreCase("wifi") || target.equalsIgnoreCase("wi-fi")) {
                openSettingsSection("wifi");
                speak("Opened Wi-Fi settings.");
                return true;
            }
            if (target.equalsIgnoreCase("bluetooth")) {
                openSettingsSection("bluetooth");
                speak("Opened Bluetooth settings.");
                return true;
            }
            if (target.equalsIgnoreCase("settings")) {
                openSettingsSection("home");
                speak("Opened Settings.");
                return true;
            }
            if (launchInstalledApp(target)) {
                speak("Opened " + target + ".");
                return true;
            }
        }
        if (low.contains("flashlight on") || low.contains("torch on")) {
            setFlashlight(true);
            speak("Flashlight is on.");
            return true;
        }
        if (low.contains("flashlight off") || low.contains("torch off")) {
            setFlashlight(false);
            speak("Flashlight is off.");
            return true;
        }
        if (low.equals("volume up") || low.equals("increase volume")) {
            adjustVolume("up");
            speak("Volume increased.");
            return true;
        }
        if (low.equals("volume down") || low.equals("decrease volume")) {
            adjustVolume("down");
            speak("Volume decreased.");
            return true;
        }
        if (low.equals("mute") || low.equals("unmute")) {
            adjustVolume("mute");
            speak("Toggled mute.");
            return true;
        }
        return false;
    }

    private String callAiApi(String userText) throws Exception {
        if ("gemini".equals(providerKind) || baseUrl.contains("generativelanguage.googleapis.com")) {
            String cleanModel = modelName.isEmpty() ? "gemini-3.1-flash-lite" : modelName.replaceFirst("^models/", "");
            String urlStr = "https://generativelanguage.googleapis.com/v1beta/models/"
                    + URLEncoder.encode(cleanModel, "UTF-8")
                    + ":generateContent?key=" + URLEncoder.encode(apiKey, "UTF-8");
            JSONObject body = new JSONObject();
            JSONObject sys = new JSONObject();
            sys.put("parts", new JSONArray().put(new JSONObject().put("text", SYSTEM_PROMPT)));
            body.put("systemInstruction", sys);
            JSONObject userMsg = new JSONObject();
            userMsg.put("role", "user");
            userMsg.put("parts", new JSONArray().put(new JSONObject().put("text", userText)));
            body.put("contents", new JSONArray().put(userMsg));
            JSONObject cfg = new JSONObject();
            cfg.put("temperature", 0.2);
            cfg.put("maxOutputTokens", 300);
            body.put("generationConfig", cfg);

            String resp = httpPostJson(urlStr, body.toString(), null, null);
            JSONObject j = new JSONObject(resp);
            JSONArray parts = j.getJSONArray("candidates").getJSONObject(0)
                    .getJSONObject("content").getJSONArray("parts");
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < parts.length(); i++) {
                String t = parts.getJSONObject(i).optString("text", "");
                if (!t.isEmpty()) sb.append(t);
            }
            return sb.toString().trim();
        }

        if ("anthropic".equals(providerKind)) {
            String urlStr = (baseUrl.isEmpty() ? "https://api.anthropic.com/v1" : baseUrl.replaceAll("/+$", "")) + "/messages";
            JSONObject body = new JSONObject();
            body.put("model", modelName.isEmpty() ? "claude-3-5-haiku-latest" : modelName);
            body.put("max_tokens", 300);
            body.put("system", SYSTEM_PROMPT);
            body.put("messages", new JSONArray().put(new JSONObject().put("role", "user").put("content", userText)));
            String resp = httpPostJson(urlStr, body.toString(), "x-api-key", apiKey, "anthropic-version", "2023-06-01");
            JSONObject j = new JSONObject(resp);
            JSONArray content = j.getJSONArray("content");
            return content.length() > 0 ? content.getJSONObject(0).optString("text", "").trim() : "";
        }

        // OpenAI-compatible (OpenAI, Groq, OpenRouter, DeepSeek, Mistral, Cerebras, GitHub, etc.)
        String root = baseUrl.isEmpty() ? "https://api.openai.com/v1" : baseUrl.replaceAll("/+$", "");
        String urlStr = root + "/chat/completions";
        JSONObject body = new JSONObject();
        body.put("model", modelName.isEmpty() ? "gpt-4o-mini" : modelName);
        body.put("temperature", 0.2);
        body.put("max_tokens", 300);
        JSONArray msgs = new JSONArray();
        msgs.put(new JSONObject().put("role", "system").put("content", SYSTEM_PROMPT));
        msgs.put(new JSONObject().put("role", "user").put("content", userText));
        body.put("messages", msgs);
        String resp = httpPostJson(urlStr, body.toString(), "Authorization", "Bearer " + apiKey);
        JSONObject j = new JSONObject(resp);
        return j.getJSONArray("choices").getJSONObject(0).getJSONObject("message").optString("content", "").trim();
    }

    private String httpPostJson(String urlStr, String jsonBody, String... headers) throws Exception {
        HttpURLConnection conn = (HttpURLConnection) new URL(urlStr).openConnection();
        conn.setRequestMethod("POST");
        conn.setConnectTimeout(10000);
        conn.setReadTimeout(15000);
        conn.setDoOutput(true);
        conn.setRequestProperty("Content-Type", "application/json");
        if (headers != null) {
            for (int i = 0; i + 1 < headers.length; i += 2) {
                if (headers[i] != null && headers[i + 1] != null) {
                    conn.setRequestProperty(headers[i], headers[i + 1]);
                }
            }
        }
        try (OutputStream os = conn.getOutputStream()) {
            os.write(jsonBody.getBytes(StandardCharsets.UTF_8));
        }
        int code = conn.getResponseCode();
        InputStream is = code >= 200 && code < 300 ? conn.getInputStream() : conn.getErrorStream();
        StringBuilder sb = new StringBuilder();
        if (is != null) {
            try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
                String line;
                while ((line = br.readLine()) != null) sb.append(line);
            }
        }
        if (code < 200 || code >= 300) {
            throw new RuntimeException("HTTP " + code);
        }
        return sb.toString();
    }

    private void dispatchAiResponse(String raw) {
        String cleaned = raw == null ? "" : raw.trim();
        int s = cleaned.indexOf('{');
        int e = cleaned.lastIndexOf('}');
        String reply = cleaned;
        if (s >= 0 && e > s) {
            try {
                JSONObject obj = new JSONObject(cleaned.substring(s, e + 1));
                String act = obj.optString("action", "reply").trim().toLowerCase(Locale.US);
                reply = obj.optString("reply", "Done.").trim();
                setStatus("Working…", true);
                switch (act) {
                    case "open_app": {
                        String app = obj.optString("app", "").trim();
                        if (!launchInstalledApp(app)) {
                            reply = "Could not find " + app + " on this phone.";
                        }
                        break;
                    }
                    case "open_url": {
                        String u = obj.optString("url", "").trim();
                        if (!u.startsWith("http://") && !u.startsWith("https://")) u = "https://" + u;
                        openUri(u);
                        break;
                    }
                    case "youtube_search": {
                        String q = obj.optString("query", "").trim();
                        openUri("https://www.youtube.com/results?search_query=" + URLEncoder.encode(q, "UTF-8"));
                        break;
                    }
                    case "google_search": {
                        String q = obj.optString("query", "").trim();
                        openUri("https://www.google.com/search?q=" + URLEncoder.encode(q, "UTF-8"));
                        break;
                    }
                    case "set_alarm": {
                        Intent ai = new Intent(AlarmClock.ACTION_SET_ALARM)
                                .putExtra(AlarmClock.EXTRA_HOUR, obj.optInt("hour", 7))
                                .putExtra(AlarmClock.EXTRA_MINUTES, obj.optInt("minute", 0))
                                .putExtra(AlarmClock.EXTRA_MESSAGE, obj.optString("label", "FULATO Alarm"))
                                .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
                                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(ai);
                        break;
                    }
                    case "set_timer": {
                        Intent ti = new Intent(AlarmClock.ACTION_SET_TIMER)
                                .putExtra(AlarmClock.EXTRA_LENGTH, Math.max(1, obj.optInt("seconds", 60)))
                                .putExtra(AlarmClock.EXTRA_MESSAGE, obj.optString("label", "FULATO Timer"))
                                .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
                                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(ti);
                        break;
                    }
                    case "volume":
                        adjustVolume(obj.optString("direction", "up"));
                        break;
                    case "flashlight":
                        setFlashlight(obj.optBoolean("on", true));
                        break;
                    case "open_settings":
                        openSettingsSection(obj.optString("section", "home"));
                        break;
                    case "call_dial": {
                        String num = obj.optString("number", "").replaceAll("[^0-9+#*]", "");
                        if (!num.isEmpty()) {
                            Intent di = new Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + num))
                                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(di);
                        }
                        break;
                    }
                    case "share_text": {
                        String txt = obj.optString("text", "").trim();
                        if (!txt.isEmpty()) {
                            Intent si = new Intent(Intent.ACTION_SEND);
                            si.setType("text/plain");
                            si.putExtra(Intent.EXTRA_TEXT, txt);
                            Intent ch = Intent.createChooser(si, "Share with FULATO")
                                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(ch);
                        }
                        break;
                    }
                    default:
                        break;
                }
            } catch (Exception ignored) {}
        }
        busy = false;
        speak(reply);
    }

    private boolean launchInstalledApp(String query) {
        String q = query == null ? "" : query.trim().toLowerCase(Locale.US);
        if (q.isEmpty()) return false;
        PackageManager pm = getPackageManager();
        Intent main = new Intent(Intent.ACTION_MAIN, null);
        main.addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> apps = pm.queryIntentActivities(main, 0);
        String bestPkg = null;
        int bestScore = 999;
        for (ResolveInfo ri : apps) {
            CharSequence cs = ri.loadLabel(pm);
            String label = cs == null ? "" : cs.toString().trim().toLowerCase(Locale.US);
            String pkg = ri.activityInfo != null ? ri.activityInfo.packageName : "";
            if (label.equals(q)) {
                bestPkg = pkg;
                bestScore = 0;
                break;
            } else if (label.startsWith(q) && bestScore > 1) {
                bestPkg = pkg;
                bestScore = 1;
            } else if (label.contains(q) && bestScore > 2) {
                bestPkg = pkg;
                bestScore = 2;
            }
        }
        if (bestPkg != null) {
            Intent launch = pm.getLaunchIntentForPackage(bestPkg);
            if (launch != null) {
                launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(launch);
                return true;
            }
        }
        return false;
    }

    private void openUri(String url) {
        try {
            Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception ignored) {}
    }

    private void adjustVolume(String dir) {
        AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
        if (am == null) return;
        String d = dir == null ? "" : dir.toLowerCase(Locale.US);
        if ("up".equals(d)) {
            am.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_RAISE, AudioManager.FLAG_SHOW_UI);
        } else if ("down".equals(d)) {
            am.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_LOWER, AudioManager.FLAG_SHOW_UI);
        } else if ("mute".equals(d) && Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            am.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_TOGGLE_MUTE, AudioManager.FLAG_SHOW_UI);
        }
    }

    private void setFlashlight(boolean on) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M) return;
        try {
            CameraManager cm = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
            if (cm == null) return;
            for (String id : cm.getCameraIdList()) {
                Boolean hasFlash = cm.getCameraCharacteristics(id).get(CameraCharacteristics.FLASH_INFO_AVAILABLE);
                if (Boolean.TRUE.equals(hasFlash)) {
                    cm.setTorchMode(id, on);
                    return;
                }
            }
        } catch (Exception ignored) {}
    }

    private void openSettingsSection(String section) {
        String s = section == null ? "home" : section.toLowerCase(Locale.US);
        String action = Settings.ACTION_SETTINGS;
        if ("wifi".equals(s)) action = Settings.ACTION_WIFI_SETTINGS;
        else if ("bluetooth".equals(s)) action = Settings.ACTION_BLUETOOTH_SETTINGS;
        else if ("display".equals(s)) action = Settings.ACTION_DISPLAY_SETTINGS;
        else if ("sound".equals(s)) action = Settings.ACTION_SOUND_SETTINGS;
        else if ("battery".equals(s)) action = Settings.ACTION_BATTERY_SAVER_SETTINGS;
        try {
            startActivity(new Intent(action).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } catch (Exception ignored) {}
    }

    @Override
    public void onDestroy() {
        destroyed = true;
        isRunning = false;
        mainHandler.removeCallbacksAndMessages(null);
        try {
            if (speechRecognizer != null) {
                speechRecognizer.cancel();
                speechRecognizer.destroy();
                speechRecognizer = null;
            }
        } catch (Exception ignored) {}
        try {
            if (tts != null) {
                tts.stop();
                tts.shutdown();
                tts = null;
            }
        } catch (Exception ignored) {}
        try {
            if (windowManager != null && rootLayout != null) {
                windowManager.removeView(rootLayout);
                rootLayout = null;
            }
        } catch (Exception ignored) {}
        executor.shutdownNow();
        super.onDestroy();
    }

    /** Crisp vector 5-petal living FULATO Flower orb rendered on Android Canvas. */
    private static class FlowerOrbView extends View {
        private final Paint auraPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint petalPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint centerPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint eyePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint smilePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final ValueAnimator anim;
        private float phase = 0f;
        private float audioLevel = 0f;
        private boolean active = false;

        FlowerOrbView(Context ctx) {
            super(ctx);
            centerPaint.setColor(Color.WHITE);
            eyePaint.setColor(Color.parseColor("#1E293B"));
            smilePaint.setColor(Color.parseColor("#1E293B"));
            smilePaint.setStyle(Paint.Style.STROKE);
            smilePaint.setStrokeCap(Paint.Cap.ROUND);
            smilePaint.setStrokeWidth(3.2f);

            anim = ValueAnimator.ofFloat(0f, 1f);
            anim.setDuration(3200);
            anim.setRepeatCount(ValueAnimator.INFINITE);
            anim.setInterpolator(new LinearInterpolator());
            anim.addUpdateListener(a -> {
                phase = (float) a.getAnimatedValue();
                invalidate();
            });
            anim.start();
        }

        void setAudioLevel(float lv) {
            audioLevel = lv;
            postInvalidate();
        }

        void setActive(boolean on) {
            active = on;
            postInvalidate();
        }

        @Override
        protected void onDetachedFromWindow() {
            anim.cancel();
            super.onDetachedFromWindow();
        }

        @Override
        protected void onDraw(Canvas c) {
            float w = getWidth();
            float h = getHeight();
            float cx = w * 0.5f;
            float cy = h * 0.5f;
            float baseR = Math.min(w, h) * 0.42f;
            float pulse = (float) Math.sin(phase * Math.PI * 2.0) * 0.05f;
            float auraR = baseR * (1.12f + (active ? 0.14f : 0.04f) + audioLevel * 0.2f + pulse);

            auraPaint.setColor(active ? Color.argb(95, 56, 189, 248) : Color.argb(65, 45, 212, 191));
            c.drawCircle(cx, cy, auraR, auraPaint);

            c.save();
            float sway = (float) Math.sin(phase * Math.PI * 2.0) * (active ? 8f : 3f);
            c.rotate(sway, cx, cy);

            int[] colors = {
                    Color.parseColor("#2DD4BF"),
                    Color.parseColor("#38BDF8"),
                    Color.parseColor("#3B82F6"),
                    Color.parseColor("#6366F1"),
                    Color.parseColor("#8B5CF6")
            };
            float petalDist = baseR * 0.48f;
            float petalR = baseR * 0.40f;
            for (int i = 0; i < 5; i++) {
                double ang = Math.toRadians(-90.0 + i * 72.0);
                float px = cx + (float) (Math.cos(ang) * petalDist);
                float py = cy + (float) (Math.sin(ang) * petalDist);
                petalPaint.setShader(new LinearGradient(
                        px - petalR, py - petalR, px + petalR, py + petalR,
                        colors[i], colors[(i + 1) % 5], Shader.TileMode.CLAMP
                ));
                c.drawCircle(px, py, petalR, petalPaint);
            }

            float faceR = baseR * 0.38f;
            c.drawCircle(cx, cy, faceR, centerPaint);

            // Blink every ~3s
            boolean blinking = phase > 0.94f;
            float eyeY = cy - faceR * 0.12f;
            float eyeDx = faceR * 0.30f;
            float eyeR = faceR * 0.13f;
            if (blinking) {
                c.drawLine(cx - eyeDx - eyeR, eyeY, cx - eyeDx + eyeR, eyeY, smilePaint);
                c.drawLine(cx + eyeDx - eyeR, eyeY, cx + eyeDx + eyeR, eyeY, smilePaint);
            } else {
                c.drawCircle(cx - eyeDx, eyeY, eyeR, eyePaint);
                c.drawCircle(cx + eyeDx, eyeY, eyeR, eyePaint);
            }

            Path smile = new Path();
            RectF arc = new RectF(cx - faceR * 0.32f, cy - faceR * 0.08f, cx + faceR * 0.32f, cy + faceR * 0.42f);
            smile.addArc(arc, 20f, 140f);
            c.drawPath(smile, smilePaint);
            c.restore();
        }
    }
}
