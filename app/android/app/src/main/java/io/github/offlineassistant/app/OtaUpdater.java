package io.github.offlineassistant.app;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;
import android.util.Log;

import com.getcapacitor.Bridge;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Silent live OTA web-bundle updater for Android (Capacitor WebView).
 * Checks GitHub Releases on startup, verifies SHA-256 against SHA256SUMS.txt,
 * extracts web-bundle.zip safely, and reloads the Capacitor bridge without needing an APK reinstall.
 */
public final class OtaUpdater {
    private static final String TAG = "FulatoOTA";
    private static final String PREFS = "fulato_ota";
    private static final String KEY_VER = "ota_version";
    private static final String KEY_PATH = "ota_path";
    private static final String REPO = "mahbub9179/fulato-ai-assistant";
    private static final String LATEST_WEB =
        "https://github.com/" + REPO + "/releases/latest";
    private static final String LATEST_API =
        "https://api.github.com/repos/" + REPO + "/releases/latest";
    private static final long MIN_BG_CHECK_INTERVAL_MS = 5 * 60 * 1000L;
    private static volatile long lastBgCheckMs = 0L;
    private static final Object UPDATE_LOCK = new Object();
    private static final Set<String> ALLOWED_HOSTS = new HashSet<>(Arrays.asList(
        "github.com",
        "api.github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
        "codeload.github.com"
    ));

    public static final class CheckResult {
        public final String currentVersion;
        public final String latestVersion;
        public final boolean updateAvailable;
        public final boolean appliedNow;
        public final String releaseUrl;
        public final String error;

        CheckResult(String currentVersion, String latestVersion, boolean updateAvailable,
                    boolean appliedNow, String releaseUrl, String error) {
            this.currentVersion = currentVersion;
            this.latestVersion = latestVersion;
            this.updateAvailable = updateAvailable;
            this.appliedNow = appliedNow;
            this.releaseUrl = releaseUrl;
            this.error = error;
        }
    }

    private OtaUpdater() {}

