package io.github.offlineassistant.app;

import android.animation.ValueAnimator;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.RectF;
import android.graphics.drawable.GradientDrawable;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioRecord;
import android.media.AudioTrack;
import android.media.MediaRecorder;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.AlarmClock;
import android.provider.CalendarContract;
import android.provider.MediaStore;
import android.provider.Settings;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.util.Base64;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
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
import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Pattern;

/**
 * Always-on-top system-wide FULATO Floating Flower Pilot for Android.
 * Uses silent AudioRecord + adaptive RMS VAD (zero continuous tick/beep sounds),
 * plays a single soft chime on start and stop only, sends audio directly to
 * Gemini or Groq/OpenAI Whisper for accurate multilingual recognition, and
 * renders the crisp halo-free 5-petal FULATO Flower mark.
 */
public class PilotOverlayService extends Service {
    public static volatile boolean isRunning = false;

    public static final String ACTION_STOP = "io.github.offlineassistant.app.PILOT_STOP";
    private static final String CHANNEL_ID = "fulato_pilot_overlay";
    private static final int NOTIF_ID = 4209;

    // Audio capture & VAD parameters (16 kHz mono 16-bit PCM, 20 ms frames)
    private static final int SAMPLE_RATE = 16000;
    private static final int FRAME_SAMPLES = 320; // 20 ms
    private static final int FRAME_BYTES = FRAME_SAMPLES * 2;
    private static final int PRE_ROLL_FRAMES = 15; // 300 ms
    private static final int SPEECH_START_FRAMES = 4; // 80 ms
    private static final int SPEECH_END_SILENCE_FRAMES = 45; // 900 ms
    private static final int MIN_VOICED_FRAMES = 16; // 320 ms
    private static final int MAX_SPEECH_FRAMES = 600; // 12 s
    private static final int CALIBRATION_FRAMES = 15; // 300 ms

    private static final Map<String, String> APP_ALIASES = new HashMap<>();
    static {
        APP_ALIASES.put("টেলিগ্রাম", "telegram");
        APP_ALIASES.put("হোয়াটসঅ্যাপ", "whatsapp");
        APP_ALIASES.put("হোয়াটসঅ্যাপ", "whatsapp");
        APP_ALIASES.put("ওয়াটসঅ্যাপ", "whatsapp");
        APP_ALIASES.put("ওয়াটসঅ্যাপ", "whatsapp");
        APP_ALIASES.put("wa", "whatsapp");
        APP_ALIASES.put("ইউটিউব", "youtube");
        APP_ALIASES.put("yt", "youtube");
        APP_ALIASES.put("ক্রোম", "chrome");
        APP_ALIASES.put("গুগল ক্রোম", "chrome");
        APP_ALIASES.put("ফেসবুক", "facebook");
        APP_ALIASES.put("fb", "facebook");
        APP_ALIASES.put("ইনস্টাগ্রাম", "instagram");
        APP_ALIASES.put("insta", "instagram");
        APP_ALIASES.put("ক্যামেরা", "camera");
        APP_ALIASES.put("গ্যালারি", "gallery");
        APP_ALIASES.put("ফটো", "photos");
        APP_ALIASES.put("ফটোস", "photos");
        APP_ALIASES.put("ক্যালকুলেটর", "calculator");
        APP_ALIASES.put("সেটিংস", "settings");
        APP_ALIASES.put("ম্যাপস", "maps");
        APP_ALIASES.put("গুগল ম্যাপস", "maps");
        APP_ALIASES.put("মেসেজ", "messages");
        APP_ALIASES.put("এসএমএস", "messages");
        APP_ALIASES.put("ফোন", "phone");
        APP_ALIASES.put("ডায়ালার", "phone");
        APP_ALIASES.put("ডায়ালার", "phone");
        APP_ALIASES.put("প্লে স্টোর", "play store");
        APP_ALIASES.put("জিমেইল", "gmail");
        APP_ALIASES.put("ইমেইল", "gmail");
        APP_ALIASES.put("ম্যাপ", "maps");
    }

    private WindowManager windowManager;
    private WindowManager.LayoutParams overlayParams;
    private LinearLayout rootLayout;
    private FlowerOrbView flowerView;
    private TextView statusText;
    private View dotView;

    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final ExecutorService executor = Executors.newSingleThreadExecutor();

    private Thread audioThread;
    private volatile AudioRecord activeRecorder;
    private volatile boolean forceSendSpeech = false;
    private volatile boolean startChimePlayed = false;
    private volatile boolean stopChimePlayed = false;

    private SpeechRecognizer speechRecognizer;
    private TextToSpeech tts;
    private volatile boolean ttsReady = false;
    private volatile boolean speaking = false;
    private volatile boolean busy = false;
    private volatile boolean inSpeech = false;
    private volatile boolean destroyed = false;

    // Kept strictly in memory — never logged or persisted to disk.
    private volatile String providerKind = "";
    private volatile String apiKey = "";
    private volatile String baseUrl = "";
    private volatile String modelName = "";
    private volatile String wakeName = "";
    private final ArrayDeque<String> recentTurns = new ArrayDeque<>(8);

    private synchronized void rememberTurn(String userText, String assistantReply) {
        String u = userText == null ? "" : userText.trim();
        String a = assistantReply == null ? "" : assistantReply.trim();
        if (u.isEmpty() && a.isEmpty()) return;
        if (!u.isEmpty()) recentTurns.addLast("User: " + (u.length() > 120 ? u.substring(0, 120) : u));
        if (!a.isEmpty()) recentTurns.addLast("Assistant: " + (a.length() > 140 ? a.substring(0, 140) : a));
        while (recentTurns.size() > 8) recentTurns.pollFirst();
    }

    private synchronized String systemPromptWithContext() {
        if (recentTurns.isEmpty()) return SYSTEM_PROMPT;
        StringBuilder sb = new StringBuilder(SYSTEM_PROMPT);
        sb.append("\nRecent conversation context (use this to resolve follow-ups like 'send it', 'open that', 'try again'):\n");
        for (String line : recentTurns) {
            sb.append("- ").append(line).append('\n');
        }
        return sb.toString();
    }

