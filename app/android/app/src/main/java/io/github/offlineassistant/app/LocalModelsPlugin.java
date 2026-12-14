package io.github.offlineassistant.app;

import android.app.ActivityManager;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.StatFs;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.google.mediapipe.tasks.genai.llminference.LlmInference;
import com.google.mediapipe.tasks.genai.llminference.LlmInferenceSession;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Native Android hardware compatibility inspection & resumable HTTPS model downloader
 * for FULATO Local AI Models. Stores verified model files strictly inside
 * Context.getFilesDir()/local_models/ (never inside the APK, never outside app storage).
 */
@CapacitorPlugin(name = "LocalModels")
public class LocalModelsPlugin extends Plugin {
    private static final String PREFS_NAME = "fulato_local_models";
    private static final String KEY_ACTIVE_ID = "active_model_id";
    private static final String KEY_OFFLINE_MODE = "offline_mode";
    private static final long MIN_RAM_BYTES = 3400L * 1024L * 1024L;       // ~4 GB physical RAM (supports entry-level & flagship Android phones)
    private static final long MIN_STORAGE_BYTES = 4L * 1024L * 1024L * 1024L; // 4 GB floor (per-model checks enforce exact download + reserve)
    private static final Set<String> ALLOWED_HOSTS = new HashSet<>(Arrays.asList(
            "huggingface.co", "cdn-lfs.hf.co", "cdn-lfs-us-1.hf.co", "cdn-lfs-eu-1.hf.co",
            "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"
    ));

    private final ConcurrentHashMap<String, AtomicBoolean> activeCancel = new ConcurrentHashMap<>();
    private final Object runtimeLock = new Object();
    private volatile LlmInference llmInference = null;
    private volatile String loadedFilename = "";

    private File modelsDir() {
        File dir = new File(getContext().getFilesDir(), "local_models");
        if (!dir.exists()) {
            dir.mkdirs();
        }
        return dir;
    }

    private static boolean isSafeFilename(String name) {
        return name != null && name.matches("^[A-Za-z0-9._-]{3,120}$") && !name.contains("..");
    }

    private static boolean isAllowedUrl(String raw) {
        try {
            URL u = new URL(raw);
            if (!"https".equalsIgnoreCase(u.getProtocol())) return false;
            String host = u.getHost() == null ? "" : u.getHost().toLowerCase();
            if (ALLOWED_HOSTS.contains(host)) return true;
            return host.endsWith(".huggingface.co") || host.endsWith(".hf.co");
        } catch (Exception e) {
            return false;
        }
    }

    @PluginMethod
    public void getDeviceInfo(PluginCall call) {
        Context ctx = getContext();
        ActivityManager am = (ActivityManager) ctx.getSystemService(Context.ACTIVITY_SERVICE);
        ActivityManager.MemoryInfo mi = new ActivityManager.MemoryInfo();
        if (am != null) {
            am.getMemoryInfo(mi);
        }
        StatFs sf = new StatFs(ctx.getFilesDir().getAbsolutePath());
        long totalStorage = sf.getTotalBytes();
        long availStorage = sf.getAvailableBytes();
        String[] abis = Build.SUPPORTED_ABIS != null ? Build.SUPPORTED_ABIS : new String[0];
        String primaryAbi = abis.length > 0 ? abis[0] : "unknown";
        boolean arm64 = false;
        for (String a : abis) {
            if ("arm64-v8a".equalsIgnoreCase(a)) arm64 = true;
        }

        JSArray abiArr = new JSArray();
        for (String a : abis) abiArr.put(a);

        JSObject r = new JSObject();
        r.put("totalRamBytes", mi.totalMem);
        r.put("availRamBytes", mi.availMem);
        r.put("lowMemory", mi.lowMemory);
        r.put("totalStorageBytes", totalStorage);
        r.put("availStorageBytes", availStorage);
        r.put("primaryAbi", primaryAbi);
        r.put("supportedAbis", abiArr);
        r.put("isArm64", arm64);
        r.put("cpuCores", Runtime.getRuntime().availableProcessors());
        r.put("sdkInt", Build.VERSION.SDK_INT);
        r.put("androidRelease", Build.VERSION.RELEASE != null ? Build.VERSION.RELEASE : "");
        r.put("deviceModel", (Build.MANUFACTURER != null ? Build.MANUFACTURER + " " : "") + (Build.MODEL != null ? Build.MODEL : ""));
        r.put("meetsMinRam", mi.totalMem >= MIN_RAM_BYTES);
        r.put("meetsMinStorage", availStorage >= MIN_STORAGE_BYTES);
        call.resolve(r);
    }

