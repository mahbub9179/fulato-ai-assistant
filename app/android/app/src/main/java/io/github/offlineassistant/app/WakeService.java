package io.github.offlineassistant.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaPlayer;
import android.media.MediaRecorder;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import android.util.Base64;
import android.util.Log;

import androidx.core.app.NotificationCompat;
import androidx.core.app.ServiceCompat;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

import javax.net.ssl.HttpsURLConnection;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayDeque;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/**
 * Hands-free listening, even when the app is closed.
 *
 * The phone only detects when someone is speaking (a light energy check) and sends that short clip to the
 * paired PC. The PC checks for the wake name ("Mahbub" or any wake name set in Settings) with Whisper, in
 * every language, and only then runs the command and returns the spoken reply, which the phone plays.
 * Audio goes only to the user's own PC.
 */
public class WakeService extends Service {
    static final String TAG = "MahbubWake";
    static final String PREFS = "mahbub_wake";
    static final String CHANNEL = "mahbub_listening";
    static final int NOTE_ID = 7;
    static volatile boolean running = false;

    private static final int RATE = 16000;
    private static final int FRAME = 480; // 30 ms

    private volatile boolean stopping = false;
    private volatile boolean playing = false;
    private volatile long followUntil = 0;
    private Thread loop;
    private PowerManager.WakeLock wakeLock;
    private final ExecutorService sender = Executors.newSingleThreadExecutor();
    private String base = "", token = "", session = "";

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        SharedPreferences p = prefs(this);
        if (intent != null && intent.hasExtra("base")) {
            String extraBase = intent.getStringExtra("base");
            String extraFp = intent.getStringExtra("fingerprint");
            p.edit().putString("base", extraBase)
                    .putString("token", intent.getStringExtra("token"))
                    .putString("session", intent.getStringExtra("session"))
                    .putString("fingerprint", extraFp == null ? "" : extraFp)
                    .putBoolean("enabled", true).apply();
            if (extraFp != null && !extraFp.isEmpty()) {
                TlsPinStore.save(this, TlsPinStore.extractHost(extraBase), extraFp);
            }
        }
        base = p.getString("base", "");
        token = p.getString("token", "");
        session = p.getString("session", "");
        if (base.isEmpty()) { stopSelf(); return START_NOT_STICKY; }

        Notification n = note("Listening for your wake word");
        int type = Build.VERSION.SDK_INT >= Build.VERSION_CODES.R ? ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE : 0;
        ServiceCompat.startForeground(this, NOTE_ID, n, type);

