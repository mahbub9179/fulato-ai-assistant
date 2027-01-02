package io.github.offlineassistant.app;

import android.Manifest;
import android.content.ContentUris;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.provider.ContactsContract.CommonDataKinds.Phone;
import android.provider.ContactsContract.Data;
import android.telephony.PhoneNumberUtils;
import android.telephony.TelephonyManager;

import java.util.Locale;

/**
 * Finds the person whose name was said. The address book is read on the phone at that moment only; nothing of it is
 * kept or sent anywhere.
 */
final class PilotContacts {
    static final String WHATSAPP = "vnd.android.cursor.item/vnd.com.whatsapp.profile";
    static final String WHATSAPP_BUSINESS = "vnd.android.cursor.item/vnd.com.whatsapp.w4b.profile";
    static final String TELEGRAM = "vnd.android.cursor.item/vnd.org.telegram.messenger.android.profile";

    static final class Person {
        final String name, number, mime;
        final long row;
        Person(String name, String number, String mime, long row) { this.name = name; this.number = number; this.mime = mime; this.row = row; }
    }

    private PilotContacts() {}

    static boolean allowed(Context c) {
        return c.checkSelfPermission(Manifest.permission.READ_CONTACTS) == PackageManager.PERMISSION_GRANTED;
    }

    /** The best fit among the rows of the given kinds, or null. "latin" is the same name in Latin letters. */
    static Person find(Context c, String name, String latin, String... kinds) {
        StringBuilder in = new StringBuilder();
        for (int i = 0; i < kinds.length; i++) in.append(i == 0 ? "?" : ",?");
        Person best = null;
        int top = 0;
        try (Cursor q = c.getContentResolver().query(Data.CONTENT_URI,
                new String[] { Data._ID, Data.DISPLAY_NAME, Data.DATA1, Data.MIMETYPE },
                Data.MIMETYPE + " IN (" + in + ")", kinds, null)) {
            while (q != null && q.moveToNext()) {
                String saved = q.getString(1);
                int fit = Math.max(PilotNames.fit(name, saved), PilotNames.fit(latin, saved));
                if (fit == 0 || fit < top || (fit == top && best != null && saved.length() >= best.name.length())) continue;
                top = fit;
                best = new Person(saved, q.getString(2), q.getString(3), q.getLong(0));
            }
        } catch (Exception ignored) {}
        return best;
    }

    static Person phone(Context c, String name, String latin) { return find(c, name, latin, Phone.CONTENT_ITEM_TYPE); }

    /** Goes straight into the chat, without the app's own list in between. */
    static Intent chat(Person p) {
        return new Intent(Intent.ACTION_VIEW).setDataAndType(ContentUris.withAppendedId(Data.CONTENT_URI, p.row), p.mime)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
    }

    /** The number with its country, digits only, as chat apps want it. */
    static String international(Context c, String number) {
        String n = number == null ? "" : number.replaceAll("@.*", "");
        if (n.trim().startsWith("+")) return n.replaceAll("[^0-9]", "");
        String country = "";
        try {
            TelephonyManager tm = (TelephonyManager) c.getSystemService(Context.TELEPHONY_SERVICE);
            if (tm != null) country = tm.getSimCountryIso();
            if (tm != null && (country == null || country.isEmpty())) country = tm.getNetworkCountryIso();
        } catch (Exception ignored) {}
        if (country == null || country.isEmpty()) country = Locale.getDefault().getCountry();
        String e164 = PhoneNumberUtils.formatNumberToE164(n, country.toUpperCase(Locale.US));
        return (e164 == null ? n : e164).replaceAll("[^0-9]", "");
    }

    static Uri whatsapp(String digits, String message) {
        Uri.Builder b = new Uri.Builder().scheme("https").authority("wa.me").appendPath(digits);
        if (message != null && !message.isEmpty()) b.appendQueryParameter("text", message);
        return b.build();
    }
}