    @PluginMethod
    public void listDownloaded(PluginCall call) {
        File dir = modelsDir();
        File[] files = dir.listFiles();
        JSArray arr = new JSArray();
        long totalUsed = 0L;
        if (files != null) {
            for (File f : files) {
                if (!f.isFile() || f.getName().endsWith(".part")) continue;
                totalUsed += f.length();
                JSObject item = new JSObject();
                item.put("filename", f.getName());
                item.put("sizeBytes", f.length());
                item.put("updatedAt", f.lastModified());
                arr.put(item);
            }
        }
        JSObject r = new JSObject();
        r.put("files", arr);
        r.put("totalUsedBytes", totalUsed);
        call.resolve(r);
    }

    @PluginMethod
    public void downloadModel(PluginCall call) {
        final String id = call.getString("id", "");
        final String urlStr = call.getString("url", "");
        final String filename = call.getString("filename", "");
        final String expectedSha = call.getString("sha256", "").trim().toLowerCase();
        final String authToken = call.getString("authToken", "").trim();

        if (id.isEmpty() || !isSafeFilename(filename) || !isAllowedUrl(urlStr)) {
            call.reject("Invalid model download request or untrusted host.");
            return;
        }
        if (activeCancel.containsKey(id)) {
            call.reject("This model is already downloading.");
            return;
        }

        final AtomicBoolean cancelled = new AtomicBoolean(false);
        activeCancel.put(id, cancelled);
        call.resolve(new JSObject().put("started", true));

        new Thread(() -> {
            File dir = modelsDir();
            File part = new File(dir, filename + ".part");
            File dest = new File(dir, filename);
            HttpURLConnection conn = null;
            try {
                long existing = part.exists() ? part.length() : 0L;
                String currentUrl = urlStr;
                int code = 0;
                for (int hop = 0; hop < 6; hop++) {
                    if (!isAllowedUrl(currentUrl)) {
                        emitProgress(id, "error", existing, 0L, 0L, "Blocked untrusted redirect host.");
                        return;
                    }
                    URL url = new URL(currentUrl);
                    conn = (HttpURLConnection) url.openConnection();
                    conn.setInstanceFollowRedirects(false);
                    conn.setConnectTimeout(15000);
                    conn.setReadTimeout(30000);
                    conn.setRequestProperty("User-Agent", "FULATO-Android/1.2");
                    if (!authToken.isEmpty() && "huggingface.co".equalsIgnoreCase(url.getHost())) {
                        conn.setRequestProperty("Authorization", "Bearer " + authToken);
                    }
                    if (existing > 0L) {
                        conn.setRequestProperty("Range", "bytes=" + existing + "-");
                    }
                    code = conn.getResponseCode();
                    if (code == HttpURLConnection.HTTP_MOVED_PERM || code == HttpURLConnection.HTTP_MOVED_TEMP
                            || code == 303 || code == 307 || code == 308) {
                        String loc = conn.getHeaderField("Location");
                        conn.disconnect();
                        conn = null;
                        if (loc == null || loc.isEmpty()) {
                            emitProgress(id, "error", existing, 0L, 0L, "Empty redirect response.");
                            return;
                        }
                        currentUrl = new URL(url, loc).toString();
                        continue;
                    }
                    break;
                }
                if (conn == null) {
                    emitProgress(id, "error", existing, 0L, 0L, "Too many redirects.");
                    return;
                }
                if (code == HttpURLConnection.HTTP_UNAUTHORIZED || code == HttpURLConnection.HTTP_FORBIDDEN) {
                    emitProgress(id, "error", existing, 0L, 0L,
                            "This gated model requires accepting Google's Gemma Terms of Use on huggingface.co and entering a free Hugging Face access token.");
                    return;
                }
                boolean resumed = (code == HttpURLConnection.HTTP_PARTIAL);
                if (!resumed && code != HttpURLConnection.HTTP_OK) {
                    emitProgress(id, "error", existing, 0L, 0L, "HTTP " + code);
                    return;
                }
                if (!resumed) {
                    existing = 0L;
                }
                long contentLen = conn.getContentLengthLong();
                long total = contentLen > 0 ? (resumed ? existing + contentLen : contentLen) : 0L;

                StatFs sf = new StatFs(dir.getAbsolutePath());
                long needed = total > existing ? (total - existing) + (512L * 1024L * 1024L) : (1024L * 1024L * 1024L);
                if (sf.getAvailableBytes() < needed) {
                    emitProgress(id, "error", existing, total, 0L, "Insufficient free storage space.");
                    return;
                }

                long downloaded = existing;
                long lastEmit = System.currentTimeMillis();
                long lastBytes = downloaded;

                try (InputStream in = conn.getInputStream();
                     FileOutputStream out = new FileOutputStream(part, resumed)) {
                    byte[] buf = new byte[65536];
                    int n;
                    while ((n = in.read(buf)) != -1) {
                        if (cancelled.get()) {
                            emitProgress(id, "paused", downloaded, total, 0L, "Paused");
                            return;
                        }
                        out.write(buf, 0, n);
                        downloaded += n;
                        long now = System.currentTimeMillis();
                        if (now - lastEmit >= 500) {
                            long dt = Math.max(1L, now - lastEmit);
                            long bps = ((downloaded - lastBytes) * 1000L) / dt;
                            emitProgress(id, "downloading", downloaded, total, bps, "");
                            lastEmit = now;
                            lastBytes = downloaded;
                        }
                    }
                    out.flush();
                }

                if (!expectedSha.isEmpty()) {
                    emitProgress(id, "verifying", downloaded, total, 0L, "Verifying SHA-256 checksum...");
                    String actual = sha256(part);
                    if (!expectedSha.equalsIgnoreCase(actual)) {
                        part.delete();
                        emitProgress(id, "error", 0L, total, 0L, "Checksum verification failed; incomplete file removed.");
                        return;
                    }
                }

                if (dest.exists()) dest.delete();
                if (!part.renameTo(dest)) {
                    emitProgress(id, "error", downloaded, total, 0L, "Could not finalize downloaded model file.");
                    return;
                }
                emitProgress(id, "completed", downloaded, total > 0 ? total : downloaded, 0L, "");
            } catch (Exception e) {
                emitProgress(id, "error", part.exists() ? part.length() : 0L, 0L, 0L, e.getMessage() != null ? e.getMessage() : "Download failed");
            } finally {
                if (conn != null) conn.disconnect();
                activeCancel.remove(id);
            }
        }).start();
    }