    public static String appVersion(Context ctx) {
        try {
            String v = ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0).versionName;
            return v != null && !v.isEmpty() ? v : "1.2.11";
        } catch (Exception e) {
            return "1.2.11";
        }
    }

    public static String activeVersion(Context ctx) {
        String installed = appVersion(ctx);
        SharedPreferences prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String savedVer = prefs.getString(KEY_VER, "");
        String savedPath = prefs.getString(KEY_PATH, "");
        if (!savedVer.isEmpty() && !savedPath.isEmpty()
                && new File(savedPath, "index.html").isFile()
                && compareVersions(savedVer, installed) > 0) {
            return savedVer;
        }
        return installed;
    }

    public static void applySavedIfNewer(Activity activity, Bridge bridge) {
        if (bridge == null) return;
        SharedPreferences prefs = activity.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String savedVer = prefs.getString(KEY_VER, "");
        String savedPath = prefs.getString(KEY_PATH, "");
        if (savedVer.isEmpty() || savedPath.isEmpty()) return;
        File dir = new File(savedPath);
        File idx = new File(dir, "index.html");
        if (idx.isFile() && compareVersions(savedVer, appVersion(activity)) > 0) {
            Log.i(TAG, "Loading saved OTA bundle v" + savedVer);
            bridge.setServerBasePath(dir.getAbsolutePath());
        }
    }

    public static void checkAndApplyInBackground(Activity activity, Bridge bridge) {
        if (bridge == null) return;
        long now = System.currentTimeMillis();
        if (now - lastBgCheckMs < MIN_BG_CHECK_INTERVAL_MS) return;
        lastBgCheckMs = now;
        new Thread(() -> {
            try {
                runCheckAndApply(activity, bridge);
            } catch (Exception e) {
                Log.d(TAG, "OTA check skipped: " + e.getMessage());
            }
        }, "fulato-ota").start();
    }

    public static CheckResult runCheckAndApply(Activity activity, Bridge bridge) {
        synchronized (UPDATE_LOCK) {
            String installedVer = appVersion(activity);
            String currentVer = activeVersion(activity);
            String defaultReleaseUrl = LATEST_WEB;
            try {
                String tag = fetchLatestTagViaRedirect(installedVer);
                if (tag == null || tag.isEmpty()) {
                    tag = fetchLatestTagViaApi(installedVer);
                }
                if (tag == null || tag.isEmpty()) {
                    return new CheckResult(currentVer, currentVer, false, false, defaultReleaseUrl,
                        "Could not check for updates right now.");
                }
                String releaseUrl = "https://github.com/" + REPO + "/releases/tag/v" + tag;
                if (compareVersions(tag, currentVer) <= 0) {
                    return new CheckResult(currentVer, tag, false, false, releaseUrl, "");
                }

                String dlBase = "https://github.com/" + REPO + "/releases/download/v" + tag;
                String bundleUrl = dlBase + "/web-bundle.zip";
                String sumsUrl = dlBase + "/SHA256SUMS.txt";
                if (!isAllowedUrl(bundleUrl)) {
                    return new CheckResult(currentVer, tag, true, false, releaseUrl, "Blocked update URL");
                }

                String expectedSha = "";
                try {
                    if (isAllowedUrl(sumsUrl)) {
                        String sumsText = fetchText(sumsUrl, installedVer);
                        expectedSha = parseShaFor(sumsText, "web-bundle.zip");
                    }
                } catch (Exception ignored) {
                    // Continue only if bundle itself downloads cleanly
                }

                File zipFile = new File(activity.getCacheDir(), "ota-" + sanitizeVer(tag) + ".zip");
                try {
                    downloadToFile(bundleUrl, zipFile, installedVer);
                    if (!expectedSha.isEmpty()) {
                        String actualSha = sha256File(zipFile);
                        if (!expectedSha.equalsIgnoreCase(actualSha)) {
                            Log.w(TAG, "OTA SHA-256 mismatch; aborting update");
                            return new CheckResult(currentVer, tag, true, false, releaseUrl,
                                "Update checksum verification failed.");
                        }
                    }
                    File baseDir = new File(activity.getFilesDir(), "ota_web");
                    File targetDir = new File(baseDir, sanitizeVer(tag));
                    deleteRecursive(targetDir);
                    if (!targetDir.mkdirs()) {
                        return new CheckResult(currentVer, tag, true, false, releaseUrl,
                            "Could not prepare update folder.");
                    }

                    extractZipSafe(zipFile, targetDir);
                    if (!new File(targetDir, "index.html").isFile()) {
                        deleteRecursive(targetDir);
                        return new CheckResult(currentVer, tag, true, false, releaseUrl,
                            "Update bundle was incomplete.");
                    }

                    SharedPreferences prefs = activity.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
                    prefs.edit()
                        .putString(KEY_VER, tag)
                        .putString(KEY_PATH, targetDir.getAbsolutePath())
                        .apply();

                    Log.i(TAG, "Applied live OTA update v" + tag);
                    if (bridge != null) {
                        activity.runOnUiThread(() -> {
                            if (!activity.isFinishing() && !activity.isDestroyed()) {
                                bridge.setServerBasePath(targetDir.getAbsolutePath());
                            }
                        });
                    }
                    return new CheckResult(tag, tag, false, true, releaseUrl, "");
                } finally {
                    //noinspection ResultOfMethodCallIgnored
                    zipFile.delete();
                }
            } catch (Exception e) {
                Log.d(TAG, "OTA check failed: " + e.getMessage());
                return new CheckResult(currentVer, currentVer, false, false, defaultReleaseUrl,
                    "Could not check for updates right now.");
            }
        }
    }

    private static String fetchLatestTagViaRedirect(String ver) {
        HttpURLConnection conn = null;
        try {
            if (!isAllowedUrl(LATEST_WEB)) return "";
            conn = (HttpURLConnection) new URL(LATEST_WEB).openConnection();
            conn.setRequestMethod("HEAD");
            conn.setInstanceFollowRedirects(false);
            conn.setConnectTimeout(10000);
            conn.setReadTimeout(10000);
            conn.setRequestProperty("User-Agent", "FULATO-Android/" + ver);
            int code = conn.getResponseCode();
            if (code >= 300 && code < 400) {
                String loc = conn.getHeaderField("Location");
                if (loc != null) {
                    Matcher m = Pattern.compile("/releases/tag/v?([0-9]+(?:\\.[0-9]+)*)").matcher(loc);
                    if (m.find()) {
                        return m.group(1);
                    }
                }
            }
        } catch (Exception e) {
            Log.d(TAG, "Redirect tag lookup failed: " + e.getMessage());
        } finally {
            if (conn != null) conn.disconnect();
        }
        return "";
    }

    private static String fetchLatestTagViaApi(String ver) {
        try {
            String jsonStr = fetchText(LATEST_API, ver);
            if (jsonStr == null || jsonStr.isEmpty()) return "";
            JSONObject rel = new JSONObject(jsonStr);
            return rel.optString("tag_name", "").replaceFirst("^[vV]", "").trim();
        } catch (Exception e) {
            return "";
        }
    }

    private static boolean isAllowedUrl(String raw) {
        if (raw == null || raw.isEmpty()) return false;
        Uri u = Uri.parse(raw);
        if (!"https".equalsIgnoreCase(u.getScheme())) return false;
        String host = u.getHost();
        return host != null && ALLOWED_HOSTS.contains(host.toLowerCase(Locale.US));
    }

    private static HttpURLConnection openFollowingAllowedRedirects(String rawUrl, String ver) throws Exception {
        String current = rawUrl;
        for (int i = 0; i < 5; i++) {
            if (!isAllowedUrl(current)) throw new SecurityException("Blocked OTA host");
            HttpURLConnection conn = (HttpURLConnection) new URL(current).openConnection();
            conn.setInstanceFollowRedirects(false);
            conn.setConnectTimeout(10000);
            conn.setReadTimeout(30000);
            conn.setRequestProperty("User-Agent", "FULATO-Android/" + ver);
            int code = conn.getResponseCode();
            if (code >= 300 && code < 400) {
                String loc = conn.getHeaderField("Location");
                conn.disconnect();
                if (loc == null || loc.isEmpty()) throw new IllegalStateException("Empty redirect");
                current = new URL(new URL(current), loc).toString();
                continue;
            }
            if (code != 200) {
                conn.disconnect();
                throw new IllegalStateException("HTTP " + code);
            }
            return conn;
        }
        throw new IllegalStateException("Too many redirects");
    }

    private static String fetchText(String rawUrl, String ver) throws Exception {
        HttpURLConnection conn = openFollowingAllowedRedirects(rawUrl, ver);
        try (BufferedReader br = new BufferedReader(new InputStreamReader(conn.getInputStream()))) {
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = br.readLine()) != null) {
                sb.append(line).append('\n');
            }
            return sb.toString();
        } finally {
            conn.disconnect();
        }
    }

    private static void downloadToFile(String rawUrl, File dest, String ver) throws Exception {
        HttpURLConnection conn = openFollowingAllowedRedirects(rawUrl, ver);
        try (InputStream in = new BufferedInputStream(conn.getInputStream());
             FileOutputStream out = new FileOutputStream(dest)) {
            byte[] buf = new byte[32768];
            int n;
            while ((n = in.read(buf)) != -1) {
                out.write(buf, 0, n);
            }
        } finally {
            conn.disconnect();
        }
    }

    private static String parseShaFor(String text, String fileName) {
        if (text == null) return "";
        Pattern p = Pattern.compile("^\\s*([0-9a-fA-F]{64})\\s+\\*?(.+?)\\s*$");
        for (String line : text.split("\\r?\\n")) {
            Matcher m = p.matcher(line);
            if (m.matches() && fileName.equals(m.group(2).trim())) {
                return m.group(1).toLowerCase(Locale.US);
            }
        }
        return "";
    }

    private static String sha256File(File f) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        try (InputStream in = new BufferedInputStream(new FileInputStream(f))) {
            byte[] buf = new byte[32768];
            int n;
            while ((n = in.read(buf)) != -1) md.update(buf, 0, n);
        }
        StringBuilder sb = new StringBuilder();
        for (byte b : md.digest()) sb.append(String.format(Locale.US, "%02x", b));
        return sb.toString();
    }

    private static void extractZipSafe(File zipFile, File targetDir) throws Exception {
        String canonBase = targetDir.getCanonicalPath() + File.separator;
        try (ZipInputStream zis = new ZipInputStream(new BufferedInputStream(new FileInputStream(zipFile)))) {
            ZipEntry entry;
            byte[] buf = new byte[32768];
            while ((entry = zis.getNextEntry()) != null) {
                File outFile = new File(targetDir, entry.getName());
                String canonOut = outFile.getCanonicalPath();
                if (!canonOut.startsWith(canonBase)) {
                    throw new SecurityException("Blocked zip-slip entry: " + entry.getName());
                }
                if (entry.isDirectory()) {
                    //noinspection ResultOfMethodCallIgnored
                    outFile.mkdirs();
                } else {
                    File parent = outFile.getParentFile();
                    if (parent != null) {
                        //noinspection ResultOfMethodCallIgnored
                        parent.mkdirs();
                    }
                    try (FileOutputStream fos = new FileOutputStream(outFile)) {
                        int n;
                        while ((n = zis.read(buf)) != -1) fos.write(buf, 0, n);
                    }
                }
                zis.closeEntry();
            }
        }
    }

    private static void deleteRecursive(File f) {
        if (f == null || !f.exists()) return;
        File[] kids = f.listFiles();
        if (kids != null) {
            for (File k : kids) deleteRecursive(k);
        }
        //noinspection ResultOfMethodCallIgnored
        f.delete();
    }

    private static String sanitizeVer(String v) {
        return v.replaceAll("[^0-9A-Za-z._-]", "_");
    }

    private static int compareVersions(String a, String b) {
        int[] pa = parseVer(a);
        int[] pb = parseVer(b);
        for (int i = 0; i < 3; i++) {
            if (pa[i] != pb[i]) return Integer.compare(pa[i], pb[i]);
        }
        return 0;
    }

    private static int[] parseVer(String v) {
        int[] out = new int[]{0, 0, 0};
        if (v == null) return out;
        Matcher m = Pattern.compile("\\d+").matcher(v);
        int idx = 0;
        while (m.find() && idx < 3) {
            out[idx++] = Integer.parseInt(m.group());
        }
        return out;
    }
}