    private static final String SYSTEM_PROMPT =
            "You are FULATO Mobile Pilot running on an Android phone. " +
            "Reply ONLY with a single compact JSON object (no markdown fences): " +
            "{\"action\":\"...\",\"reply\":\"<1 concise natural spoken sentence in the user's exact language>\", ...}. " +
            "FIRST-TRY COMPREHENSION: Understand accented speech, casual phrasing, phonetic spellings, and mixed-language code-switching across ALL languages on the very first try. Infer clear intent and act immediately instead of asking the user to repeat. " +
            "Supported actions: " +
            "open_app (app), " +
            "open_url (url), " +
            "youtube_search (query), " +
            "google_search (query), " +
            "maps_search (query), " +
            "maps_navigate (destination), " +
            "whatsapp_send (phone, message), " +
            "sms_send (phone, message), " +
            "email_send (to, subject, body), " +
            "call_dial (number), " +
            "open_camera (mode: photo|video), " +
            "set_alarm (hour, minute, label), " +
            "set_timer (seconds, label), " +
            "add_calendar_event (title, description), " +
            "volume (direction: up|down|mute|max), " +
            "media_control (command: play_pause|next|previous), " +
            "flashlight (on: true|false), " +
            "open_settings (section: wifi|bluetooth|display|sound|battery|location|airplane|apps|home), " +
            "copy_text (text), " +
            "share_text (text), " +
            "tell_time, " +
            "tell_battery, " +
            "reply (general Q&A), " +
            "ignore (when audio is silence, noise, unintelligible, or missing wake word). " +
            "ALWAYS match the user's spoken language (Bengali->Bengali, English->English, Hindi->Hindi, Arabic->Arabic, etc.) in reply. " +
            "Do NOT ask repetitive questions like 'What would you like to do next?'. Only give a brief suggestion if something fails.";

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
        if (!startChimePlayed) {
            startChimePlayed = true;
            playChime(true);
        }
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
        if (supportsDirectAudio()) {
            setIdleStatus();
            startAudioLoop();
        } else {
            setStatus("Tap to speak", false);
        }
        return START_NOT_STICKY;
    }

    private boolean isGeminiProvider() {
        return "gemini".equals(providerKind) || baseUrl.contains("generativelanguage.googleapis.com");
    }

    private boolean isGroqProvider() {
        return "groq".equals(providerKind) || baseUrl.contains("api.groq.com");
    }

    private boolean isOpenAiProvider() {
        return "openai".equals(providerKind) || baseUrl.contains("api.openai.com");
    }

    private boolean supportsDirectAudio() {
        return !apiKey.isEmpty() && (isGeminiProvider() || isGroqProvider() || isOpenAiProvider());
    }

    private void initNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(
                    CHANNEL_ID,
                    "FULATO Pilot",
                    NotificationManager.IMPORTANCE_LOW
            );
            ch.setDescription("Floating voice assistant overlay");
            ch.setSound(null, null);
            ch.enableVibration(false);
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
                .setSilent(true)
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
        rootLayout.setBackgroundColor(Color.TRANSPARENT);
        rootLayout.setPadding(dp(2), dp(2), dp(2), dp(2));

        flowerView = new FlowerOrbView(this);
        LinearLayout.LayoutParams orbLp = new LinearLayout.LayoutParams(dp(66), dp(66));
        rootLayout.addView(flowerView, orbLp);

        // Sleek minimal status pill + X close button
        LinearLayout pill = new LinearLayout(this);
        pill.setOrientation(LinearLayout.HORIZONTAL);
        pill.setGravity(Gravity.CENTER_VERTICAL);
        pill.setPadding(dp(10), dp(4), dp(6), dp(4));
        GradientDrawable pillBg = new GradientDrawable();
        pillBg.setColor(Color.argb(232, 15, 23, 42));
        pillBg.setCornerRadius(dp(999));
        pillBg.setStroke(dp(1), Color.argb(42, 255, 255, 255));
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
        closeBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
        closeBtn.setGravity(Gravity.CENTER);
        GradientDrawable xBg = new GradientDrawable();
        xBg.setShape(GradientDrawable.OVAL);
        xBg.setColor(Color.argb(28, 255, 255, 255));
        closeBtn.setBackground(xBg);
        LinearLayout.LayoutParams xLp = new LinearLayout.LayoutParams(dp(20), dp(20));
        xLp.leftMargin = dp(7);
        closeBtn.setOnClickListener(v -> stopSelf());
        pill.addView(closeBtn, xLp);

        LinearLayout.LayoutParams pillLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
        );
        pillLp.topMargin = dp(2);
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
        overlayParams.y = dp(40);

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

    /** Synthesizes a single soft 2-tone sine chime (start = rising, stop = falling). */
    private void playChime(boolean starting) {
        Thread t = new Thread(() -> {
            AudioTrack track = null;
            try {
                double f1 = starting ? 523.25 : 659.25; // C5 or E5
                double f2 = starting ? 783.99 : 440.00; // G5 or A4
                int d1Ms = starting ? 80 : 75;
                int d2Ms = starting ? 110 : 105;
                int gapMs = 15;
                int totalSamples = (SAMPLE_RATE * (d1Ms + gapMs + d2Ms)) / 1000;
                short[] pcm = new short[totalSamples];

                int n1 = (SAMPLE_RATE * d1Ms) / 1000;
                int g = (SAMPLE_RATE * gapMs) / 1000;
                int n2 = totalSamples - n1 - g;
                double amp = 0.22 * Short.MAX_VALUE;

                fillTone(pcm, 0, n1, f1, amp);
                fillTone(pcm, n1 + g, n2, f2, amp);

                AudioAttributes attrs = new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ASSISTANCE_SONIFICATION)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                        .build();
                AudioFormat fmt = new AudioFormat.Builder()
                        .setSampleRate(SAMPLE_RATE)
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                        .build();
                track = new AudioTrack(
                        attrs,
                        fmt,
                        pcm.length * 2,
                        AudioTrack.MODE_STATIC,
                        AudioManager.AUDIO_SESSION_ID_GENERATE
                );
                track.write(pcm, 0, pcm.length);
                track.play();
                Thread.sleep(d1Ms + gapMs + d2Ms + 60L);
            } catch (Exception ignored) {
            } finally {
                if (track != null) {
                    try { track.stop(); } catch (Exception ignored) {}
                    try { track.release(); } catch (Exception ignored) {}
                }
            }
        }, starting ? "pilot-chime-on" : "pilot-chime-off");
        t.setDaemon(true);
        t.start();
    }

    private static void fillTone(short[] buf, int offset, int count, double freq, double amp) {
        if (count <= 0) return;
        int fadeSamples = Math.min(count / 3, (SAMPLE_RATE * 16) / 1000);
        for (int i = 0; i < count; i++) {
            double env = 1.0;
            if (fadeSamples > 0) {
                if (i < fadeSamples) {
                    env = (double) i / fadeSamples;
                } else if (i >= count - fadeSamples) {
                    env = (double) (count - 1 - i) / fadeSamples;
                }
            }
            // Smooth cosine fade envelope to avoid clicks
            double smoothEnv = 0.5 - 0.5 * Math.cos(Math.PI * env);
            double sample = Math.sin(2.0 * Math.PI * freq * i / SAMPLE_RATE) * amp * smoothEnv;
            buf[offset + i] = (short) Math.max(Short.MIN_VALUE, Math.min(Short.MAX_VALUE, Math.round(sample)));
        }
    }

    private void onOrbTap() {
        if (speaking) {
            try {
                if (tts != null) tts.stop();
            } catch (Exception ignored) {}
            speaking = false;
            setIdleStatus();
            return;
        }
        if (inSpeech && supportsDirectAudio()) {
            forceSendSpeech = true;
            return;
        }
        if (!busy) {
            if (supportsDirectAudio()) {
                setIdleStatus();
                startAudioLoop();
            } else {
                startSingleSpeechRecognizerTurn();
            }
        }
    }

    private void setIdleStatus() {
        if (!supportsDirectAudio()) {
            setStatus("Tap to speak", false);
        } else {
            setStatus(wakeName.isEmpty() ? "Listening" : "Say \"" + wakeName + "\"", false);
        }
    }

    private void showBriefError(String label) {
        setStatus(label, false);
        mainHandler.postDelayed(() -> {
            if (!destroyed && !busy && !speaking && !inSpeech) {
                setIdleStatus();
            }
        }, 1800L);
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
                        setIdleStatus();
                    }

                    @Override
                    public void onError(String utteranceId) {
                        speaking = false;
                        setIdleStatus();
                    }
                });
            }
        });
    }

    private void speak(String text) {
        String msg = text == null ? "" : text.trim();
        if (msg.isEmpty() || destroyed) {
            speaking = false;
            setIdleStatus();
            return;
        }
        if (!ttsReady || tts == null) {
            speaking = false;
            setIdleStatus();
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
                } else if (Pattern.compile("[\\u4E00-\\u9FFF]").matcher(msg).find()) {
                    loc = Locale.SIMPLIFIED_CHINESE;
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
                setIdleStatus();
            }
        });
    }

    private synchronized void startAudioLoop() {
        if (destroyed || (audioThread != null && audioThread.isAlive())) return;
        audioThread = new Thread(this::runAudioCaptureLoop, "fulato-pilot-vad");
        audioThread.setDaemon(true);
        audioThread.start();
    }

    private AudioRecord createRecorder() {
        int minBuf = AudioRecord.getMinBufferSize(
                SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        int bufSize = Math.max(minBuf, FRAME_BYTES * 8);
        int[] sources = { MediaRecorder.AudioSource.VOICE_RECOGNITION, MediaRecorder.AudioSource.MIC };
        for (int src : sources) {
            try {
                AudioRecord rec = new AudioRecord(
                        src,
                        SAMPLE_RATE,
                        AudioFormat.CHANNEL_IN_MONO,
                        AudioFormat.ENCODING_PCM_16BIT,
                        bufSize
                );
                if (rec.getState() == AudioRecord.STATE_INITIALIZED) {
                    return rec;
                }
                rec.release();
            } catch (SecurityException se) {
                return null;
            } catch (Exception ignored) {}
        }
        return null;
    }

    private void runAudioCaptureLoop() {
        AudioRecord rec = createRecorder();
        if (rec == null) {
            setStatus("Tap to speak", false);
            return;
        }
        activeRecorder = rec;
        try {
            rec.startRecording();
        } catch (Exception e) {
            try { rec.release(); } catch (Exception ignored) {}
            activeRecorder = null;
            setStatus("Tap to speak", false);
            return;
        }

        short[] frame = new short[FRAME_SAMPLES];
        byte[] frameBytes = new byte[FRAME_BYTES];
        ArrayDeque<byte[]> preRoll = new ArrayDeque<>(PRE_ROLL_FRAMES + 1);
        ByteArrayOutputStream speechBuf = new ByteArrayOutputStream();

        double noiseFloor = 260.0;
        double calibSum = 0.0;
        int calibCount = 0;

        boolean capturing = false;
        int aboveCount = 0;
        int silenceCount = 0;
        int totalFrames = 0;
        int voicedFrames = 0;

        try {
            while (!destroyed) {
                if (speaking || busy) {
                    if (capturing) {
                        capturing = false;
                        inSpeech = false;
                        forceSendSpeech = false;
                        speechBuf.reset();
                        aboveCount = 0;
                        silenceCount = 0;
                        totalFrames = 0;
                        voicedFrames = 0;
                        preRoll.clear();
                    }
                    if (flowerView != null) flowerView.setAudioLevel(0f);
                    try { Thread.sleep(40); } catch (InterruptedException ignored) { break; }
                    continue;
                }

                int read = rec.read(frame, 0, FRAME_SAMPLES);
                if (read <= 0) {
                    try { Thread.sleep(20); } catch (InterruptedException ignored) { break; }
                    continue;
                }

                double sumSq = 0.0;
                for (int i = 0; i < read; i++) {
                    double s = frame[i];
                    sumSq += s * s;
                }
                double rms = Math.sqrt(sumSq / read);

                // Smooth visual audio level for crisp breathing orb animation
                float normLevel = (float) Math.max(0.0, Math.min(1.0, (rms - noiseFloor * 0.8) / 2600.0));
                if (flowerView != null) {
                    flowerView.setAudioLevel(capturing ? Math.max(0.12f, normLevel) : normLevel * 0.35f);
                }

                // Pack shorts into little-endian bytes
                int byteLen = read * 2;
                for (int i = 0; i < read; i++) {
                    short s = frame[i];
                    frameBytes[i * 2] = (byte) (s & 0xFF);
                    frameBytes[i * 2 + 1] = (byte) ((s >> 8) & 0xFF);
                }

                if (calibCount < CALIBRATION_FRAMES) {
                    calibSum += rms;
                    calibCount++;
                    if (calibCount == CALIBRATION_FRAMES) {
                        noiseFloor = Math.max(120.0, Math.min(1100.0, calibSum / CALIBRATION_FRAMES));
                    }
                    continue;
                }

                double startThresh = Math.max(noiseFloor * 1.85, 220.0);
                double endThresh = Math.max(noiseFloor * 1.30, 150.0);

                if (!capturing) {
                    if (preRoll.size() >= PRE_ROLL_FRAMES) {
                        preRoll.pollFirst();
                    }
                    byte[] copy = new byte[byteLen];
                    System.arraycopy(frameBytes, 0, copy, 0, byteLen);
                    preRoll.addLast(copy);

                    if (rms > startThresh) {
                        aboveCount++;
                        if (aboveCount >= SPEECH_START_FRAMES) {
                            capturing = true;
                            inSpeech = true;
                            forceSendSpeech = false;
                            silenceCount = 0;
                            totalFrames = 0;
                            voicedFrames = aboveCount;
                            speechBuf.reset();
                            for (byte[] chunk : preRoll) {
                                speechBuf.write(chunk, 0, chunk.length);
                                totalFrames++;
                            }
                            preRoll.clear();
                            setStatus("Hearing…", true);
                        }
                    } else {
                        aboveCount = 0;
                        noiseFloor = Math.max(120.0, Math.min(1100.0, noiseFloor * 0.985 + rms * 0.015));
                    }
                } else {
                    speechBuf.write(frameBytes, 0, byteLen);
                    totalFrames++;
                    if (rms > endThresh) {
                        silenceCount = 0;
                        voicedFrames++;
                    } else {
                        silenceCount++;
                    }

                    boolean endReached = forceSendSpeech
                            || silenceCount >= SPEECH_END_SILENCE_FRAMES
                            || totalFrames >= MAX_SPEECH_FRAMES;
                    if (endReached) {
                        byte[] pcm = speechBuf.toByteArray();
                        int capturedVoiced = voicedFrames;
                        capturing = false;
                        inSpeech = false;
                        forceSendSpeech = false;
                        speechBuf.reset();
                        aboveCount = 0;
                        silenceCount = 0;
                        totalFrames = 0;
                        voicedFrames = 0;
                        preRoll.clear();
                        if (flowerView != null) flowerView.setAudioLevel(0f);

                        if (capturedVoiced >= MIN_VOICED_FRAMES && pcm.length > FRAME_BYTES * 8) {
                            byte[] wav = pcmToWav(pcm, SAMPLE_RATE);
                            handleCapturedAudio(wav);
                        } else {
                            setIdleStatus();
                        }
                    }
                }
            }
        } finally {
            inSpeech = false;
            try { rec.stop(); } catch (Exception ignored) {}
            try { rec.release(); } catch (Exception ignored) {}
            activeRecorder = null;
        }
    }

    private static byte[] pcmToWav(byte[] pcm, int sampleRate) {
        // Gentle peak normalization so soft/quiet phone speech is heard clearly on the first try
        byte[] norm = pcm;
        int maxAbs = 0;
        for (int i = 0; i + 1 < pcm.length; i += 2) {
            int s = (short) ((pcm[i] & 0xFF) | (pcm[i + 1] << 8));
            int a = s < 0 ? -s : s;
            if (a > maxAbs) maxAbs = a;
        }
        if (maxAbs > 180 && maxAbs < 18000) {
            double gain = Math.min(3.0, 21000.0 / maxAbs);
            if (gain > 1.15) {
                norm = new byte[pcm.length];
                for (int i = 0; i + 1 < pcm.length; i += 2) {
                    int s = (short) ((pcm[i] & 0xFF) | (pcm[i + 1] << 8));
                    int v = (int) Math.round(s * gain);
                    if (v > Short.MAX_VALUE) v = Short.MAX_VALUE;
                    else if (v < Short.MIN_VALUE) v = Short.MIN_VALUE;
                    norm[i] = (byte) (v & 0xFF);
                    norm[i + 1] = (byte) ((v >> 8) & 0xFF);
                }
            }
        }
        int channels = 1;
        int bitsPerSample = 16;
        int byteRate = sampleRate * channels * bitsPerSample / 8;
        int blockAlign = channels * bitsPerSample / 8;
        int totalDataLen = norm.length + 36;
        ByteBuffer buf = ByteBuffer.allocate(44 + norm.length).order(ByteOrder.LITTLE_ENDIAN);
        buf.put("RIFF".getBytes(StandardCharsets.US_ASCII));
        buf.putInt(totalDataLen);
        buf.put("WAVE".getBytes(StandardCharsets.US_ASCII));
        buf.put("fmt ".getBytes(StandardCharsets.US_ASCII));
        buf.putInt(16); // PCM chunk size
        buf.putShort((short) 1); // PCM format
        buf.putShort((short) channels);
        buf.putInt(sampleRate);
        buf.putInt(byteRate);
        buf.putShort((short) blockAlign);
        buf.putShort((short) bitsPerSample);
        buf.put("data".getBytes(StandardCharsets.US_ASCII));
        buf.putInt(norm.length);
        buf.put(norm);
        return buf.array();
    }

    private void handleCapturedAudio(byte[] wav) {
        if (destroyed || busy) return;
        if (apiKey.isEmpty()) {
            setIdleStatus();
            return;
        }
        busy = true;
        setStatus("Thinking…", true);
        executor.execute(() -> {
            int maxAttempts = 2;
            for (int attempt = 0; attempt < maxAttempts; attempt++) {
                try {
                    if (isGeminiProvider()) {
                        String rawReply = callGeminiAudio(wav);
                        dispatchAiResponse(rawReply);
                        return;
                    } else if (isGroqProvider() || isOpenAiProvider()) {
                        String transcript = transcribeWhisper(wav);
                        String clean = transcript == null ? "" : transcript.trim();
                        if (clean.length() < 2) {
                            busy = false;
                            setIdleStatus();
                            return;
                        }
                        processSpokenText(clean);
                        return;
                    } else {
                        busy = false;
                        setIdleStatus();
                        return;
                    }
                } catch (HttpStatusException hse) {
                    boolean transientCode = (hse.code == 429 || hse.code == 500 || hse.code == 502 || hse.code == 503 || hse.code == 504);
                    if (transientCode && attempt == 0 && !destroyed) {
                        try { Thread.sleep(550L); } catch (InterruptedException ignored) {}
                        continue;
                    }
                    busy = false;
                    if (hse.code == 401 || hse.code == 403) {
                        showBriefError("Invalid API key");
                    } else if (hse.code == 429) {
                        showBriefError("Rate limited");
                    } else {
                        showBriefError("API error " + hse.code);
                    }
                    return;
                } catch (Exception e) {
                    if (attempt == 0 && !destroyed) {
                        try { Thread.sleep(550L); } catch (InterruptedException ignored) {}
                        continue;
                    }
                    busy = false;
                    showBriefError("Connection error");
                    return;
                }
            }
        });
    }

    /** Single tap-triggered SpeechRecognizer fallback only for providers without direct audio APIs. */
    private void startSingleSpeechRecognizerTurn() {
        if (destroyed || speaking || busy) return;
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            speak("Speech recognition is not available on this phone.");
            return;
        }
        mainHandler.post(() -> {
            try {
                if (speechRecognizer != null) {
                    try { speechRecognizer.destroy(); } catch (Exception ignored) {}
                }
                speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this);
                speechRecognizer.setRecognitionListener(new RecognitionListener() {
                    @Override public void onReadyForSpeech(Bundle params) { setStatus("Listening", true); }
                    @Override public void onBeginningOfSpeech() { setStatus("Hearing…", true); }
                    @Override public void onRmsChanged(float rmsdB) {
                        if (flowerView != null) {
                            flowerView.setAudioLevel(Math.max(0f, Math.min(1f, (rmsdB + 2f) / 12f)));
                        }
                    }
                    @Override public void onBufferReceived(byte[] buffer) {}
                    @Override public void onEndOfSpeech() { setStatus("Thinking…", true); }
                    @Override public void onError(int error) {
                        if (flowerView != null) flowerView.setAudioLevel(0f);
                        setIdleStatus();
                    }
                    @Override public void onResults(Bundle results) {
                        if (flowerView != null) flowerView.setAudioLevel(0f);
                        ArrayList<String> list = results != null
                                ? results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                                : null;
                        String spoken = (list != null && !list.isEmpty()) ? list.get(0).trim() : "";
                        if (spoken.isEmpty()) {
                            setIdleStatus();
                            return;
                        }
                        busy = true;
                        setStatus("Thinking…", true);
                        executor.execute(() -> processSpokenText(spoken));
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
                setIdleStatus();
            }
        });
    }

    private void processSpokenText(String raw) {
        String text = raw == null ? "" : raw.trim();
        String low = text.toLowerCase(Locale.US);

        if (low.equals("stop") || low.equals("cancel") || low.equals("close pilot") || text.equals("থামো")) {
            busy = false;
            mainHandler.post(this::stopSelf);
            return;
        }
        if (!wakeName.isEmpty()) {
            String wl = wakeName.toLowerCase(Locale.US);
            if (!low.contains(wl)) {
                busy = false;
                setIdleStatus();
                return;
            }
            text = text.replaceAll("(?i)" + Pattern.quote(wakeName), "").trim();
            if (text.isEmpty()) {
                busy = false;
                speak("Yes, I am listening.");
                return;
            }
            low = text.toLowerCase(Locale.US);
        }

        if (tryInstantPhoneAction(text, low)) {
            busy = false;
            return;
        }

        if (apiKey.isEmpty()) {
            busy = false;
            speak("Please add an API key in FULATO Settings to use voice AI.");
            return;
        }

        try {
            String rawReply = callTextAiApi(text);
            rememberTurn(text, "");
            dispatchAiResponse(rawReply);
        } catch (HttpStatusException hse) {
            busy = false;
            if (hse.code == 401 || hse.code == 403) {
                showBriefError("Invalid API key");
            } else if (hse.code == 429) {
                showBriefError("Rate limited");
            } else {
                showBriefError("API error " + hse.code);
            }
        } catch (Exception e) {
            busy = false;
            showBriefError("Connection error");
        }
    }

    private String callGeminiAudio(byte[] wav) throws Exception {
        String b64 = Base64.encodeToString(wav, Base64.NO_WRAP);
        String wakeRule = wakeName.isEmpty()
                ? "If the audio is just silence, background noise, TV/music, or unintelligible, return {\"action\":\"ignore\"}."
                : "The user's wake word is \"" + wakeName + "\". Only act if the speaker addresses \"" + wakeName
                        + "\". Otherwise, or if the audio is noise/silence, return {\"action\":\"ignore\"}.";

        String instruction = "Listen carefully to the user's voice command in any language (including Bengali, English, Hindi, Arabic, etc.). "
                + wakeRule + " "
                + "If the user asks to stop or close pilot (e.g. 'stop pilot', 'close pilot', 'থামো'), return {\"action\":\"stop_pilot\",\"reply\":\"\"}.";

        JSONObject body = new JSONObject();
        JSONObject sys = new JSONObject();
        sys.put("parts", new JSONArray().put(new JSONObject().put("text", systemPromptWithContext())));
        body.put("systemInstruction", sys);

        JSONArray userParts = new JSONArray();
        userParts.put(new JSONObject().put("text", instruction));
        JSONObject inline = new JSONObject();
        inline.put("mimeType", "audio/wav");
        inline.put("data", b64);
        userParts.put(new JSONObject().put("inlineData", inline));

        JSONObject userMsg = new JSONObject();
        userMsg.put("role", "user");
        userMsg.put("parts", userParts);
        body.put("contents", new JSONArray().put(userMsg));

        JSONObject cfg = new JSONObject();
        cfg.put("temperature", 0.2);
        cfg.put("maxOutputTokens", 300);
        body.put("generationConfig", cfg);

        String payload = body.toString();
        Set<String> models = new LinkedHashSet<>();
        String cleanModel = modelName == null ? "" : modelName.trim().replaceFirst("^models/", "");
        if (!cleanModel.isEmpty() && !"auto".equalsIgnoreCase(cleanModel)) {
            models.add(cleanModel);
        }
        models.add("gemini-2.5-flash");
        models.add("gemini-2.0-flash");
        models.add("gemini-2.0-flash-lite");

        Exception lastErr = null;
        for (String m : models) {
            try {
                String urlStr = "https://generativelanguage.googleapis.com/v1beta/models/"
                        + URLEncoder.encode(m, "UTF-8")
                        + ":generateContent";
                String resp = httpPostJson(urlStr, payload, "x-goog-api-key", apiKey);
                JSONObject j = new JSONObject(resp);
                JSONArray parts = j.getJSONArray("candidates").getJSONObject(0)
                        .getJSONObject("content").getJSONArray("parts");
                StringBuilder sb = new StringBuilder();
                for (int i = 0; i < parts.length(); i++) {
                    String t = parts.getJSONObject(i).optString("text", "");
                    if (!t.isEmpty()) sb.append(t);
                }
                return sb.toString().trim();
            } catch (HttpStatusException hse) {
                lastErr = hse;
                if (hse.code == 400 || hse.code == 404 || hse.code == 429 || hse.code == 503) {
                    continue;
                }
                throw hse;
            } catch (Exception e) {
                lastErr = e;
            }
        }
        if (lastErr != null) throw lastErr;
        throw new RuntimeException("Gemini request failed");
    }

    private String transcribeWhisper(byte[] wav) throws Exception {
        boolean isGroq = isGroqProvider();
        String defaultRoot = isGroq ? "https://api.groq.com/openai/v1" : "https://api.openai.com/v1";
        String root = baseUrl.isEmpty() ? defaultRoot : baseUrl.replaceAll("/+$", "");
        String urlStr = root + "/audio/transcriptions";
        String whisperModel = isGroq ? "whisper-large-v3-turbo" : "whisper-1";
        String boundary = "----FulatoPilot" + System.currentTimeMillis();

        HttpURLConnection conn = (HttpURLConnection) new URL(urlStr).openConnection();
        conn.setRequestMethod("POST");
        conn.setConnectTimeout(10000);
        conn.setReadTimeout(18000);
        conn.setDoOutput(true);
        conn.setRequestProperty("Authorization", "Bearer " + apiKey);
        conn.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);

        try (DataOutputStream dos = new DataOutputStream(conn.getOutputStream())) {
            dos.writeBytes("--" + boundary + "\r\n");
            dos.writeBytes("Content-Disposition: form-data; name=\"model\"\r\n\r\n");
            dos.writeBytes(whisperModel + "\r\n");

            dos.writeBytes("--" + boundary + "\r\n");
            dos.writeBytes("Content-Disposition: form-data; name=\"file\"; filename=\"voice.wav\"\r\n");
            dos.writeBytes("Content-Type: audio/wav\r\n\r\n");
            dos.write(wav);
            dos.writeBytes("\r\n--" + boundary + "--\r\n");
            dos.flush();
        }

        int code = conn.getResponseCode();
        InputStream is = code >= 200 && code < 300 ? conn.getInputStream() : conn.getErrorStream();
        String resp = readAll(is);
        if (code < 200 || code >= 300) {
            throw new HttpStatusException(code);
        }
        JSONObject j = new JSONObject(resp);
        return j.optString("text", "").trim();
    }

    private String callTextAiApi(String userText) throws Exception {
        if (isGeminiProvider()) {
            JSONObject body = new JSONObject();
            JSONObject sys = new JSONObject();
            sys.put("parts", new JSONArray().put(new JSONObject().put("text", systemPromptWithContext())));
            body.put("systemInstruction", sys);
            JSONObject userMsg = new JSONObject();
            userMsg.put("role", "user");
            userMsg.put("parts", new JSONArray().put(new JSONObject().put("text", userText)));
            body.put("contents", new JSONArray().put(userMsg));
            JSONObject cfg = new JSONObject();
            cfg.put("temperature", 0.2);
            cfg.put("maxOutputTokens", 300);
            body.put("generationConfig", cfg);

            String cleanModel = modelName == null || modelName.isEmpty() || "auto".equalsIgnoreCase(modelName)
                    ? "gemini-2.5-flash" : modelName.replaceFirst("^models/", "");
            String urlStr = "https://generativelanguage.googleapis.com/v1beta/models/"
                    + URLEncoder.encode(cleanModel, "UTF-8")
                    + ":generateContent";
            String resp = httpPostJson(urlStr, body.toString(), "x-goog-api-key", apiKey);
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
            body.put("model", modelName.isEmpty() || "auto".equalsIgnoreCase(modelName) ? "claude-3-5-haiku-latest" : modelName);
            body.put("max_tokens", 300);
            body.put("system", systemPromptWithContext());
            body.put("messages", new JSONArray().put(new JSONObject().put("role", "user").put("content", userText)));
            String resp = httpPostJson(urlStr, body.toString(), "x-api-key", apiKey, "anthropic-version", "2023-06-01");
            JSONObject j = new JSONObject(resp);
            JSONArray content = j.getJSONArray("content");
            return content.length() > 0 ? content.getJSONObject(0).optString("text", "").trim() : "";
        }

        // Universal OpenAI-compatible routing for ALL 16+ providers
        String kind = providerKind == null ? "" : providerKind.trim().toLowerCase(Locale.US);
        String defaultRoot = defaultBaseUrlFor(kind);
        String root = baseUrl.isEmpty() ? defaultRoot : baseUrl.replaceAll("/+$", "");
        String urlStr = root + "/chat/completions";
        String resolvedModel = (modelName == null || modelName.isEmpty() || "auto".equalsIgnoreCase(modelName))
                ? defaultModelFor(kind) : modelName;
        String mLow = resolvedModel.toLowerCase(Locale.US);
        boolean strictReasoning = mLow.startsWith("o1") || mLow.startsWith("o3") || mLow.startsWith("o4")
                || mLow.startsWith("gpt-5") || mLow.contains("/o1") || mLow.contains("/o3") || mLow.contains("/gpt-5");
        JSONObject body = new JSONObject();
        body.put("model", resolvedModel);
        if (strictReasoning) {
            body.put("max_completion_tokens", 300);
        } else {
            body.put("temperature", 0.2);
            body.put("max_tokens", 300);
        }
        JSONArray msgs = new JSONArray();
        msgs.put(new JSONObject().put("role", "system").put("content", systemPromptWithContext()));
        msgs.put(new JSONObject().put("role", "user").put("content", userText));
        body.put("messages", msgs);

        String resp;
        if ("openrouter".equals(kind) || root.contains("openrouter.ai")) {
            resp = httpPostJson(urlStr, body.toString(),
                    "Authorization", "Bearer " + apiKey,
                    "HTTP-Referer", "https://fulato.com",
                    "X-Title", "FULATO");
        } else {
            resp = httpPostJson(urlStr, body.toString(), "Authorization", "Bearer " + apiKey);
        }
        JSONObject j = new JSONObject(resp);
        JSONObject msgObj = j.getJSONArray("choices").getJSONObject(0).getJSONObject("message");
        String content = msgObj.optString("content", "").trim();
        if (content.isEmpty()) {
            content = msgObj.optString("reasoning_content", "").trim();
        }
        return content;
    }

    private static String defaultBaseUrlFor(String kind) {
        switch (kind) {
            case "groq": return "https://api.groq.com/openai/v1";
            case "openrouter": return "https://openrouter.ai/api/v1";
            case "github": return "https://models.inference.ai.azure.com";
            case "cerebras": return "https://api.cerebras.ai/v1";
            case "deepseek": return "https://api.deepseek.com/v1";
            case "mistral": return "https://api.mistral.ai/v1";
            case "grok": return "https://api.x.ai/v1";
            case "perplexity": return "https://api.perplexity.ai";
            case "nvidia": return "https://integrate.api.nvidia.com/v1";
            case "sambanova": return "https://api.sambanova.ai/v1";
            case "together": return "https://api.together.xyz/v1";
            case "fireworks": return "https://api.fireworks.ai/inference/v1";
            case "huggingface": return "https://router.huggingface.co/v1";
            case "openai":
            default: return "https://api.openai.com/v1";
        }
    }

    private static String defaultModelFor(String kind) {
        switch (kind) {
            case "groq": return "llama-3.3-70b-versatile";
            case "openrouter": return "meta-llama/llama-3.3-70b-instruct:free";
            case "github": return "gpt-4o-mini";
            case "cerebras": return "llama-3.3-70b";
            case "deepseek": return "deepseek-chat";
            case "mistral": return "mistral-small-latest";
            case "grok": return "grok-3-mini";
            case "perplexity": return "sonar";
            case "nvidia": return "meta/llama-3.3-70b-instruct";
            case "sambanova": return "Meta-Llama-3.3-70B-Instruct";
            case "together": return "meta-llama/Llama-3.3-70B-Instruct-Turbo";
            case "fireworks": return "accounts/fireworks/models/llama-v3p3-70b-instruct";
            case "huggingface": return "Qwen/Qwen2.5-72B-Instruct";
            case "openai":
            default: return "gpt-4o-mini";
        }
    }

    private static class HttpStatusException extends Exception {
        final int code;
        HttpStatusException(int code) {
            super("HTTP " + code);
            this.code = code;
        }
    }

    private String readAll(InputStream is) throws Exception {
        StringBuilder sb = new StringBuilder();
        if (is != null) {
            try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
                String line;
                while ((line = br.readLine()) != null) sb.append(line);
            }
        }
        return sb.toString();
    }

    private String httpPostJson(String urlStr, String jsonBody, String... headers) throws Exception {
        HttpURLConnection conn = (HttpURLConnection) new URL(urlStr).openConnection();
        conn.setRequestMethod("POST");
        conn.setConnectTimeout(10000);
        conn.setReadTimeout(18000);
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
        String resp = readAll(is);
        if (code < 200 || code >= 300) {
            throw new HttpStatusException(code);
        }
        return resp;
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
            if (target.equalsIgnoreCase("camera")) {
                openCamera("photo");
                speak("Opened camera.");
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
        if (low.equals("what time is it") || low.equals("time")) {
            speak(getCurrentTimeReply());
            return true;
        }
        if (low.contains("battery percentage") || low.equals("battery")) {
            speak(getBatteryReply());
            return true;
        }
        return false;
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
                reply = obj.optString("reply", "").trim();

                if ("ignore".equals(act)) {
                    busy = false;
                    setIdleStatus();
                    return;
                }
                if ("stop_pilot".equals(act)) {
                    busy = false;
                    mainHandler.post(this::stopSelf);
                    return;
                }

                setStatus("Working…", true);
                switch (act) {
                    case "open_app": {
                        String app = obj.optString("app", "").trim();
                        if (!launchInstalledApp(app)) {
                            reply = "Could not find " + app + " on this phone.";
                        } else if (reply.isEmpty()) {
                            reply = "Opened " + app + ".";
                        }
                        break;
                    }
                    case "open_url": {
                        String u = obj.optString("url", "").trim();
                        if (!u.isEmpty()) {
                            if (!u.startsWith("http://") && !u.startsWith("https://")) u = "https://" + u;
                            openUri(u);
                        }
                        break;
                    }
                    case "youtube_search": {
                        String q = obj.optString("query", "").trim();
                        if (!q.isEmpty()) {
                            openUri("https://www.youtube.com/results?search_query=" + URLEncoder.encode(q, "UTF-8"));
                        }
                        break;
                    }
                    case "google_search": {
                        String q = obj.optString("query", "").trim();
                        if (!q.isEmpty()) {
                            openUri("https://www.google.com/search?q=" + URLEncoder.encode(q, "UTF-8"));
                        }
                        break;
                    }
                    case "maps_search": {
                        String q = obj.optString("query", "").trim();
                        if (!q.isEmpty()) {
                            openUri("geo:0,0?q=" + URLEncoder.encode(q, "UTF-8"));
                        }
                        break;
                    }
                    case "maps_navigate": {
                        String dest = obj.optString("destination", "").trim();
                        if (!dest.isEmpty()) {
                            openUri("google.navigation:q=" + URLEncoder.encode(dest, "UTF-8"));
                        }
                        break;
                    }
                    case "whatsapp_send": {
                        String phone = obj.optString("phone", "").replaceAll("[^0-9]", "");
                        String msg = obj.optString("message", "").trim();
                        sendWhatsApp(phone, msg);
                        break;
                    }
                    case "sms_send": {
                        String phone = obj.optString("phone", "").replaceAll("[^0-9+#*]", "");
                        String msg = obj.optString("message", "").trim();
                        try {
                            Intent si = new Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:" + phone))
                                    .putExtra("sms_body", msg)
                                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(si);
                        } catch (Exception ignored) {}
                        break;
                    }
                    case "email_send": {
                        String to = obj.optString("to", "").trim();
                        String subj = obj.optString("subject", "").trim();
                        String bodyTxt = obj.optString("body", "").trim();
                        try {
                            Intent ei = new Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:" + to))
                                    .putExtra(Intent.EXTRA_SUBJECT, subj)
                                    .putExtra(Intent.EXTRA_TEXT, bodyTxt)
                                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(ei);
                        } catch (Exception ignored) {}
                        break;
                    }
                    case "call_dial": {
                        String num = obj.optString("number", "").replaceAll("[^0-9+#*]", "");
                        if (!num.isEmpty()) {
                            try {
                                Intent di = new Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + num))
                                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                                startActivity(di);
                            } catch (Exception ignored) {}
                        }
                        break;
                    }
                    case "open_camera":
                        openCamera(obj.optString("mode", "photo"));
                        break;
                    case "set_alarm": {
                        try {
                            Intent ai = new Intent(AlarmClock.ACTION_SET_ALARM)
                                    .putExtra(AlarmClock.EXTRA_HOUR, obj.optInt("hour", 7))
                                    .putExtra(AlarmClock.EXTRA_MINUTES, obj.optInt("minute", 0))
                                    .putExtra(AlarmClock.EXTRA_MESSAGE, obj.optString("label", "FULATO Alarm"))
                                    .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
                                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(ai);
                        } catch (Exception ignored) {}
                        break;
                    }
                    case "set_timer": {
                        try {
                            Intent ti = new Intent(AlarmClock.ACTION_SET_TIMER)
                                    .putExtra(AlarmClock.EXTRA_LENGTH, Math.max(1, obj.optInt("seconds", 60)))
                                    .putExtra(AlarmClock.EXTRA_MESSAGE, obj.optString("label", "FULATO Timer"))
                                    .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
                                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(ti);
                        } catch (Exception ignored) {}
                        break;
                    }
                    case "add_calendar_event": {
                        try {
                            Intent ci = new Intent(Intent.ACTION_INSERT)
                                    .setData(CalendarContract.Events.CONTENT_URI)
                                    .putExtra(CalendarContract.Events.TITLE, obj.optString("title", "FULATO Event"))
                                    .putExtra(CalendarContract.Events.DESCRIPTION, obj.optString("description", ""))
                                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(ci);
                        } catch (Exception ignored) {}
                        break;
                    }
                    case "volume":
                        adjustVolume(obj.optString("direction", "up"));
                        break;
                    case "media_control":
                        sendMediaCommand(obj.optString("command", "play_pause"));
                        break;
                    case "flashlight":
                        setFlashlight(obj.optBoolean("on", true));
                        break;
                    case "open_settings":
                        openSettingsSection(obj.optString("section", "home"));
                        break;
                    case "copy_text": {
                        final String txt = obj.optString("text", "").trim();
                        if (!txt.isEmpty()) {
                            mainHandler.post(() -> {
                                try {
                                    ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                                    if (cm != null) cm.setPrimaryClip(ClipData.newPlainText("FULATO", txt));
                                } catch (Exception ignored) {}
                            });
                        }
                        break;
                    }
                    case "share_text": {
                        String txt = obj.optString("text", "").trim();
                        if (!txt.isEmpty()) {
                            try {
                                Intent si = new Intent(Intent.ACTION_SEND);
                                si.setType("text/plain");
                                si.putExtra(Intent.EXTRA_TEXT, txt);
                                Intent ch = Intent.createChooser(si, "Share with FULATO")
                                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                                startActivity(ch);
                            } catch (Exception ignored) {}
                        }
                        break;
                    }
                    case "tell_time":
                        if (reply.isEmpty()) reply = getCurrentTimeReply();
                        break;
                    case "tell_battery":
                        reply = getBatteryReply();
                        break;
                    default:
                        break;
                }
            } catch (Exception ignored) {}
        }
        busy = false;
        rememberTurn("", reply);
        speak(reply);
    }

    private String getCurrentTimeReply() {
        SimpleDateFormat sdf = new SimpleDateFormat("h:mm a, EEEE, MMMM d", Locale.getDefault());
        return "It is " + sdf.format(new Date()) + ".";
    }

    private String getBatteryReply() {
        try {
            BatteryManager bm = (BatteryManager) getSystemService(Context.BATTERY_SERVICE);
            if (bm != null) {
                int pct = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
                if (pct >= 0 && pct <= 100) {
                    return "Battery is at " + pct + " percent.";
                }
            }
        } catch (Exception ignored) {}
        return "Could not read the battery level.";
    }

    private void openCamera(String mode) {
        try {
            String action = "video".equalsIgnoreCase(mode)
                    ? MediaStore.INTENT_ACTION_VIDEO_CAMERA
                    : MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA;
            startActivity(new Intent(action).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } catch (Exception ignored) {}
    }

    private void sendWhatsApp(String phone, String message) {
        try {
            if (!phone.isEmpty()) {
                String url = "https://wa.me/" + phone + (message.isEmpty() ? "" : "?text=" + URLEncoder.encode(message, "UTF-8"));
                openUri(url);
                return;
            }
            Intent send = new Intent(Intent.ACTION_SEND);
            send.setType("text/plain");
            send.putExtra(Intent.EXTRA_TEXT, message);
            send.setPackage("com.whatsapp");
            send.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(send);
        } catch (Exception e) {
            try {
                Intent fallback = new Intent(Intent.ACTION_SEND);
                fallback.setType("text/plain");
                fallback.putExtra(Intent.EXTRA_TEXT, message);
                startActivity(Intent.createChooser(fallback, "Send via").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            } catch (Exception ignored) {}
        }
    }

    private void sendMediaCommand(String cmd) {
        AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
        if (am == null) return;
        int code = KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE;
        String c = cmd == null ? "" : cmd.toLowerCase(Locale.US);
        if ("next".equals(c)) code = KeyEvent.KEYCODE_MEDIA_NEXT;
        else if ("previous".equals(c) || "prev".equals(c)) code = KeyEvent.KEYCODE_MEDIA_PREVIOUS;
        long now = SystemClock.uptimeMillis();
        am.dispatchMediaKeyEvent(new KeyEvent(now, now, KeyEvent.ACTION_DOWN, code, 0));
        am.dispatchMediaKeyEvent(new KeyEvent(now, now, KeyEvent.ACTION_UP, code, 0));
    }

    private boolean launchInstalledApp(String query) {
        String raw = query == null ? "" : query.trim().toLowerCase(Locale.US);
        if (raw.isEmpty()) return false;
        String q = APP_ALIASES.containsKey(raw) ? APP_ALIASES.get(raw) : raw;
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
            if (label.equals(q) || label.equals(raw)) {
                bestPkg = pkg;
                bestScore = 0;
                break;
            } else if ((label.startsWith(q) || label.startsWith(raw)) && bestScore > 1) {
                bestPkg = pkg;
                bestScore = 1;
            } else if ((label.contains(q) || label.contains(raw)) && bestScore > 2) {
                bestPkg = pkg;
                bestScore = 2;
            } else if (pkg.toLowerCase(Locale.US).contains(q) && bestScore > 3) {
                bestPkg = pkg;
                bestScore = 3;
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
        } else if ("max".equals(d)) {
            am.setStreamVolume(AudioManager.STREAM_MUSIC, am.getStreamMaxVolume(AudioManager.STREAM_MUSIC), AudioManager.FLAG_SHOW_UI);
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
        else if ("location".equals(s)) action = Settings.ACTION_LOCATION_SOURCE_SETTINGS;
        else if ("airplane".equals(s)) action = Settings.ACTION_AIRPLANE_MODE_SETTINGS;
        else if ("apps".equals(s)) action = Settings.ACTION_APPLICATION_SETTINGS;
        try {
            startActivity(new Intent(action).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } catch (Exception ignored) {}
    }

    @Override
    public void onDestroy() {
        destroyed = true;
        isRunning = false;
        mainHandler.removeCallbacksAndMessages(null);
        if (!stopChimePlayed) {
            stopChimePlayed = true;
            playChime(false);
        }
        if (activeRecorder != null) {
            try { activeRecorder.stop(); } catch (Exception ignored) {}
            try { activeRecorder.release(); } catch (Exception ignored) {}
            activeRecorder = null;
        }
        if (audioThread != null) {
            audioThread.interrupt();
            audioThread = null;
        }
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

    /**
     * Crisp, halo-free 5-petal FULATO Flower mark rendered on Canvas
     * matching app/src/brand.tsx exact palette, elliptical petals, face & blink.
     */
    private static class FlowerOrbView extends View {
        private static final int[] PETAL_COLORS = {
                Color.parseColor("#7EECD8"),
                Color.parseColor("#2CCDB2"),
                Color.parseColor("#38B6F6"),
                Color.parseColor("#4184F6"),
                Color.parseColor("#6C6EF5")
        };
        private static final int FACE_INK = Color.parseColor("#14152B");

        private final Paint petalPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint centerPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint eyePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint smilePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF petalRect = new RectF(-28f, -89f, 28f, -1f);
        private final RectF eyeRect = new RectF();
        private final Path smilePath = new Path();
        private final ValueAnimator anim;

        private float phase = 0f;
        private float targetLevel = 0f;
        private float smoothedLevel = 0f;
        private boolean active = false;

        FlowerOrbView(Context ctx) {
            super(ctx);
            petalPaint.setStyle(Paint.Style.FILL);
            centerPaint.setStyle(Paint.Style.FILL);
            centerPaint.setColor(Color.WHITE);
            eyePaint.setStyle(Paint.Style.FILL);
            eyePaint.setColor(FACE_INK);
            smilePaint.setStyle(Paint.Style.STROKE);
            smilePaint.setColor(FACE_INK);
            smilePaint.setStrokeCap(Paint.Cap.ROUND);
            smilePaint.setStrokeJoin(Paint.Join.ROUND);
            smilePaint.setStrokeWidth(3.2f);

            anim = ValueAnimator.ofFloat(0f, 1f);
            anim.setDuration(3600);
            anim.setRepeatCount(ValueAnimator.INFINITE);
            anim.setInterpolator(new LinearInterpolator());
            anim.addUpdateListener(a -> {
                phase = (float) a.getAnimatedValue();
                smoothedLevel = smoothedLevel * 0.78f + targetLevel * 0.22f;
                invalidate();
            });
            anim.start();
        }

        void setAudioLevel(float lv) {
            targetLevel = Math.max(0f, Math.min(1f, lv));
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
            if (w <= 0f || h <= 0f) return;

            float cx = w * 0.5f;
            float cy = h * 0.5f;
            // Exact brand.tsx viewBox (-92..92 = 184), with breathing headroom (212) so petals never clip
            float baseScale = Math.min(w, h) / 212f;
            float angle = (float) (phase * Math.PI * 2.0);
            float breath = 1f + (float) Math.sin(angle) * 0.03f + smoothedLevel * 0.09f;
            float sway = (float) Math.sin(angle) * (active ? 7f : 4f);

            c.save();
            c.translate(cx, cy);
            c.rotate(sway);
            c.scale(baseScale * breath, baseScale * breath);

            // 5 exact elliptical petals (cy=-45, rx=28, ry=44)
            for (int i = 0; i < 5; i++) {
                c.save();
                c.rotate(i * 72f);
                petalPaint.setColor(PETAL_COLORS[i]);
                c.drawOval(petalRect, petalPaint);
                c.restore();
            }

            // Crisp white center circle (r=31)
            c.drawCircle(0f, 0f, 31f, centerPaint);

            // Expressive dark oval eyes with smooth blink near end of cycle
            float eyeShiftX = active ? (float) Math.sin(angle * 2.0) * 1.4f : 0f;
            float blinkScale = 1f;
            if (phase > 0.92f) {
                float bp = (phase - 0.92f) / 0.08f; // 0..1
                blinkScale = Math.max(0.12f, Math.abs(bp * 2f - 1f));
            }
            float eyeRy = 7.6f * blinkScale;
            eyeRect.set(-11f + eyeShiftX - 5f, -3f - eyeRy, -11f + eyeShiftX + 5f, -3f + eyeRy);
            c.drawOval(eyeRect, eyePaint);
            eyeRect.set(11f + eyeShiftX - 5f, -3f - eyeRy, 11f + eyeShiftX + 5f, -3f + eyeRy);
            c.drawOval(eyeRect, eyePaint);

            // Smooth quadratic smile curve (M-6 10 Q0 16 6 10), subtly deeper when active/speaking
            float smileDip = active ? 16f + (float) Math.abs(Math.sin(angle * 4.0)) * (2.5f + smoothedLevel * 3f) : 16f;
            smilePath.reset();
            smilePath.moveTo(-6f, 10f);
            smilePath.quadTo(0f, smileDip, 6f, 10f);
            c.drawPath(smilePath, smilePaint);

            c.restore();
        }
    }
}
