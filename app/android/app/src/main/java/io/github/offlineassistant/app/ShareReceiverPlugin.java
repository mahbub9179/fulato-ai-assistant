package io.github.offlineassistant.app;

import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import android.util.Base64;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.util.ArrayList;

/**
 * Receives Android ACTION_SEND shares (text, URLs, images, PDFs) so users can
 * share content directly from any app into FULATO.
 */
@CapacitorPlugin(name = "ShareReceiver")
public class ShareReceiverPlugin extends Plugin {
    private static final int MAX_TEXT_CHARS = 32000;
    private static final int MAX_IMAGE_BYTES = 4 * 1024 * 1024;

    private static volatile JSObject pendingItem = null;
    private static volatile ShareReceiverPlugin activeInstance = null;

    @Override
    public void load() {
        super.load();
        activeInstance = this;
    }

    @Override
    protected void handleOnDestroy() {
        if (activeInstance == this) {
            activeInstance = null;
        }
        super.handleOnDestroy();
    }

    public static void handleIncomingIntent(Context ctx, Intent intent) {
        if (ctx == null || intent == null) return;
        String action = intent.getAction();
        if (!Intent.ACTION_SEND.equals(action) && !Intent.ACTION_SEND_MULTIPLE.equals(action)) return;

        String mime = intent.getType() == null ? "" : intent.getType().trim();
        JSObject payload = new JSObject();
        payload.put("mimeType", mime);
        boolean hasData = false;

        CharSequence subject = intent.getCharSequenceExtra(Intent.EXTRA_SUBJECT);
        if (subject != null && subject.length() > 0) {
            String s = subject.toString();
            payload.put("subject", s.length() > 300 ? s.substring(0, 300) : s);
        }

        if (Intent.ACTION_SEND_MULTIPLE.equals(action)) {
            ArrayList<Uri> uris = intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (uris != null && !uris.isEmpty()) {
                JSArray urls = new JSArray();
                int count = 0;
                for (Uri u : uris) {
                    if (count >= 4) break;
                    String dataUrl = readImageAsDataUrl(ctx.getContentResolver(), u, mime.startsWith("image/") ? mime : "image/jpeg");
                    if (!dataUrl.isEmpty()) {
                        urls.put(dataUrl);
                        count++;
                    }
                }
                if (count > 0) {
                    payload.put("imageDataUrls", urls);
                    payload.put("fileName", count + " images");
                    hasData = true;
                }
            }
        } else {
            CharSequence sharedText = intent.getCharSequenceExtra(Intent.EXTRA_TEXT);
            if (sharedText != null && sharedText.length() > 0) {
                String t = sharedText.toString().trim();
                if (!t.isEmpty()) {
                    payload.put("text", t.length() > MAX_TEXT_CHARS ? t.substring(0, MAX_TEXT_CHARS) : t);
                    hasData = true;
                }
            }

            Uri streamUri = intent.getParcelableExtra(Intent.EXTRA_STREAM);
            if (streamUri != null) {
                String name = readDisplayName(ctx.getContentResolver(), streamUri);
                if (!name.isEmpty()) {
                    payload.put("fileName", name);
                }
                if (mime.startsWith("image/")) {
                    String dataUrl = readImageAsDataUrl(ctx.getContentResolver(), streamUri, mime);
                    if (!dataUrl.isEmpty()) {
                        payload.put("imageDataUrl", dataUrl);
                        hasData = true;
                    }
                } else if ("application/pdf".equals(mime)) {
                    payload.put("fileKind", "pdf");
                    hasData = true;
                }
            }
        }

        if (!hasData) return;

        pendingItem = payload;
        ShareReceiverPlugin inst = activeInstance;
        if (inst != null) {
            inst.notifyListeners("shared", payload);
        }
    }

    @PluginMethod
    public void consumePending(PluginCall call) {
        JSObject item = pendingItem;
        pendingItem = null;
        JSObject out = new JSObject();
        out.put("item", item);
        call.resolve(out);
    }

    private static String readDisplayName(ContentResolver cr, Uri uri) {
        if (cr == null || uri == null) return "";
        try (Cursor c = cr.query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (idx >= 0) {
                    String n = c.getString(idx);
                    return n == null ? "" : n.trim();
                }
            }
        } catch (Exception ignored) {}
        return "";
    }

    private static String readImageAsDataUrl(ContentResolver cr, Uri uri, String mime) {
        if (cr == null || uri == null) return "";
        try (InputStream is = cr.openInputStream(uri)) {
            if (is == null) return "";
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int total = 0;
            int n;
            while ((n = is.read(buf)) > 0) {
                total += n;
                if (total > MAX_IMAGE_BYTES) return "";
                bos.write(buf, 0, n);
            }
            String safeMime = (mime == null || mime.isEmpty() || mime.endsWith("*")) ? "image/jpeg" : mime;
            String b64 = Base64.encodeToString(bos.toByteArray(), Base64.NO_WRAP);
            return "data:" + safeMime + ";base64," + b64;
        } catch (Exception ignored) {
            return "";
        }
    }
}
