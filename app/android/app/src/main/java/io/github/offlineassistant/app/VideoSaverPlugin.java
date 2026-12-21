package io.github.offlineassistant.app;

import android.content.ClipData;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Base64;
import android.view.WindowManager;

import androidx.annotation.RequiresApi;
import androidx.core.content.FileProvider;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.RandomAccessFile;

/** Writes a finished Video Studio export piece by piece, then puts it in the phone's gallery
 *  (videos in Movies/FULATO, pictures and GIFs in Pictures/FULATO, sound in Music/FULATO). */
@CapacitorPlugin(name = "VideoSaver")
public class VideoSaverPlugin extends Plugin {
    private RandomAccessFile out;
    private Uri last;
    private String lastMime = "video/mp4";

    private File temp() { return new File(getContext().getCacheDir(), "fulato-export.mp4"); }

    private void close() {
        try { if (out != null) out.close(); } catch (IOException ignored) { }
        out = null;
        keepScreenOn(false);
    }

    private void keepScreenOn(boolean on) {
        if (getActivity() == null) return;
        getActivity().runOnUiThread(() -> {
            if (on) getActivity().getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            else getActivity().getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        });
    }

    /** What this app can save besides MP4: the web side asks before it offers other formats. */
    @PluginMethod
    public void types(PluginCall call) {
        JSObject r = new JSObject();
        r.put("types", new JSArray(java.util.Arrays.asList("video/mp4", "video/webm", "image/gif", "image/jpeg", "audio/mp4")));
        call.resolve(r);
    }

    @PluginMethod
    public void open(PluginCall call) {
        close();
        try {
            out = new RandomAccessFile(temp(), "rw");
            out.setLength(0);
            keepScreenOn(true);
            call.resolve();
        } catch (IOException e) {
            close();
            call.reject("Could not start saving the video.");
        }
    }

    @PluginMethod
    public void write(PluginCall call) {
        Double position = call.getDouble("position");
        String data = call.getString("data");
        if (out == null || position == null || data == null) { call.reject("No video is being saved."); return; }
        try {
            out.seek(position.longValue());
            out.write(Base64.decode(data, Base64.DEFAULT));
            call.resolve();
        } catch (IOException | IllegalArgumentException e) {
            call.reject("The phone is out of storage. Free some space and try again.");
        }
    }

    @PluginMethod
    public void finish(PluginCall call) {
        if (out == null) { call.reject("No video is being saved."); return; }
        close();
        String name = call.getString("name", "FULATO video.mp4").replaceAll("[\\\\/:*?\"<>|]", "");
        String mime = call.getString("mime", "video/mp4");
        boolean side = Boolean.TRUE.equals(call.getBoolean("side", false));  // a cover picture: Share stays on the video
        boolean gallery = Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q;
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                Uri uri = toGallery(name, mime);
                temp().delete();
                if (!side) { last = uri; lastMime = mime; }
            } else if (side) {
                temp().delete();
            } else {  // Android 9 and older: no way into the gallery without a storage permission, so the person shares it
                int dot = name.lastIndexOf('.');
                File f = new File(getContext().getCacheDir(), "fulato-share" + (dot > 0 ? name.substring(dot) : ".mp4"));
                if (!temp().renameTo(f)) throw new IOException("no file to share");
                last = FileProvider.getUriForFile(getContext(), getContext().getPackageName() + ".fileprovider", f);
                lastMime = mime;
            }
            JSObject r = new JSObject();
            r.put("inGallery", gallery);
            call.resolve(r);
        } catch (IOException | RuntimeException e) {
            call.reject("Could not put the video in the gallery. Check the free storage and try again.");
        }
    }

    @RequiresApi(Build.VERSION_CODES.Q)
    private Uri toGallery(String name, String mime) throws IOException {
        Uri where = mime.startsWith("image/") ? MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            : mime.startsWith("audio/") ? MediaStore.Audio.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            : MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY);
        String folder = mime.startsWith("image/") ? Environment.DIRECTORY_PICTURES : mime.startsWith("audio/") ? Environment.DIRECTORY_MUSIC : Environment.DIRECTORY_MOVIES;
        ContentResolver cr = getContext().getContentResolver();
        ContentValues v = new ContentValues();
        v.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
        v.put(MediaStore.MediaColumns.MIME_TYPE, mime);
        v.put(MediaStore.MediaColumns.RELATIVE_PATH, folder + "/FULATO");
        v.put(MediaStore.MediaColumns.IS_PENDING, 1);
        Uri uri = cr.insert(where, v);
        if (uri == null) throw new IOException("no gallery entry");
        try (InputStream in = new FileInputStream(temp()); OutputStream o = cr.openOutputStream(uri)) {
            if (o == null) throw new IOException("no gallery file");
            byte[] buf = new byte[1 << 16];
            for (int n; (n = in.read(buf)) > 0; ) o.write(buf, 0, n);
        } catch (IOException e) {
            cr.delete(uri, null, null);
            throw e;
        }
        v.clear();
        v.put(MediaStore.MediaColumns.IS_PENDING, 0);
        cr.update(uri, v, null, null);
        return uri;
    }

    @PluginMethod
    public void cancel(PluginCall call) {
        close();
        temp().delete();
        call.resolve();
    }

    @PluginMethod
    public void share(PluginCall call) {
        if (last == null) { call.reject("There is no video to share yet."); return; }
        Intent i = new Intent(Intent.ACTION_SEND).setType(lastMime).putExtra(Intent.EXTRA_STREAM, last)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        i.setClipData(ClipData.newRawUri("", last));
        getActivity().startActivity(Intent.createChooser(i, null).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
        call.resolve();
    }

    @Override
    protected void handleOnDestroy() { close(); }
}
