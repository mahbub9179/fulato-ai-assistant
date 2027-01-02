package io.github.offlineassistant.app;

import android.app.Notification;
import android.app.RemoteInput;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

/**
 * The phone's notifications, for "read my messages" and "answer Sam". Switched on by the person in Android's settings.
 * They are looked at only when somebody asks, and nothing is kept.
 */
public class BloomNotes extends NotificationListenerService {
    static volatile BloomNotes on;

    static final class Note {
        String app = "", title = "", text = "";
        long at;
        Notification.Action answer;
        String line() { return app + ", " + title + (text.isEmpty() ? "" : ": " + BloomWork.shorten(text, 220)); }
    }

    @Override public void onListenerConnected() { on = this; }
    @Override public void onListenerDisconnected() { on = null; }
    @Override public void onDestroy() { on = null; super.onDestroy(); }

    /** Newest first. app and person narrow it down; both may be empty. */
    List<Note> recent(String app, String person, String latin) {
        List<Note> out = new ArrayList<>();
        StatusBarNotification[] all;
        try { all = getActiveNotifications(); } catch (Exception e) { return out; }
        if (all == null) return out;
        Arrays.sort(all, (a, b) -> Long.compare(b.getPostTime(), a.getPostTime()));
        for (StatusBarNotification s : all) {
            Notification n = s.getNotification();
            if (n == null || s.isOngoing() || getPackageName().equals(s.getPackageName()) || (n.flags & Notification.FLAG_GROUP_SUMMARY) != 0) continue;
            Note x = new Note();
            x.at = s.getPostTime();
            try {
                PackageManager pm = getPackageManager();
                x.app = pm.getApplicationLabel(pm.getApplicationInfo(s.getPackageName(), 0)).toString();
            } catch (PackageManager.NameNotFoundException e) { x.app = s.getPackageName(); }
            Bundle b = n.extras;
            x.title = str(b.getCharSequence(Notification.EXTRA_TITLE));
            CharSequence big = b.getCharSequence(Notification.EXTRA_BIG_TEXT);
            x.text = str(big != null && big.length() > 0 ? big : b.getCharSequence(Notification.EXTRA_TEXT));
            if (x.title.isEmpty() && x.text.isEmpty()) continue;
            if (n.actions != null) for (Notification.Action a : n.actions) {
                RemoteInput[] in = a.getRemoteInputs();
                if (in != null) for (RemoteInput r : in) if (r.getAllowFreeFormInput()) x.answer = a;
            }
            if (!app.isEmpty() && !x.app.toLowerCase(Locale.ROOT).contains(app.toLowerCase(Locale.ROOT))) continue;
            if (!(person + latin).isEmpty() && !is(x.title, person, latin)) continue;
            out.add(x);
        }
        return out;
    }

    static boolean is(String title, String person, String latin) {
        for (String p : new String[] { person, latin }) {
            if (p.trim().isEmpty()) continue;
            if (title.toLowerCase(Locale.ROOT).contains(p.trim().toLowerCase(Locale.ROOT)) || PilotNames.fit(p, title) > 0) return true;
        }
        return false;
    }

    private static String str(CharSequence c) { return c == null ? "" : c.toString().trim(); }

    /** Sends the text through the answer field of the notification itself. */
    static boolean answer(Context c, Note n, String text) {
        if (n.answer == null || text.trim().isEmpty()) return false;
        Intent i = new Intent();
        Bundle b = new Bundle();
        for (RemoteInput r : n.answer.getRemoteInputs()) b.putCharSequence(r.getResultKey(), text);
        RemoteInput.addResultsToIntent(n.answer.getRemoteInputs(), i, b);
        try {
            n.answer.actionIntent.send(c, 0, i);
            return true;
        } catch (Exception e) {
            return false;
        }
    }
}
