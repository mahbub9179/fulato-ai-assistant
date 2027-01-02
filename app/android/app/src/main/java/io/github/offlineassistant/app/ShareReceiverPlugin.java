package io.github.offlineassistant.app;

import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.pdf.PdfRenderer;
import android.graphics.pdf.content.PdfPageTextContent;
import android.net.Uri;
import android.os.Build;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import android.util.Base64;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.util.ArrayList;

/**
 * What other apps hand to FULATO: shared text, links, pictures and files, marked text ("Ask FULATO"), and the taps on the
 * home-screen bar. It also reads PDFs on the phone itself: their text (Android 15 and newer) or their pages as pictures.
 */
@CapacitorPlugin(name = "ShareReceiver")
public class ShareReceiverPlugin extends Plugin {
    private static final int MAX_TEXT_CHARS = 32000;
    private static final int MAX_IMAGE_BYTES = 4 * 1024 * 1024;

    private static final int MAX_FILE_BYTES = 15 * 1024 * 1024;
    private static final int MAX_PAGES_AS_PICTURES = 4;
    static final String OPEN = "io.github.offlineassistant.app.OPEN";

    private static volatile JSObject pendingItem = null;
    private static volatile Uri sharedFile = null;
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
        if (OPEN.equals(action)) {
            String what = intent.getStringExtra("what");
            JSObject o = new JSObject();
            o.put("open", what == null ? "ask" : what);
            hand(o);
            intent.setAction(Intent.ACTION_MAIN);  // once: not again when Android makes the window anew
            return;
        }
        if (Intent.ACTION_PROCESS_TEXT.equals(action)) {
            CharSequence marked = intent.getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT);
            String t = marked == null ? "" : marked.toString().trim();
            if (t.isEmpty()) return;
            JSObject o = new JSObject();
            o.put("text", t.length() > MAX_TEXT_CHARS ? t.substring(0, MAX_TEXT_CHARS) : t);
            hand(o);
            intent.setAction(Intent.ACTION_MAIN);
            return;
        }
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
                } else {
                    sharedFile = streamUri;
                    payload.put("fileKind", "application/pdf".equals(mime) || name.toLowerCase().endsWith(".pdf") ? "pdf" : "file");
                    hasData = true;
                }
            }
        }

        if (!hasData) return;

        hand(payload);
        intent.setAction(Intent.ACTION_MAIN);
    }

    private static void hand(JSObject item) {
        pendingItem = item;
        ShareReceiverPlugin inst = activeInstance;
        if (inst != null) {
            inst.notifyListeners("shared", item);
        }
    }

    /** The shared file itself, for the PC to read. */
    @PluginMethod
    public void file(PluginCall call) {
        try {
            JSObject o = new JSObject();
            o.put("data", Base64.encodeToString(bytesOf(sharedFile), Base64.NO_WRAP));
            call.resolve(o);
        } catch (Exception e) {
            call.reject(e.getMessage() == null ? "This file could not be read." : e.getMessage());
        }
    }

    /** A PDF, read on the phone. data: the file in base64; without it the one that was shared. */
    @PluginMethod
    public void readPdf(PluginCall call) {
        File f = null;
        try {
            String data = call.getString("data");
            byte[] bytes = data == null || data.isEmpty() ? bytesOf(sharedFile) : Base64.decode(data, Base64.DEFAULT);
            f = File.createTempFile("read", ".pdf", getContext().getCacheDir());
            try (FileOutputStream out = new FileOutputStream(f)) { out.write(bytes); }
            JSObject o = new JSObject();
            JSArray pictures = new JSArray();
            StringBuilder text = new StringBuilder();
            try (ParcelFileDescriptor fd = ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY); PdfRenderer pdf = new PdfRenderer(fd)) {
                int pages = pdf.getPageCount();
                o.put("pages", pages);
                if (Build.VERSION.SDK_INT >= 35) {
                    for (int i = 0; i < pages && text.length() < MAX_TEXT_CHARS; i++) {
                        try (PdfRenderer.Page p = pdf.openPage(i)) {
                            for (PdfPageTextContent c : p.getTextContents()) text.append(c.getText());
                            text.append("\n\n");
                        }
                    }
                }
                if (text.toString().trim().length() < 40) {  // an older Android, or a scan: the model looks at the pages
                    text.setLength(0);
                    for (int i = 0; i < Math.min(pages, MAX_PAGES_AS_PICTURES); i++) {
                        try (PdfRenderer.Page p = pdf.openPage(i)) { pictures.put(picture(p)); }
                    }
                }
            }
            o.put("text", text.toString().trim());
            o.put("pictures", pictures);
            call.resolve(o);
        } catch (SecurityException e) {
            call.reject("This PDF is locked with a password.");
        } catch (Exception e) {
            call.reject(e.getMessage() == null ? "This PDF could not be read." : e.getMessage());
        } finally {
            if (f != null) f.delete();
        }
    }

    private static String picture(PdfRenderer.Page p) {
        float scale = Math.min(1240f / Math.max(1, p.getWidth()), 1754f / Math.max(1, p.getHeight()));
        Bitmap b = Bitmap.createBitmap(Math.max(1, Math.round(p.getWidth() * scale)), Math.max(1, Math.round(p.getHeight() * scale)), Bitmap.Config.ARGB_8888);
        try {
            b.eraseColor(Color.WHITE);
            p.render(b, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            b.compress(Bitmap.CompressFormat.JPEG, 82, out);
            return "data:image/jpeg;base64," + Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP);
        } finally {
            b.recycle();
        }
    }

    private byte[] bytesOf(Uri uri) throws java.io.IOException {
        if (uri == null) throw new java.io.IOException("Share the file again.");
        try (InputStream is = getContext().getContentResolver().openInputStream(uri)) {
            if (is == null) throw new java.io.IOException("This file could not be opened.");
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int n;
            while ((n = is.read(buf)) > 0) {
                bos.write(buf, 0, n);
                if (bos.size() > MAX_FILE_BYTES) throw new java.io.IOException("This file is too large (15 MB at most).");
            }
            return bos.toByteArray();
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
