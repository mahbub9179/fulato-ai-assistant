package io.github.offlineassistant.app;

import java.text.Normalizer;
import java.util.Locale;

/** How well a spoken name fits a saved one. Plain Java, so it can be tried out without a phone. */
final class PilotNames {
    private PilotNames() {}

    static String clean(String s) {
        if (s == null) return "";
        return Normalizer.normalize(s, Normalizer.Form.NFKD).replaceAll("[\\u0300-\\u036F]", "").toLowerCase(Locale.ROOT)
                .replaceAll("[^\\p{L}\\p{M}\\p{N}]+", " ").trim();
    }

    /** A name as it sounds in Latin letters: "Rohim", "Raheem" and "Rahim" are one. */
    static String sound(String latin) {
        return latin.replaceAll("[^a-z]", "").replace("ph", "f").replace("sh", "s").replace("kh", "k").replace("th", "t")
                .replace("dh", "d").replace("bh", "b").replace("gh", "g").replace("ch", "c").replace('z', 'j').replace('q', 'k')
                .replace('v', 'b').replace('w', 'b').replaceAll("(?<!^)[aeiouy]", "").replaceAll("(.)\\1+", "$1");
    }

    /** 0 = another person, 100 = the very same name. */
    static int fit(String asked, String saved) {
        String a = clean(asked), b = clean(saved);
        if (a.isEmpty() || b.isEmpty()) return 0;
        if (a.equals(b)) return 100;
        if (b.startsWith(a + " ")) return 90;
        if ((" " + b + " ").contains(" " + a + " ")) return 85;
        if (a.length() >= 3 && b.startsWith(a)) return 75;
        if (a.length() >= 4 && b.contains(a)) return 65;
        String[] want = a.split(" "), have = b.split(" ");
        int all = 0;
        for (String w : want) {
            int best = 0;
            for (String h : have) best = Math.max(best, word(w, h));
            if (best == 0) { all = 0; break; }
            all += best;
        }
        if (all > 0) return Math.min(64, all / want.length);
        // "Rahim Uddin" was said, "Rahim" is saved
        if (b.length() >= 3 && (" " + a + " ").contains(" " + b + " ")) return 50;
        return 0;
    }

    private static int word(String w, String h) {
        if (w.equals(h)) return 64;
        int max = Math.max(w.length(), h.length());
        if (Math.min(w.length(), h.length()) >= 4 && distance(w, h) <= (max >= 7 ? 2 : 1)) return 58;
        if (w.matches("[a-z]+") && h.matches("[a-z]+")) {
            String s = sound(w);
            if (s.length() >= 3 && s.equals(sound(h)) && Math.abs(w.length() - h.length()) <= 3) return 52;
        }
        return 0;
    }

    static int distance(String a, String b) {
        int[] row = new int[b.length() + 1];
        for (int j = 0; j <= b.length(); j++) row[j] = j;
        for (int i = 1; i <= a.length(); i++) {
            int diagonal = row[0];
            row[0] = i;
            for (int j = 1; j <= b.length(); j++) {
                int up = row[j];
                row[j] = Math.min(Math.min(row[j] + 1, row[j - 1] + 1), diagonal + (a.charAt(i - 1) == b.charAt(j - 1) ? 0 : 1));
                diagonal = up;
            }
        }
        return row[b.length()];
    }
}