    @PluginMethod
    public void pauseDownload(PluginCall call) {
        String id = call.getString("id", "");
        AtomicBoolean flag = activeCancel.get(id);
        if (flag != null) flag.set(true);
        call.resolve();
    }

    @PluginMethod
    public void cancelDownload(PluginCall call) {
        String id = call.getString("id", "");
        String filename = call.getString("filename", "");
        AtomicBoolean flag = activeCancel.get(id);
        if (flag != null) flag.set(true);
        if (isSafeFilename(filename)) {
            File part = new File(modelsDir(), filename + ".part");
            if (part.exists()) part.delete();
        }
        call.resolve();
    }

    @PluginMethod
    public void deleteModel(PluginCall call) {
        String filename = call.getString("filename", "");
        if (!isSafeFilename(filename)) {
            call.reject("Invalid filename");
            return;
        }
        File target = new File(modelsDir(), filename);
        File part = new File(modelsDir(), filename + ".part");
        synchronized (runtimeLock) {
            if (filename.equals(loadedFilename) && llmInference != null) {
                try { llmInference.close(); } catch (Exception ignored) {}
                llmInference = null;
                loadedFilename = "";
            }
        }
        boolean ok = true;
        if (target.exists()) ok = target.delete();
        if (part.exists()) part.delete();
        call.resolve(new JSObject().put("deleted", ok));
    }