        if (loop == null) {
            PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
            wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "mahbub:listen");
            wakeLock.acquire();
            stopping = false;
            loop = new Thread(this::listen, "mahbub-listen");
            loop.start();
        }
        running = true;
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        stopping = true;
        running = false;
        sender.shutdownNow();
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        super.onDestroy();
    }

    // ── notification ─────────────────────────────────────────────────────────
    private Notification note(String text) {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && nm.getNotificationChannel(CHANNEL) == null) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "Listening", NotificationManager.IMPORTANCE_LOW);
            ch.setDescription("Shown while MAHBUB listens for its name");
            ch.setShowBadge(false);
            nm.createNotificationChannel(ch);
        }
        Intent open = new Intent(this, MainActivity.class).setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent pi = PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        return new NotificationCompat.Builder(this, CHANNEL)
                .setContentTitle("MAHBUB")
                .setContentText(text)
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .setOngoing(true)
                .setSilent(true)
                .setContentIntent(pi)
                .setCategory(NotificationCompat.CATEGORY_SERVICE)
                .build();
    }

    private void status(String text) {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        try { nm.notify(NOTE_ID, note(text)); } catch (SecurityException ignored) { }
    }

    // ── microphone loop with a light voice-activity check ───────────────────
    private void listen() {
        int min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        AudioRecord rec;
        try {
            rec = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT, Math.max(min, RATE * 2));
            rec.startRecording();
        } catch (SecurityException | IllegalStateException e) {
            Log.e(TAG, "microphone unavailable", e);
            status("Microphone unavailable. Open the app to allow it.");
            return;
        }
        short[] buf = new short[FRAME];
        ArrayDeque<short[]> pre = new ArrayDeque<>();
        ByteArrayOutputStream utt = null;
        double floor = 300;
        int voiced = 0, silent = 0, frames = 0;
        while (!stopping) {
            int n = rec.read(buf, 0, FRAME);
            if (n <= 0) continue;
            if (playing) { utt = null; voiced = 0; pre.clear(); continue; } // never listen to our own voice
            double rms = rms(buf, n);
            if (utt == null) {
                if (rms < floor * 2) floor = floor * 0.995 + rms * 0.005;
                if (rms > Math.max(floor * 3, 450)) {
                    if (++voiced >= 3) {
                        utt = new ByteArrayOutputStream();
                        for (short[] f : pre) write(utt, f, f.length);
                        write(utt, buf, n);
                        silent = 0; frames = pre.size() + 1;
                    }
                } else voiced = 0;
                pre.addLast(buf.clone());
                if (pre.size() > 12) pre.removeFirst();
            } else {
                write(utt, buf, n);
                frames++;
                silent = rms < Math.max(floor * 2, 350) ? silent + 1 : 0;
                if (silent > 25 || frames > 400) {            // 0.75 s pause, or 12 s max
                    final byte[] pcm = utt.toByteArray();
                    utt = null; voiced = 0; pre.clear();
                    if (frames - silent > 12) sender.execute(() -> send(pcm)); // ignore clicks under ~0.35 s
                }
            }
        }
        try { rec.stop(); } catch (Exception ignored) { }
        rec.release();
    }

    private static double rms(short[] b, int n) {
        double s = 0;
        for (int i = 0; i < n; i++) s += (double) b[i] * b[i];
        return Math.sqrt(s / n);
    }

    private static void write(ByteArrayOutputStream out, short[] b, int n) {
        ByteBuffer bb = ByteBuffer.allocate(n * 2).order(ByteOrder.LITTLE_ENDIAN);
        for (int i = 0; i < n; i++) bb.putShort(b[i]);
        out.write(bb.array(), 0, n * 2);
    }

    private static byte[] wav(byte[] pcm) {
        ByteBuffer h = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN);
        h.put("RIFF".getBytes()).putInt(36 + pcm.length).put("WAVE".getBytes()).put("fmt ".getBytes())
                .putInt(16).putShort((short) 1).putShort((short) 1).putInt(RATE).putInt(RATE * 2)
                .putShort((short) 2).putShort((short) 16).put("data".getBytes()).putInt(pcm.length);
        byte[] out = new byte[44 + pcm.length];
        System.arraycopy(h.array(), 0, out, 0, 44);
        System.arraycopy(pcm, 0, out, 44, pcm.length);
        return out;
    }

    // ── talk to the PC ───────────────────────────────────────────────────────
    private void send(byte[] pcm) {
        boolean follow = System.currentTimeMillis() < followUntil;
        try {
            String boundary = "----mahbub" + System.nanoTime();
            HttpURLConnection c = (HttpURLConnection) new URL(base + "/api/voice").openConnection();
            if (c instanceof HttpsURLConnection) {
                TlsPinStore.applyToConnection(this, (HttpsURLConnection) c);
            }
            c.setConnectTimeout(4000);
            c.setReadTimeout(120000);
            c.setDoOutput(true);
            c.setRequestMethod("POST");
            c.setRequestProperty("X-Token", token);
            c.setRequestProperty("X-Session", session);
            c.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);
            try (OutputStream o = c.getOutputStream()) {
                field(o, boundary, "speak", "true");
                field(o, boundary, "wake", "true");
                field(o, boundary, "follow", follow ? "true" : "false");
                o.write(("--" + boundary + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"voice.wav\"\r\n"
                        + "Content-Type: audio/wav\r\n\r\n").getBytes());
                o.write(wav(pcm));
                o.write(("\r\n--" + boundary + "--\r\n").getBytes());
            }
            int code = c.getResponseCode();
            if (code == 401) { status("Signed out or pair code changed. Open the app to sign in again."); return; }
            if (code != 200) { status("PC not reachable. Still listening."); return; }
            JSONObject r = new JSONObject(read(c.getInputStream()));
            if (!r.optBoolean("wake", false)) return;
            followUntil = r.optBoolean("listen", false) ? System.currentTimeMillis() + 9000 : 0;
            String heard = r.optString("heard", "");
            if (!heard.isEmpty()) status("Heard: " + heard);
            String audio = r.optString("audio", "");
            if (!audio.isEmpty() && !"null".equals(audio)) play(Base64.decode(audio, Base64.DEFAULT));
            if (r.optBoolean("listen", false)) followUntil = System.currentTimeMillis() + 8000; // after "Yes?"
            status("Listening for your wake word");
        } catch (Exception e) {
            Log.w(TAG, "send failed: " + e);
            status("PC not reachable. Still listening.");
        }
    }

    private static void field(OutputStream o, String b, String name, String value) throws Exception {
        o.write(("--" + b + "\r\nContent-Disposition: form-data; name=\"" + name + "\"\r\n\r\n" + value + "\r\n").getBytes());
    }

    private static String read(InputStream in) throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] b = new byte[8192];
        int n;
        while ((n = in.read(b)) > 0) out.write(b, 0, n);
        return out.toString("UTF-8");
    }

    private void play(byte[] data) {
        playing = true;
        MediaPlayer mp = new MediaPlayer();
        try {
            File f = new File(getCacheDir(), "reply.wav");
            try (FileOutputStream o = new FileOutputStream(f)) { o.write(data); }
            CountDownLatch done = new CountDownLatch(1);
            mp.setDataSource(f.getAbsolutePath());
            mp.setOnCompletionListener(m -> done.countDown());
            mp.setOnErrorListener((m, w, x) -> { done.countDown(); return true; });
            mp.prepare();
            mp.start();
            done.await(120, TimeUnit.SECONDS);
            Thread.sleep(250); // let the room echo fade
        } catch (Exception e) {
            Log.w(TAG, "play failed: " + e);
        } finally {
            mp.release();
            playing = false;
        }
    }
}
