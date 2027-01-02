package io.github.offlineassistant.app;

import static org.junit.Assert.*;

import org.junit.Test;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Bloom at work on a pretend phone. */
public class BloomWorkTest {
    static BloomWork.Item button(String name) { return new BloomWork.Item("button", name, "", false, false, false, null); }
    static BloomWork.Item field(String name, String text, boolean password) { return new BloomWork.Item("field", name, text, password, true, false, null); }

    static class Fake implements BloomWork.Phone, BloomWork.Person, BloomWork.Mind {
        List<BloomWork.Item> screen = new ArrayList<>();
        final List<String> log = new ArrayList<>(), questions = new ArrayList<>(), seen = new ArrayList<>();
        final ArrayDeque<String> replies = new ArrayDeque<>();
        boolean yes, dead, stop;
        String note = "";
        int version;
        Fake(String... r) { replies.addAll(Arrays.asList(r)); }
        private boolean did(String s) { log.add(s); if (!dead) version++; return true; }
        public String app() { return "Chat " + version; }
        public List<BloomWork.Item> read() { return screen; }
        public boolean tap(BloomWork.Item it) { return did("tap " + it.name); }
        public boolean type(BloomWork.Item f, String t) {
            screen.set(screen.indexOf(f), field(f.name, t, false));
            return did("type " + t);
        }
        public boolean scroll(String w) { return did("scroll " + w); }
        public boolean key(String k) { return did("key " + k); }
        public boolean open(String a) { return did("open " + a); }
        public void rest(long ms) {}
        public boolean ask(String q) { questions.add(q); return yes; }
        public void step(String t) {}
        public boolean stopped() { return stop; }
        public String note() { String n = note; note = ""; return n; }
        public String think(String system, String q) { seen.add(q); return replies.isEmpty() ? "wait" : replies.poll(); }
        String run() throws Exception { return new BloomWork("tell Sam I am late", this, this, this).run(); }
    }

    @Test public void asksBeforeItSendsAndShowsTheText() throws Exception {
        for (boolean yes : new boolean[] { true, false }) {
            Fake f = new Fake("open \"Chat\"", "type #1 \"I am late\"", "tap #2 \"Send\"", "done \"Sent to Sam.\"");
            f.screen.add(field("Message", "", false));
            f.screen.add(button("Send"));
            f.yes = yes;
            assertEquals(yes ? "Sent to Sam." : "All right, I left it.", f.run());
            assertEquals(Arrays.asList("Send \"I am late\"?"), f.questions);
            assertEquals(yes, f.log.contains("tap Send"));
        }
    }

    @Test public void enterInAChatIsAskedButNotInASearch() throws Exception {
        Fake f = new Fake("press enter", "done \"ok\"");
        f.screen.add(field("Message", "hi", false));
        f.run();
        assertEquals(1, f.questions.size());
        assertTrue(f.log.isEmpty());
        f = new Fake("press enter", "done \"ok\"");
        f.screen.add(field("Search", "hi", false));
        assertEquals("ok", f.run());
        assertEquals(Arrays.asList("key enter"), f.log);
    }

    @Test public void neverTypesAPassword() throws Exception {
        Fake f = new Fake("type #1 \"abc\"");
        f.screen.add(field("Password", "", true));
        assertTrue(f.run().contains("password"));
        assertTrue(f.log.isEmpty());
    }

    @Test public void theNameIsSurerThanTheNumber() throws Exception {
        Fake f = new Fake("tap #1 \"Wi-Fi\"", "done \"ok\"");
        f.screen.add(button("Bluetooth"));
        f.screen.add(button("Wi-Fi"));
        f.run();
        assertEquals(Arrays.asList("tap Wi-Fi"), f.log);
    }

    @Test public void saysWhenNothingHappensAndGivesUpHonestly() throws Exception {
        Fake f = new Fake("tap #1", "tap #1", "tap #1", "tap #1", "tap #1", "tap #1");
        f.screen.add(button("Open"));
        f.dead = true;
        assertTrue(f.run().contains("not done"));
        assertEquals(BloomWork.NO_LUCK, f.log.size());
        assertTrue(f.seen.get(1).contains("NOTHING CHANGED"));
    }

    @Test public void stopsAndListensWhileItWorks() throws Exception {
        Fake f = new Fake("scroll down", "done \"ok\"");
        f.note = "the blue one";
        f.run();
        assertTrue(f.seen.get(0).contains("the blue one") && f.seen.get(1).contains("the blue one"));
        f = new Fake("tap #1");
        f.stop = true;
        assertEquals("Stopped.", f.run());
        assertTrue(f.log.isEmpty());
    }

    @Test public void rightsForAppsAreThePersonsChoice() throws Exception {
        Fake f = new Fake("tap #1 \"While using the app\"") { @Override public String app() { return "Permission controller"; } };
        f.screen.add(button("While using the app"));
        assertEquals("All right, I left it.", f.run());
        assertTrue(f.log.isEmpty());
    }

    @Test public void doesNotSaySentWhenSendWasNeverTapped() throws Exception {
        Fake f = new Fake("type #1 \"hi\"", "done \"Sent.\"", "tap #2 \"Send\"", "done \"Sent.\"");
        f.screen.add(field("Message", "", false));
        f.screen.add(button("Send"));
        f.yes = true;
        assertEquals("Sent.", f.run());
        assertTrue(f.log.contains("tap Send"));
    }

    @Test public void asksAgainBeforeTheSameMessageGoesOutTwice() throws Exception {
        Fake f = new Fake("type #1 \"hi\"", "tap #2 \"Send\"", "type #1 \"hi\"", "tap #2 \"Send\"", "done \"Sent.\"");
        f.screen.add(field("Message", "", false));
        f.screen.add(button("Send"));
        f.yes = true;
        f.run();
        assertTrue(f.questions.toString().contains("already sent"));
    }

    @Test public void strangeAnswersDoNothing() throws Exception {
        Fake f = new Fake("I think you should buy it", "delete everything", "{}");
        assertEquals("I did not find a way to do that.", f.run());
        assertTrue(f.log.isEmpty());
    }

    @Test public void words() {
        for (String s : new String[] { "Send", "Envoyer", "পাঠান", "发送", "Отправить" }) assertEquals(s, "send", BloomGate.risk(s));
        for (String s : new String[] { "Delete", "Delete for everyone", "মুছুন", "删除" }) assertEquals(s, "delete", BloomGate.risk(s));
        for (String s : new String[] { "Pay now", "Place order", "Comprar" }) assertEquals(s, "pay", BloomGate.risk(s));
        for (String s : new String[] { "", "Cancel", "Wi-Fi", "Payment methods", "Sam, See you tomorrow at the office, 12:30", "Settings" }) assertEquals(s, "", BloomGate.risk(s));
        assertEquals(Boolean.TRUE, BloomGate.said("Yes, please"));
        assertEquals(Boolean.TRUE, BloomGate.said("হ্যাঁ"));
        assertEquals(Boolean.FALSE, BloomGate.said("yes, no wait"));
        assertNull(BloomGate.said("what?"));
    }

    @Test public void findsThePersonInANotification() {
        assertTrue(BloomNotes.is("Rahim Uddin", "Raheem", "Raheem"));
        assertFalse(BloomNotes.is("Anna", "Sam", "Sam"));
    }
}
