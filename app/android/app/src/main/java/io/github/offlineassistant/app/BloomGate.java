package io.github.offlineassistant.app;

import java.util.Arrays;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * What Bloom asks about before it does it on the phone: sending, deleting, paying. The same words as on the PC
 * (assistant/bloom_gate.py). The name on the button decides and not a model, so a page cannot talk its way around it.
 */
final class BloomGate {
    private BloomGate() {}

    private static final Map<String, Set<String>> WORDS = new LinkedHashMap<>();
    private static final Map<String, String[]> PHRASES = new LinkedHashMap<>();
    static {
        WORDS.put("pay", new LinkedHashSet<>(Arrays.asList(("abonner abonnieren acheter acquista bayar beli bestellen betalen bezahlen bid buy checkout commander compra comprar deposit donate kaufen kopen kup paga pagar pay payer purchase satınal subscribe suscribirse withdraw zapłać öde купить оплатить دفع شراء खरीदें भुगतान কিনুন পেমেন্ট 付款 支付 支払う 購入 购买 결제 구매").split(" "))));
        WORDS.put("delete", new LinkedHashSet<>(Arrays.asList(("borrar cancella deinstallieren delete discard effacer elimina eliminar entfernen erase format hapus kaldır löschen quitar remove reset retirer rimuovi sil supprimer trash uninstall usuń verwijderen wipe стереть удалить إزالة حذف मिटाएं हटाएं ডিলিট মুছুন মুছে 删除 削除 卸载 移除 삭제 제거").split(" "))));
        WORDS.put("send", new LinkedHashSet<>(Arrays.asList(("absenden antworten bagikan compartir condividi enviar envoyer forward gönder invia kirim partager paylaş post pubblica publicar publier publish reply responder rispondi répondre send senden share submit teilen transfer tweet verzenden veröffentlichen wyślij yayınla опубликовать ответить отправить поделиться إرسال رد نشر पोस्ट भेजें পাঠাও পাঠান পোস্ট 发布 发送 投稿 提交 送信 게시 보내기").split(" "))));
        PHRASES.put("pay", new String[] { "place order", "place your order", "buy now", "pay now", "confirm payment", "confirm purchase", "complete order", "start trial", "add funds", "proceed to payment", "order now" });
        PHRASES.put("delete", new String[] { "empty recycle bin", "move to trash", "clear all", "clear history", "sign out everywhere", "close account", "factory reset", "delete account" });
        PHRASES.put("send", new String[] { "send message", "reply all", "post now", "go live" });
    }
    private static final Pattern HARMLESS = Pattern.compile("(?i)\\b(payment methods?|share screen|shared with|posts?\\s+by|send feedback|"
            + "undo|recently deleted|buyers?|don.?t (send|delete|save|share)|cancel)\\b");
    private static final Pattern LATIN = Pattern.compile("^[a-zà-ÿğışçöüłśżź]+$");
    private static final Pattern SEARCHY = Pattern.compile("(?i)search|find|filter|address|url|omnibox|buscar|recherche|suche|cerca|ara|поиск|بحث|खोज|খুঁজ|搜索|検索|검색");
    private static final Set<String> YES = new HashSet<>(Arrays.asList("allow", "confirm", "do", "evet", "go", "ja", "ok", "okay", "oui", "send", "si", "sim", "sure", "sí", "tak", "ya", "yeah", "yep", "yes", "yup", "да", "نعم", "हाँ", "हां", "জি", "ঠিক", "হা", "হ্যা", "হ্যাঁ", "はい", "好", "是", "네", "예"));
    private static final Set<String> NO = new HashSet<>(Arrays.asList("cancel", "don't", "dont", "hayır", "nein", "never", "nie", "no", "non", "nope", "not", "não", "stop", "tidak", "wait", "нет", "لا", "नहीं", "থামো", "না", "বাতিল", "いいえ", "不", "不要", "아니", "아니요"));

    /** "send", "delete", "pay" or nothing. */
    static String risk(String name) {
        String low = (name == null ? "" : name).toLowerCase(Locale.ROOT).trim().replaceAll("\\s+", " ");
        if (low.isEmpty() || low.length() > 90 || HARMLESS.matcher(low).find()) return "";
        for (Map.Entry<String, String[]> e : PHRASES.entrySet()) for (String p : e.getValue()) if (low.contains(p)) return e.getKey();
        List<String> words = Arrays.asList(low.split("[^\\p{L}]+"));
        int count = 0;
        for (String w : words) if (!w.isEmpty()) count++;
        for (Map.Entry<String, Set<String>> e : WORDS.entrySet()) {
            for (String w : e.getValue()) {
                if (LATIN.matcher(w).matches() || (!low.contains(" ") && low.length() > 12)) {
                    if (words.contains(w) && count <= 5) return e.getKey();
                } else if (low.contains(w) && low.length() <= 24) return e.getKey();
            }
        }
        return "";
    }

    static boolean search(String field) { return field != null && SEARCHY.matcher(field).find(); }

    /** TRUE, FALSE, or null for neither. A sentence with both is a no. */
    static Boolean said(String text) {
        String[] words = (text == null ? "" : text).toLowerCase(Locale.ROOT).replace("\u2019", "'").split("[\\s.,!?;:।、。！？،\"()-]+");
        int count = 0;
        boolean yes = false, no = false;
        for (String w : words) {
            if (w.isEmpty()) continue;
            count++;
            no |= NO.contains(w);
            yes |= YES.contains(w);
        }
        if (count == 0 || count > 12) return null;
        return no ? Boolean.FALSE : yes ? Boolean.TRUE : null;
    }
}