    @PluginMethod
    public void getPrefs(PluginCall call) {
        SharedPreferences p = getContext().getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        JSObject r = new JSObject();
        r.put("activeModelId", p.getString(KEY_ACTIVE_ID, ""));
        r.put("offlineMode", p.getBoolean(KEY_OFFLINE_MODE, false));
        call.resolve(r);
    }

    @PluginMethod
    public void setPrefs(PluginCall call) {
        SharedPreferences.Editor ed = getContext().getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE).edit();
        if (call.hasOption("activeModelId")) {
            ed.putString(KEY_ACTIVE_ID, call.getString("activeModelId", ""));
        }
        if (call.hasOption("offlineMode")) {
            ed.putBoolean(KEY_OFFLINE_MODE, Boolean.TRUE.equals(call.getBoolean("offlineMode", false)));
        }
        ed.apply();
        call.resolve(new JSObject().put("ok", true));
    }

    @PluginMethod
    public void getRuntimeStatus(PluginCall call) {
        JSObject r = new JSObject();
        r.put("loaded", llmInference != null);
        r.put("filename", loadedFilename != null ? loadedFilename : "");
        call.resolve(r);
    }

    @PluginMethod
    public void unloadModel(PluginCall call) {
        synchronized (runtimeLock) {
            if (llmInference != null) {
                try { llmInference.close(); } catch (Exception ignored) {}
                llmInference = null;
            }
            loadedFilename = "";
        }
        call.resolve(new JSObject().put("unloaded", true));
    }

    @PluginMethod
    public void loadModel(PluginCall call) {
        final String filename = call.getString("filename", "");
        final int maxTokens = Math.max(256, Math.min(2048, call.getInt("maxTokens", 1024)));
        if (!isSafeFilename(filename)) {
            call.reject("Invalid model filename.");
            return;
        }
        final File modelFile = new File(modelsDir(), filename);
        if (!modelFile.exists() || !modelFile.isFile()) {
            call.reject("Model file is not downloaded yet.");
            return;
        }
        if (!filename.toLowerCase().endsWith(".task")) {
            call.reject("This file is an older format (.gguf). Please delete it and download the updated LiteRT (.task) model in Local Models.");
            return;
        }
        new Thread(() -> {
            long t0 = System.currentTimeMillis();
            synchronized (runtimeLock) {
                if (llmInference != null && filename.equals(loadedFilename)) {
                    JSObject r = new JSObject();
                    r.put("ok", true);
                    r.put("filename", filename);
                    r.put("ms", 0);
                    call.resolve(r);
                    return;
                }
                if (llmInference != null) {
                    try { llmInference.close(); } catch (Exception ignored) {}
                    llmInference = null;
                    loadedFilename = "";
                    System.gc();
                }
                // Guard against Android OOM process kill on large 1.5B+ models
                try {
                    ActivityManager am = (ActivityManager) getContext().getSystemService(Context.ACTIVITY_SERVICE);
                    if (am != null && modelFile.length() > 900L * 1024L * 1024L) {
                        ActivityManager.MemoryInfo mi = new ActivityManager.MemoryInfo();
                        am.getMemoryInfo(mi);
                        if (mi.lowMemory || mi.availMem < 1500L * 1024L * 1024L) {
                            call.reject("Not enough free RAM right now for this 1.5B model. Close background apps or use the fast 0.5B model.");
                            return;
                        }
                    }
                } catch (Exception ignored) {}
                try {
                    LlmInference engine = null;
                    String backendUsed = "CPU";
                    // Use CPU backend first: MediaPipe INT8 Qwen2.5 .task bundles are 100% accurate on ARM64 CPU
                    // and avoid Mali/Adreno GPU delegate corruption (garbled tokens) and native GPU OOM crashes.
                    try {
                        LlmInference.LlmInferenceOptions cpuOpts = LlmInference.LlmInferenceOptions.builder()
                                .setModelPath(modelFile.getAbsolutePath())
                                .setMaxTokens(Math.min(maxTokens, 512))
                                .setMaxTopK(40)
                                .setPreferredBackend(LlmInference.Backend.CPU)
                                .build();
                        engine = LlmInference.createFromOptions(getContext(), cpuOpts);
                    } catch (Throwable cpuErr) {
                        backendUsed = "Default";
                        LlmInference.LlmInferenceOptions defaultOpts = LlmInference.LlmInferenceOptions.builder()
                                .setModelPath(modelFile.getAbsolutePath())
                                .setMaxTokens(Math.min(maxTokens, 512))
                                .build();
                        engine = LlmInference.createFromOptions(getContext(), defaultOpts);
                    }
                    llmInference = engine;
                    loadedFilename = filename;
                    JSObject r = new JSObject();
                    r.put("ok", true);
                    r.put("filename", filename);
                    r.put("backend", backendUsed);
                    r.put("ms", System.currentTimeMillis() - t0);
                    call.resolve(r);
                } catch (OutOfMemoryError oom) {
                    llmInference = null;
                    loadedFilename = "";
                    call.reject("Not enough free RAM to load this model. Close other apps or use the smaller 0.5B model.");
                } catch (Throwable t) {
                    llmInference = null;
                    loadedFilename = "";
                    call.reject("Could not initialize model: " + (t.getMessage() != null ? t.getMessage() : t.getClass().getSimpleName()));
                }
            }
        }).start();
    }

    @PluginMethod
    public void generate(PluginCall call) {
        final String prompt = call.getString("prompt", "").trim();
        if (prompt.isEmpty()) {
            call.reject("Empty prompt.");
            return;
        }
        final LlmInference engine = llmInference;
        if (engine == null) {
            call.reject("No local model is loaded. Open Local Models and tap Load on a downloaded model.");
            return;
        }
        new Thread(() -> {
            long t0 = System.currentTimeMillis();
            try {
                String out;
                synchronized (runtimeLock) {
                    if (llmInference == null) {
                        call.reject("Local model was unloaded.");
                        return;
                    }
                    try {
                        LlmInferenceSession.LlmInferenceSessionOptions sessOpts =
                                LlmInferenceSession.LlmInferenceSessionOptions.builder()
                                        .setTopK(40)
                                        .setTopP(0.9f)
                                        .setTemperature(0.6f)
                                        .build();
                        try (LlmInferenceSession session = LlmInferenceSession.createFromOptions(llmInference, sessOpts)) {
                            session.addQueryChunk(prompt);
                            out = session.generateResponse();
                        }
                    } catch (Throwable sessErr) {
                        out = llmInference.generateResponse(prompt);
                    }
                }
                JSObject r = new JSObject();
                r.put("text", out != null ? out.trim() : "");
                r.put("filename", loadedFilename);
                r.put("ms", System.currentTimeMillis() - t0);
                call.resolve(r);
            } catch (OutOfMemoryError oom) {
                call.reject("Low memory during offline generation. Try a shorter message or the 0.5B model.");
            } catch (Throwable t) {
                call.reject("Offline inference failed: " + (t.getMessage() != null ? t.getMessage() : t.getClass().getSimpleName()));
            }
        }).start();
    }

    private void emitProgress(String id, String state, long downloaded, long total, long bps, String message) {
        JSObject evt = new JSObject();
        evt.put("id", id);
        evt.put("state", state);
        evt.put("downloadedBytes", downloaded);
        evt.put("totalBytes", total);
        evt.put("speedBps", bps);
        evt.put("message", message);
        notifyListeners("downloadProgress", evt);
    }

    private static String sha256(File f) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        try (FileInputStream in = new FileInputStream(f)) {
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) != -1) md.update(buf, 0, n);
        }
        StringBuilder sb = new StringBuilder();
        for (byte b : md.digest()) sb.append(String.format("%02x", b));
        return sb.toString();
    }
}
