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

import java.io.ByteArrayOutputStream;
import java.net.URLEncoder;
import java.text.SimpleDateFormat;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.SynchronousQueue;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;
import java.util.regex.Pattern;

/**
 * Always-on-top system-wide FULATO Floating Flower Bloom for Android.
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
    /** After this little pause the question is already sent; the person may still go on, then it is taken back. */
    private static final int EARLY_SILENCE_FRAMES = 15; // 300 ms
    private static final int SPEECH_END_SILENCE_FRAMES = 34; // 680 ms
    private static final int MIN_VOICED_FRAMES = 10; // 200 ms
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
    private final PilotBrain brain = new PilotBrain();
    private volatile String wakeName = "";
    private final ExecutorService thinking = Executors.newCachedThreadPool();
    private volatile boolean contactsRefused = false;
    private volatile List<AppEntry> apps;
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
        StringBuilder sb = new StringBuilder(SYSTEM_PROMPT);
        if (BloomHands.on != null) sb.append(" More actions: on_phone (task: the whole task in one clear sentence, with every name, text and detail) = does anything inside any app by reading the screen, tapping, typing and scrolling. "
                + "Use it when no other action does ALL of what was asked, for example to change a setting, to find, read or fill in something in an app, or to send a message and not only prepare it. Also for questions about what is on the screen now.");
        if (BloomNotes.on != null) sb.append(" More actions: read_notifications (app, contact, contact_latin: each only if it was said) = reads new messages and notifications aloud; "
                + "answer_notification (app: only if said, contact, contact_latin, message: the text to send) = answers a message that came in.");
        Work w = work;
        if (w != null && w.question.isEmpty()) sb.append("\nYou are working on this task right now: ").append(w.task)
                .append(". If the person wants it to end: {\"action\":\"stop_work\",\"reply\":\"\"}. If they correct or add something to it: {\"action\":\"change_work\",\"text\":\"what they want\",\"reply\":\"\"}. Anything else is a new request.");
        if (recentTurns.isEmpty()) return sb.toString();
        sb.append("\nRecent conversation context (use this to resolve follow-ups like 'send it', 'open that', 'try again'):\n");
        for (String line : recentTurns) {
            sb.append("- ").append(line).append('\n');
        }
        return sb.toString();
    }

    private static final String SYSTEM_PROMPT =
            "You are FULATO Bloom on an Android phone. You hear or read one request and answer ONLY with one compact JSON object: " +
            "{\"action\":\"...\", <its fields>, \"reply\":\"...\"}. " +
            "Understand every language, accent, mixed language and phonetic spelling the first time, and act on the clear intent without asking back. " +
            "A request with several steps that one action covers is ONE action ('go to WhatsApp, then open Rahim' is open_chat). " +
            "Only for truly separate things use {\"actions\":[{...},{...}],\"reply\":\"...\"}. " +
            "Actions: " +
            "open_app (app: its usual English name), " +
            "open_chat (app: whatsapp|telegram|messages, contact: the name as it was said, contact_latin: the same name in Latin letters, phone: only if digits were said, message: only if a text was given) = opens the chat with a person, also to write or send a message, " +
            "call_contact (contact, contact_latin), " +
            "call_dial (number), " +
            "open_url (url), youtube_search (query), google_search (query), maps_search (query), maps_navigate (destination), " +
            "email_send (to, subject, body), open_camera (mode: photo|video), " +
            "set_alarm (hour 0-23, minute, label), set_timer (seconds, label), add_calendar_event (title, description), " +
            "volume (direction: up|down|mute|max), media_control (command: play_pause|next|previous), flashlight (on: true|false), " +
            "open_settings (section: wifi|bluetooth|display|sound|battery|location|airplane|apps|home), " +
            "copy_text (text), share_text (text), tell_time, tell_battery, " +
            "reply (answer a question), ignore (silence, noise, other people talking, or the wake word is missing). " +
            "For open_chat and call_contact also give not_found: one short sentence that this person is not in the contacts. " +
            "reply and not_found are in the language the person spoke. After an action, reply is at most 6 words; for a question it is one or two short sentences. Never ask what to do next.";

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
            String wn = intent.getStringExtra("wakeName");
            brain.configure(intent.getStringExtra("providerKind"), intent.getStringExtra("apiKey"),
                    intent.getStringExtra("baseUrl"), intent.getStringExtra("model"), intent.getStringArrayListExtra("models"));
            if (wn != null) wakeName = wn.trim();
            thinking.execute(this::loadApps);
            brain.warmUp();
        }
        if (supportsDirectAudio()) {
            setIdleStatus();
            startAudioLoop();
        } else {
            setStatus("Tap to speak", false);
        }
        String task = intent == null ? null : intent.getStringExtra("task");
        if (task != null && !task.trim().isEmpty()) {
            waiting = fromPc;
            fromPc = null;
            typed(task.trim());
        }
        return START_NOT_STICKY;
    }

    private boolean supportsDirectAudio() {
        return brain.hears();
    }

    private void initNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(
                    CHANNEL_ID,
                    "FULATO Bloom",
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
                .setContentTitle("FULATO Bloom is active")
                .setContentText("Floating over your screen — speak anytime")
                .setOngoing(true)
                .setSilent(true)
                .setContentIntent(openPi)
                .addAction(0, "Stop Bloom", stopPi)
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
        // as large as the phone allows without covering what the person is doing: 44 on a small phone, 50 on a tablet
        int orb = dp(Math.max(44f, Math.min(50f, getResources().getConfiguration().smallestScreenWidthDp * 0.115f)));
        rootLayout.addView(flowerView, new LinearLayout.LayoutParams(orb, orb));

        // Sleek minimal status pill + X close button
        LinearLayout pill = new LinearLayout(this);
        pill.setOrientation(LinearLayout.HORIZONTAL);
        pill.setGravity(Gravity.CENTER_VERTICAL);
        pill.setPadding(dp(9), dp(3), dp(5), dp(3));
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
        LinearLayout.LayoutParams dotLp = new LinearLayout.LayoutParams(dp(6), dp(6));
        dotLp.rightMargin = dp(6);
        pill.addView(dotView, dotLp);

        statusText = new TextView(this);
        statusText.setText("Listening");
        statusText.setTextColor(Color.parseColor("#F8FAFC"));
        statusText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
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
        // the cross is small to look at, but the whole end of the pill closes
        pill.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> pill.setTouchDelegate(
                new android.view.TouchDelegate(new android.graphics.Rect(closeBtn.getLeft() - dp(8), 0, r - l, b - t), closeBtn)));

        LinearLayout.LayoutParams pillLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
        );
        pillLp.topMargin = dp(2);
        rootLayout.addView(pill, pillLp);
        addAskCard();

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
        Work w = work;
        if (w != null && w.question.isEmpty() && !inSpeech) {
            w.stop();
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
        Work w = work;
        if (w != null && !w.stopped()) {
            setStatus(w.question.isEmpty() ? w.label : "Yes or no?", true);
            return;
        }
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

    private Locale spokenLocale;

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
        speaking = true;  // from now on, so the microphone does not take Bloom's own voice for a request
        mainHandler.post(() -> {
            try {
                Locale loc = Locale.getDefault().getLanguage().isEmpty() || msg.matches("\\p{ASCII}*") ? Locale.US : Locale.getDefault();
                if (Pattern.compile("[\\u0980-\\u09FF]").matcher(msg).find()) {
                    loc = new Locale("bn", "BD");
                } else if (Pattern.compile("[\\u0900-\\u097F]").matcher(msg).find()) {
                    loc = new Locale("hi", "IN");
                } else if (Pattern.compile("[\\u0600-\\u06FF]").matcher(msg).find()) {
                    loc = new Locale("ar", "SA");
                } else if (Pattern.compile("[\\u4E00-\\u9FFF]").matcher(msg).find()) {
                    loc = Locale.SIMPLIFIED_CHINESE;
                }
                if (!loc.equals(spokenLocale)) {  // loading a voice takes a moment: only when the language changes
                    int res = tts.setLanguage(loc);
                    if (res == TextToSpeech.LANG_MISSING_DATA || res == TextToSpeech.LANG_NOT_SUPPORTED) tts.setLanguage(Locale.getDefault());
                    spokenLocale = loc;
                }
                setStatus("Speaking…", true);
                Bundle b = new Bundle();
                if (tts.speak(msg, TextToSpeech.QUEUE_FLUSH, b, "pilot_" + System.currentTimeMillis()) != TextToSpeech.SUCCESS) {
                    speaking = false;
                    setIdleStatus();
                }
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
        int loud = 0;
        Early early = null;

        try {
            while (!destroyed) {
                if (speaking || busy) {
                    if (early != null) { early.turn.cancel(); early = null; }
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
                            loud = 0;
                            brain.warmUp();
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
                        voicedFrames++;
                        if (++loud >= 2) {  // one loud click is not speech
                            silenceCount = 0;
                            if (early != null) { early.turn.cancel(); early = null; }
                        }
                    } else {
                        loud = 0;
                        silenceCount++;
                    }
                    if (early == null && silenceCount == EARLY_SILENCE_FRAMES && voicedFrames >= MIN_VOICED_FRAMES) {
                        early = askEarly(speechBuf.toByteArray());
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
                            finishTurn(early != null ? early : askEarly(pcm));
                            early = null;
                        } else {
                            if (early != null) { early.turn.cancel(); early = null; }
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

    /** What was understood, before anything is done. */
    private static final class Heard {
        String words = "", raw = "";
        Runnable instant;
        boolean ignore, stop, onlyName;
    }

    private static final class Early {
        final long made = SystemClock.elapsedRealtime();
        final PilotBrain.Turn turn = new PilotBrain.Turn();
        Future<Heard> heard;
    }

    /** Asks while the pause after the words is still running. Nothing is done on the phone before finishTurn. */
    private Early askEarly(byte[] pcm) {
        Early e = new Early();
        e.heard = thinking.submit(() -> {
            byte[] clear = PilotAudio.louder(pcm);
            if (brain.isGemini()) {
                Heard h = new Heard();
                h.raw = brain.hear(e.turn, systemPromptWithContext(), hearingInstruction(), PilotAudio.small(clear, SAMPLE_RATE));
                return h;
            }
            return understand(e.turn, brain.transcribe(e.turn, PilotAudio.wav(clear, SAMPLE_RATE)));
        });
        return e;
    }

    private void finishTurn(Early e) {
        if (destroyed || busy) { e.turn.cancel(); return; }
        Work w = work;
        if (w != null && !w.question.isEmpty() && e.made < w.askedAt) { e.turn.cancel(); return; }  // said before the question
        busy = true;
        setStatus("Thinking…", true);
        executor.execute(() -> {
            try {
                carryOut(e.heard.get(20, TimeUnit.SECONDS));
            } catch (Exception err) {
                e.turn.cancel();
                busy = false;
                Throwable why = err instanceof ExecutionException && err.getCause() != null ? err.getCause() : err;
                int code = why instanceof PilotBrain.HttpError ? ((PilotBrain.HttpError) why).code : 0;
                showBriefError(code == 401 || code == 403 ? "Invalid API key" : code == 429 ? "Rate limited"
                        : code > 0 ? "API error " + code : "Connection error");
            }
        });
    }

    private String hearingInstruction() {
        Work w = work;
        if (w != null && !w.question.isEmpty()) return "You just asked the person: " + w.question + " Listen to the answer. A clear yes: {\"action\":\"answer\",\"yes\":true}. "
                + "A no, or anything that is not a clear yes: {\"action\":\"answer\",\"yes\":false}. Silence, noise, or other people: {\"action\":\"ignore\"}.";
        return "Listen to the request. " + (wakeName.isEmpty()
                ? "If it is only silence, background noise, TV, music or cannot be understood, return {\"action\":\"ignore\"}. "
                : "The wake word is \"" + wakeName + "\". Act only if the speaker addresses \"" + wakeName + "\"; otherwise, or for noise, return {\"action\":\"ignore\"}. ")
                + "If the person asks to stop or close Bloom itself, return {\"action\":\"stop_pilot\",\"reply\":\"\"}.";
    }

    /** From words to an answer: a plain command needs no AI at all. */
    private Heard understand(PilotBrain.Turn turn, String spoken) throws Exception {
        Heard h = new Heard();
        String text = spoken == null ? "" : spoken.trim();
        String low = text.toLowerCase(Locale.ROOT).replaceAll("[.!?।]+$", "");
        Work w = work;
        if (w != null && !w.question.isEmpty()) {
            Boolean yes = BloomGate.said(text);
            if (yes == null) h.ignore = true; else h.instant = () -> w.answer(yes);
            return h;
        }
        if (text.length() < 2) { h.ignore = true; return h; }
        if (w != null && (low.equals("stop") || low.equals("cancel") || low.equals("থামো"))) { h.instant = w::stop; return h; }
        if (low.equals("stop") || low.equals("cancel") || low.matches("(close|stop) (bloom|pilot)") || low.equals("থামো")) { h.stop = true; return h; }
        if (!wakeName.isEmpty()) {
            if (!low.contains(wakeName.toLowerCase(Locale.ROOT))) { h.ignore = true; return h; }
            text = text.replaceAll("(?iu)" + Pattern.quote(wakeName), "").replaceAll("^[\\s,.!?।]+", "").trim();
            if (text.isEmpty()) { h.onlyName = true; return h; }
        }
        h.words = text;
        h.instant = instantAction(text);
        if (h.instant == null) h.raw = brain.ask(turn, systemPromptWithContext(), text);
        return h;
    }

    private void carryOut(Heard h) {
        if (destroyed) return;
        if (h.ignore) {
            busy = false;
            setIdleStatus();
        } else if (h.stop) {
            busy = false;
            mainHandler.post(this::stopSelf);
        } else if (h.onlyName) {
            busy = false;
            speak("Yes, I am listening.");
        } else if (h.instant != null) {
            h.instant.run();
            busy = false;
        } else {
            rememberTurn(h.words, "");
            dispatchAiResponse(h.raw);
        }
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
                        Early e = new Early();
                        e.heard = thinking.submit(() -> understand(e.turn, spoken));
                        busy = false;
                        finishTurn(e);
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

    private static final Pattern OPEN_WORDS = Pattern.compile("(?iu)^(?:please\\s+)?(?:open|launch|start|go to|abre|abrir|ouvre|ouvrir|öffne|starte|apri|abra|buka|aç|открой|запусти|افتح|खोलो|打开|開いて)\\s*(?:the\\s+|up\\s+)?"
            + "|\\s*(?:খোলো|খোল|খুলো|ওপেন করো|ওপেন কর|চালু করো|এ যাও|তে যাও|খুলে দাও|खोलो|खोल दो|ओपन करो|aç|을 열어|열어줘|を開いて)$");

    /** A plain command that is understood without AI, or null. */
    private Runnable instantAction(String text) {
        String t = text.replaceAll("[.!?।]+$", "").trim(), low = t.toLowerCase(Locale.ROOT);
        String target = OPEN_WORDS.matcher(t).replaceAll("").trim();
        if (!target.isEmpty() && !target.equals(t)) {
            switch (target.toLowerCase(Locale.ROOT)) {
                case "wifi": case "wi-fi": return () -> { openSettingsSection("wifi"); speak("Wi-Fi settings."); };
                case "bluetooth": return () -> { openSettingsSection("bluetooth"); speak("Bluetooth settings."); };
                case "settings": return () -> { openSettingsSection("home"); speak("Settings."); };
                case "camera": return () -> { openCamera("photo"); speak("Camera."); };
                default:
            }
            AppEntry app = findApp(target, true);
            if (app != null) return () -> { start(app); speak(app.label); };
        }
        if (low.matches("(turn on |switch on )?(the )?(flashlight|torch)( on)?")) return () -> { setFlashlight(true); speak("Flashlight on."); };
        if (low.matches("(turn off |switch off )(the )?(flashlight|torch)|(flashlight|torch) off")) return () -> { setFlashlight(false); speak("Flashlight off."); };
        if (low.matches("(turn |increase )?(the )?volume( up)?|louder")) return low.equals("volume") ? null : () -> { adjustVolume("up"); speak("Volume up."); };
        if (low.matches("(turn |decrease )(the )?volume( down)?|volume down|quieter")) return () -> { adjustVolume("down"); speak("Volume down."); };
        if (low.equals("mute") || low.equals("unmute")) return () -> { adjustVolume("mute"); speak("Done."); };
        if (low.equals("what time is it") || low.equals("time")) return () -> speak(getCurrentTimeReply());
        if (low.equals("battery percentage") || low.equals("battery")) return () -> speak(getBatteryReply());
        return null;
    }

    private void dispatchAiResponse(String raw) {
        String cleaned = raw == null ? "" : raw.trim();
        int s = cleaned.indexOf('{');
        int e = cleaned.lastIndexOf('}');
        String reply = cleaned;
        if (s >= 0 && e > s) {
            try {
                JSONObject obj = new JSONObject(cleaned.substring(s, e + 1));
                reply = obj.optString("reply", "").trim();
                JSONArray list = obj.optJSONArray("actions");
                if (list == null) list = new JSONArray().put(obj);
                for (int i = 0; i < list.length() && i < 4; i++) {
                    JSONObject one = list.optJSONObject(i);
                    if (one == null) continue;
                    String act = one.optString("action", "reply").trim().toLowerCase(Locale.US);
                    if ("ignore".equals(act) && list.length() == 1) {
                        busy = false;
                        setIdleStatus();
                        return;
                    }
                    if ("stop_pilot".equals(act)) {
                        busy = false;
                        mainHandler.post(this::stopSelf);
                        return;
                    }
                    Work w = work;
                    if ("answer".equals(act) || "stop_work".equals(act) || "change_work".equals(act)) {
                        busy = false;
                        if (w != null && "answer".equals(act)) w.answer(one.optBoolean("yes", false));
                        else if (w != null && "stop_work".equals(act)) w.stop();
                        else if (w != null) w.notes.add(one.optString("text", "").trim());
                        setIdleStatus();
                        return;
                    }
                    if (w != null && !w.question.isEmpty()) { w.answer(false); }
                    if (!"reply".equals(act)) setStatus("Working…", true);
                    if (i > 0) Thread.sleep(700);  // the screen of the step before appears first
                    reply = act(act, one, reply);
                }
            } catch (Exception ignored) {
                reply = "";  // a broken answer is not read aloud
            }
        }
        busy = false;
        if (work != null && reply.isEmpty()) { setIdleStatus(); return; }  // a task has begun: it speaks at its end
        rememberTurn("", reply);
        if (work == null) tell(reply);
        speak(reply);
    }

    // ── tasks in other apps ─────────────────────────────────────────────────
    private static final long ANSWER_MS = 45_000;
    private volatile Work work;
    private volatile Consumer<String> waiting;   // the PC, when it asked for the task

    private void tell(String text) {
        Consumer<String> w = waiting;
        waiting = null;
        if (w != null) w.accept(text);
    }

    /** One task that takes a while. The microphone stays open: it can be stopped, changed and answered by voice. */
    private final class Work implements BloomWork.Person {
        final String task;
        final PilotBrain.Turn turn = new PilotBrain.Turn();
        final ConcurrentLinkedQueue<String> notes = new ConcurrentLinkedQueue<>();
        private final SynchronousQueue<Boolean> answers = new SynchronousQueue<>();
        volatile String question = "", label = "Working…";
        volatile long askedAt;
        private volatile boolean ended;

        Work(String task) { this.task = task; }

        @Override public boolean ask(String q) {
            question = q;
            askedAt = SystemClock.elapsedRealtime();
            showQuestion(q);
            speak(q);
            Boolean yes = null;
            try {
                long end = SystemClock.elapsedRealtime() + ANSWER_MS;
                while (yes == null && !ended && !destroyed && SystemClock.elapsedRealtime() < end) yes = answers.poll(200, TimeUnit.MILLISECONDS);
            } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
            question = "";
            showQuestion("");
            return Boolean.TRUE.equals(yes);
        }
        void answer(boolean yes) { try { answers.offer(yes, 500, TimeUnit.MILLISECONDS); } catch (InterruptedException e) { Thread.currentThread().interrupt(); } }
        void stop() { ended = true; turn.cancel(); }
        @Override public void step(String text) { label = text; setStatus(text, true); }
        @Override public boolean stopped() { return ended || destroyed; }
        @Override public String note() {
            StringBuilder sb = new StringBuilder();
            for (String n; (n = notes.poll()) != null; ) sb.append(n).append(". ");
            return sb.toString().trim();
        }
    }

    private interface Doing { String go(Work w) throws Exception; }

    /** Ends what runs and begins this. */
    private synchronized void begin(String task, Doing doing) {
        Work old = work;
        if (old != null) old.stop();
        Work w = new Work(task);
        work = w;
        setStatus(w.label, true);
        thinking.execute(() -> {
            String said;
            try {
                said = doing.go(w);
            } catch (Exception e) {
                said = w.stopped() ? "Stopped." : "I lost the connection to the AI. The task is not finished.";
            }
            if (work != w) return;  // another task took over and speaks for itself
            work = null;
            rememberTurn("", said);
            tell(said);
            if ("Stopped.".equals(said)) setStatus("Stopped", false);
            speak(said);
        });
    }

    private String onPhone(String task) {
        if (task.isEmpty()) return "What should I do?";
        if (BloomHands.on == null) return "First turn on Use other apps in FULATO, under Settings, General.";
        begin(task, w -> new BloomWork(task, new BloomWork.Phone() {
            private BloomHands hands() {
                BloomHands h = BloomHands.on;
                if (h == null) throw new IllegalStateException("switched off");
                return h;
            }
            @Override public String app() { return hands().app(); }
            @Override public List<BloomWork.Item> read() { return hands().read(); }
            @Override public boolean tap(BloomWork.Item it) { return hands().tap(it); }
            @Override public boolean type(BloomWork.Item field, String text) { return hands().type(field, text); }
            @Override public boolean scroll(String where) { return hands().scroll(where); }
            @Override public boolean key(String name) { return hands().key(name); }
            @Override public boolean open(String app) { return launchInstalledApp(app); }
            @Override public void rest(long ms) { SystemClock.sleep(ms); }
        }, (system, question) -> brain.ask(w.turn, system, question, false), w).run());
        return "";
    }

    private String readNotes(JSONObject o) {
        BloomNotes n = BloomNotes.on;
        if (n == null) return "First turn on Read and answer notifications in FULATO, under Settings, General.";
        String who = o.optString("contact", "").trim();
        List<BloomNotes.Note> all = n.recent(o.optString("app", "").trim(), who, o.optString("contact_latin", "").trim());
        if (all.isEmpty()) return who.isEmpty() ? "There is nothing new." : "Nothing new from " + who + ".";
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < all.size() && i < 5; i++) sb.append(all.get(i).line()).append(". ");
        if (all.size() > 5) sb.append("And ").append(all.size() - 5).append(" more.");
        return sb.toString().trim();
    }

    private String answerNote(JSONObject o) {
        BloomNotes n = BloomNotes.on;
        String text = o.optString("message", "").trim(), who = o.optString("contact", "").trim();
        if (n == null) return "First turn on Read and answer notifications in FULATO, under Settings, General.";
        if (text.isEmpty()) return "What should I answer?";
        BloomNotes.Note to = null;
        for (BloomNotes.Note x : n.recent(o.optString("app", "").trim(), who, o.optString("contact_latin", "").trim())) if (x.answer != null) { to = x; break; }
        if (to == null) return who.isEmpty() ? "There is no message I can answer." : "I see no new message from " + who + " that I can answer.";
        BloomNotes.Note note = to;
        begin("answer " + note.title, w -> !w.ask("Send \"" + text + "\" to " + note.title + " in " + note.app + "?") ? (w.stopped() ? "Stopped." : "All right, I did not send it.")
                : BloomNotes.answer(this, note, text) ? "Sent." : "That message can no longer be answered.");
        return "";
    }

    /** A request that was not spoken here, e.g. from the PC. */
    private void typed(String text) {
        busy = true;
        setStatus("Thinking…", true);
        executor.execute(() -> {
            try {
                dispatchAiResponse(brain.ask(new PilotBrain.Turn(), systemPromptWithContext(), text));
            } catch (Exception e) {
                busy = false;
                tell("The phone could not reach its AI.");
                showBriefError("Connection error");
            }
        });
    }
    static volatile Consumer<String> fromPc;  // set just before the service is asked to do a task

    private LinearLayout askCard;
    private TextView askText;

    private void showQuestion(String q) {
        mainHandler.post(() -> {
            if (askCard == null) return;
            askText.setText(q);
            askCard.setVisibility(q.isEmpty() ? View.GONE : View.VISIBLE);
        });
    }

    private TextView askButton(String label, int color, Runnable go) {
        TextView b = new TextView(this);
        b.setText(label);
        b.setTextColor(Color.WHITE);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(dp(44));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(dp(12));
        b.setBackground(bg);
        b.setOnClickListener(v -> thinking.execute(go));
        return b;
    }

    /** The question with Yes and No, under the flower. */
    private void addAskCard() {
        askCard = new LinearLayout(this);
        askCard.setOrientation(LinearLayout.VERTICAL);
        askCard.setPadding(dp(14), dp(12), dp(14), dp(12));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(Color.argb(245, 15, 23, 42));
        bg.setCornerRadius(dp(18));
        bg.setStroke(dp(1), Color.argb(48, 255, 255, 255));
        askCard.setBackground(bg);
        askText = new TextView(this);
        askText.setTextColor(Color.parseColor("#F8FAFC"));
        askText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f);
        askText.setMaxLines(7);
        askCard.addView(askText, new LinearLayout.LayoutParams(dp(252), LinearLayout.LayoutParams.WRAP_CONTENT));
        LinearLayout row = new LinearLayout(this);
        LinearLayout.LayoutParams half = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        half.rightMargin = dp(8);
        row.addView(askButton("No", Color.parseColor("#334155"), () -> { Work w = work; if (w != null) w.answer(false); }), half);
        row.addView(askButton("Yes", Color.parseColor("#2563EB"), () -> { Work w = work; if (w != null) w.answer(true); }), new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        rowLp.topMargin = dp(12);
        askCard.addView(row, rowLp);
        askCard.setVisibility(View.GONE);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(8);
        rootLayout.addView(askCard, lp);
    }

    /** Does one thing on the phone at once and returns what to say about it. */
    private String act(String act, JSONObject obj, String reply) throws Exception {
        switch (act) {
            case "open_app": {
                String app = obj.optString("app", "").trim();
                if (!app.isEmpty() && !launchInstalledApp(app)) {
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
            case "open_chat":
            case "whatsapp_send":
            case "sms_send": {
                String app = act.equals("sms_send") ? "messages" : obj.optString("app", "whatsapp");
                return openChat(obj, app, reply);
            }
            case "on_phone":
                return onPhone(obj.optString("task", "").trim());
            case "read_notifications":
                return readNotes(obj);
            case "answer_notification":
                return answerNote(obj);
            case "call_contact":
                return callContact(obj, reply);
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
        return reply;
    }

    /** The chat with one person, by name or number, with a text ready to send if there is one. The person sends it. */
    private String openChat(JSONObject obj, String appName, String reply) {
        String app = appName.toLowerCase(Locale.US);
        String name = obj.optString("contact", "").trim(), latin = obj.optString("contact_latin", "").trim();
        String digits = obj.optString("phone", "").replaceAll("[^0-9+]", ""), text = obj.optString("message", "").trim();
        boolean sms = app.contains("message") || app.contains("sms"), telegram = app.contains("telegram");
        String shown = sms ? "messages" : telegram ? "telegram" : "whatsapp";
        if (digits.isEmpty() && !(name + latin).isEmpty()) {
            if (!contactsReady(() -> openChat(obj, appName, reply))) return contactsRefused ? noContacts(shown) : "";
            if (!sms && !telegram) {
                PilotContacts.Person p = PilotContacts.find(this, name, latin, PilotContacts.WHATSAPP, PilotContacts.WHATSAPP_BUSINESS);
                if (p != null && text.isEmpty() && show(PilotContacts.chat(p))) return reply;
                if (p != null && p.number != null) digits = "+" + p.number.replaceAll("@.*|[^0-9]", "");
            } else if (telegram) {
                PilotContacts.Person p = PilotContacts.find(this, name, latin, PilotContacts.TELEGRAM);
                if (p != null && show(PilotContacts.chat(p))) return reply;
            }
            if (digits.isEmpty()) {
                PilotContacts.Person p = PilotContacts.phone(this, name, latin);
                if (p != null && p.number != null) digits = p.number;
            }
            if (digits.isEmpty()) {
                launchInstalledApp(shown);
                String no = obj.optString("not_found", "").trim();
                return no.isEmpty() ? "I could not find " + (name.isEmpty() ? latin : name) + " in your contacts." : no;
            }
        }
        if (sms) {
            show(new Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:" + digits)).putExtra("sms_body", text));
        } else if (telegram) {
            if (digits.isEmpty() || !show(new Intent(Intent.ACTION_VIEW, Uri.parse("tg://resolve?phone=" + PilotContacts.international(this, digits))))) launchInstalledApp("telegram");
        } else if (digits.isEmpty()) {
            if (text.isEmpty()) launchInstalledApp("whatsapp"); else sendWhatsApp(text);
        } else {
            Uri chat = PilotContacts.whatsapp(PilotContacts.international(this, digits), text);
            if (!show(new Intent(Intent.ACTION_VIEW, chat).setPackage("com.whatsapp"))
                    && !show(new Intent(Intent.ACTION_VIEW, chat).setPackage("com.whatsapp.w4b"))) openUri(chat.toString());
        }
        return reply;
    }

    private String callContact(JSONObject obj, String reply) {
        String name = obj.optString("contact", "").trim(), latin = obj.optString("contact_latin", "").trim();
        if (!contactsReady(() -> callContact(obj, reply))) return contactsRefused ? noContacts("phone") : "";
        PilotContacts.Person p = PilotContacts.phone(this, name, latin);
        if (p == null || p.number == null) {
            String no = obj.optString("not_found", "").trim();
            return no.isEmpty() ? "I could not find " + (name.isEmpty() ? latin : name) + " in your contacts." : no;
        }
        show(new Intent(Intent.ACTION_DIAL, Uri.fromParts("tel", p.number, null)));
        return reply;
    }

    /** Names need the address book. The phone asks once; after a "yes" the same request goes on by itself. */
    private boolean contactsReady(Callable<String> again) {
        if (PilotContacts.allowed(this)) return true;
        if (contactsRefused) return false;
        PilotPermissionActivity.next = () -> {
            if (destroyed) return;
            contactsRefused = !PilotContacts.allowed(this);
            executor.execute(() -> { try { speak(again.call()); } catch (Exception ignored) {} });
        };
        if (!show(new Intent(this, PilotPermissionActivity.class))) contactsRefused = true;
        return false;
    }

    private String noContacts(String app) {
        launchInstalledApp(app);
        return "Allow contacts for FULATO in the phone's settings, then I can find people by name.";
    }

    private boolean show(Intent i) {
        try {
            startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            return true;
        } catch (Exception e) {
            return false;
        }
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

    private void sendWhatsApp(String message) {
        try {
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

    private static final class AppEntry {
        final String label, low, pkg;
        AppEntry(String label, String pkg) { this.label = label; this.low = label.toLowerCase(Locale.ROOT); this.pkg = pkg; }
    }

    /** Reading every app's name takes up to a second on a full phone, so it is done once, ahead of time. */
    private synchronized List<AppEntry> loadApps() {
        PackageManager pm = getPackageManager();
        List<AppEntry> list = new ArrayList<>();
        for (ResolveInfo ri : pm.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)) {
            CharSequence label = ri.loadLabel(pm);
            if (label != null && ri.activityInfo != null) list.add(new AppEntry(label.toString().trim(), ri.activityInfo.packageName));
        }
        apps = list;
        return list;
    }

    private AppEntry findApp(String query, boolean exact) {
        String raw = query == null ? "" : query.trim().toLowerCase(Locale.ROOT);
        if (raw.isEmpty()) return null;
        String q = APP_ALIASES.containsKey(raw) ? APP_ALIASES.get(raw) : raw;
        List<AppEntry> list = apps != null ? apps : loadApps();
        AppEntry best = null;
        int bestScore = exact ? 1 : 9;
        for (AppEntry a : list) {
            int score = a.low.equals(q) || a.low.equals(raw) ? 0
                    : a.low.startsWith(q) || a.low.startsWith(raw) ? 1
                    : a.low.contains(q) || a.low.contains(raw) ? 2
                    : a.pkg.toLowerCase(Locale.ROOT).contains(q.replace(" ", "")) ? 3
                    : q.length() >= 5 && PilotNames.distance(a.low, q) <= 1 ? 4 : 9;
            if (score < bestScore) { best = a; bestScore = score; }
        }
        return best;
    }

    private boolean start(AppEntry a) {
        Intent launch = getPackageManager().getLaunchIntentForPackage(a.pkg);
        return launch != null && show(launch);
    }

    private boolean launchInstalledApp(String query) {
        AppEntry a = findApp(query, false);
        if (a != null && start(a)) return true;
        loadApps();  // perhaps installed a moment ago
        a = findApp(query, false);
        return a != null && start(a);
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
        Work w = work;
        if (w != null) w.stop();
        tell("Bloom was closed on the phone.");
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
        thinking.shutdownNow();
        brain.close();
        PilotPermissionActivity.next = null;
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
        private long drawn = 0;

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
                // resting: a few pictures a second are enough, so the phone stays quick and cool
                long now = SystemClock.uptimeMillis();
                if (!active && targetLevel < 0.08f && phase < 0.9f && now - drawn < 90) return;
                drawn = now;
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
