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
    private static final String LATEST_API =
        "https://api.github.com/repos/mahbub9179/fulato-ai-assistant/releases/latest";
    private static final Set<String> ALLOWED_HOSTS = new HashSet<>(Arrays.asList(
        "github.com",
        "api.github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
        "codeload.github.com"
    ));

    private OtaUpdater() {}

    private static String appVersion(Context ctx) {
        try {
            String v = ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0).versionName;
            return v != null && !v.isEmpty() ? v : "1.2.2";
        } catch (Exception e) {
            return "1.2.2";
        }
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
        new Thread(() -> {
            try {
                runCheck(activity, bridge);
            } catch (Exception e) {
                Log.d(TAG, "OTA check skipped: " + e.getMessage());
            }
        }, "fulato-ota").start();
    }

    private static void runCheck(Activity activity, Bridge bridge) throws Exception {
        String installedVer = appVersion(activity);
        String jsonStr = fetchText(LATEST_API, installedVer);
        if (jsonStr == null || jsonStr.isEmpty()) return;
        JSONObject rel = new JSONObject(jsonStr);
        String tag = rel.optString("tag_name", "").replaceFirst("^[vV]", "").trim();
        if (tag.isEmpty()) return;

        SharedPreferences prefs = activity.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String savedVer = prefs.getString(KEY_VER, "");
        String activeVer = compareVersions(savedVer, installedVer) > 0
            ? savedVer : installedVer;
        if (compareVersions(tag, activeVer) <= 0) {
            return;
        }

        JSONArray assets = rel.optJSONArray("assets");
        if (assets == null) return;
        String bundleUrl = "";
        String sumsUrl = "";
        for (int i = 0; i < assets.length(); i++) {
            JSONObject a = assets.optJSONObject(i);
            if (a == null) continue;
            String name = a.optString("name", "");
            String dl = a.optString("browser_download_url", "");
            if ("web-bundle.zip".equals(name)) bundleUrl = dl;
            else if ("SHA256SUMS.txt".equals(name)) sumsUrl = dl;
        }
        if (!isAllowedUrl(bundleUrl)) return;

        String expectedSha = "";
        if (isAllowedUrl(sumsUrl)) {
            String sumsText = fetchText(sumsUrl, installedVer);
            expectedSha = parseShaFor(sumsText, "web-bundle.zip");
        }

        File zipFile = new File(activity.getCacheDir(), "ota-" + sanitizeVer(tag) + ".zip");
        try {
            downloadToFile(bundleUrl, zipFile, installedVer);
            if (!expectedSha.isEmpty()) {
                String actualSha = sha256File(zipFile);
                if (!expectedSha.equalsIgnoreCase(actualSha)) {
                    Log.w(TAG, "OTA SHA-256 mismatch; aborting update");
                    return;
                }
            }
            File baseDir = new File(activity.getFilesDir(), "ota_web");
            File targetDir = new File(baseDir, sanitizeVer(tag));
            deleteRecursive(targetDir);
            if (!targetDir.mkdirs()) return;

            extractZipSafe(zipFile, targetDir);
            if (!new File(targetDir, "index.html").isFile()) {
                deleteRecursive(targetDir);
                return;
            }

            prefs.edit()
                .putString(KEY_VER, tag)
                .putString(KEY_PATH, targetDir.getAbsolutePath())
                .apply();

            Log.i(TAG, "Applied silent OTA update v" + tag);
            activity.runOnUiThread(() -> {
                if (!activity.isFinishing() && !activity.isDestroyed()) {
                    bridge.setServerBasePath(targetDir.getAbsolutePath());
                }
            });
        } finally {
            //noinspection ResultOfMethodCallIgnored
            zipFile.delete();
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
