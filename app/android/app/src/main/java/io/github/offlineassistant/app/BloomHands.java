package io.github.offlineassistant.app;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.content.pm.PackageManager;
import android.graphics.Path;
import android.graphics.Rect;
import android.os.Build;
import android.os.Bundle;
import android.util.DisplayMetrics;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;

import java.util.ArrayList;
import java.util.List;

/**
 * Bloom's eyes and hands in other apps. The person switches this on in Android's accessibility settings. It looks at
 * the screen only while a task runs and keeps nothing: events that Android sends are not even read.
 */
public class BloomHands extends AccessibilityService {
    static volatile BloomHands on;
    private static final int MOST = 90;

    @Override protected void onServiceConnected() { on = this; }
    @Override public boolean onUnbind(android.content.Intent i) { on = null; return super.onUnbind(i); }
    @Override public void onDestroy() { on = null; super.onDestroy(); }
    @Override public void onAccessibilityEvent(AccessibilityEvent e) {}
    @Override public void onInterrupt() {}

    private AccessibilityNodeInfo root() {
        AccessibilityNodeInfo r = getRootInActiveWindow();
        if (r != null && !getPackageName().contentEquals(r.getPackageName() == null ? "" : r.getPackageName())) return r;
        for (AccessibilityWindowInfo w : getWindows()) {
            if (w.getType() == AccessibilityWindowInfo.TYPE_APPLICATION && w.getRoot() != null && (w.isActive() || r == null)) return w.getRoot();
        }
        return r;
    }

    String app() {
        AccessibilityNodeInfo r = root();
        String pkg = r == null || r.getPackageName() == null ? "" : r.getPackageName().toString();
        try {
            PackageManager pm = getPackageManager();
            return pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)).toString();
        } catch (PackageManager.NameNotFoundException e) {
            return pkg;
        }
    }

    List<BloomWork.Item> read() {
        List<BloomWork.Item> out = new ArrayList<>();
        AccessibilityNodeInfo r = root();
        if (r != null) walk(r, out, 0, false);
        return out;
    }

    private void walk(AccessibilityNodeInfo n, List<BloomWork.Item> out, int deep, boolean inButton) {
        if (n == null || deep > 45 || out.size() >= MOST || !n.isVisibleToUser()) return;
        boolean field = n.isEditable(), press = n.isClickable() || n.isCheckable() || n.isLongClickable();
        String own = own(n);
        if (field) {
            String hint = Build.VERSION.SDK_INT >= 26 && n.getHintText() != null ? n.getHintText().toString() : "";
            boolean empty = Build.VERSION.SDK_INT >= 26 && n.isShowingHintText();
            String name = !hint.isEmpty() ? hint : n.getContentDescription() != null ? n.getContentDescription().toString() : id(n);
            String text = n.isPassword() || empty || n.getText() == null ? "" : n.getText().toString();
            out.add(new BloomWork.Item("field", name.isEmpty() ? "text field" : name, text, n.isPassword(), n.isFocused(), false, n));
            return;
        }
        if (press) {
            StringBuilder inside = new StringBuilder(own);
            if (own.isEmpty()) gather(n, inside, 0);
            String name = inside.length() > 0 ? inside.toString() : id(n);
            if (!name.isEmpty()) out.add(new BloomWork.Item(n.isCheckable() ? "switch" : "button", name, "", false, n.isFocused(), n.isChecked() || n.isSelected(), n));
        } else if (!inButton && !own.isEmpty()) {
            out.add(new BloomWork.Item("text", own, "", false, false, false, n));
        }
        for (int i = 0; i < n.getChildCount(); i++) walk(n.getChild(i), out, deep + 1, inButton || press);
    }

    private static String own(AccessibilityNodeInfo n) {
        CharSequence t = n.getText() != null && n.getText().length() > 0 ? n.getText() : n.getContentDescription();
        return t == null || n.isPassword() ? "" : t.toString().trim();
    }

    /** The words of a button that is made of several parts, without those of buttons inside it. */
    private static void gather(AccessibilityNodeInfo n, StringBuilder sb, int deep) {
        for (int i = 0; i < n.getChildCount() && sb.length() < 160 && deep < 8; i++) {
            AccessibilityNodeInfo c = n.getChild(i);
            if (c == null || c.isClickable() || c.isEditable()) continue;
            String t = own(c);
            if (!t.isEmpty()) sb.append(sb.length() > 0 ? ", " : "").append(t);
            gather(c, sb, deep + 1);
        }
    }

    private static String id(AccessibilityNodeInfo n) {
        String id = n.getViewIdResourceName();
        return id == null ? "" : id.replaceFirst("^.*/", "").replace('_', ' ').trim();
    }

    boolean tap(BloomWork.Item it) {
        AccessibilityNodeInfo n = (AccessibilityNodeInfo) it.node;
        if (!n.refresh()) return false;  // it is no longer there: never tap on what took its place
        for (AccessibilityNodeInfo p = n; p != null; p = p.getParent()) {
            if (p.isClickable() && p.isEnabled()) {
                if (p.performAction(AccessibilityNodeInfo.ACTION_CLICK)) return true;
                break;
            }
        }
        Rect r = new Rect();
        n.getBoundsInScreen(r);
        if (r.isEmpty()) return false;
        Path p = new Path();
        p.moveTo(r.exactCenterX(), r.exactCenterY());
        return dispatchGesture(new GestureDescription.Builder().addStroke(new GestureDescription.StrokeDescription(p, 0, 60)).build(), null, null);
    }

    boolean type(BloomWork.Item it, String text) {
        AccessibilityNodeInfo n = (AccessibilityNodeInfo) it.node;
        if (!n.refresh() || n.isPassword()) return false;
        n.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
        Bundle b = new Bundle();
        b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text);
        return n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, b);
    }

    boolean scroll(String where) {
        DisplayMetrics d = getResources().getDisplayMetrics();
        boolean side = where.equals("left") || where.equals("right");
        float x = d.widthPixels / 2f, y = d.heightPixels * 0.5f, far = side ? d.widthPixels * 0.32f : d.heightPixels * 0.24f;
        boolean on = where.equals("down") || where.equals("right");  // to see more below, the finger goes up
        Path p = new Path();
        p.moveTo(side ? x + (on ? far : -far) : x, side ? y : y + (on ? far : -far));
        p.lineTo(side ? x - (on ? far : -far) : x, side ? y : y - (on ? far : -far));
        return dispatchGesture(new GestureDescription.Builder().addStroke(new GestureDescription.StrokeDescription(p, 0, 320)).build(), null, null);
    }

    boolean key(String name) {
        switch (name) {
            case "home": return performGlobalAction(GLOBAL_ACTION_HOME);
            case "recents": return performGlobalAction(GLOBAL_ACTION_RECENTS);
            case "enter": {
                AccessibilityNodeInfo r = root(), f = r == null ? null : r.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
                return f != null && Build.VERSION.SDK_INT >= 30 && !f.isPassword()
                        && f.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.getId());
            }
            default: return performGlobalAction(GLOBAL_ACTION_BACK);
        }
    }
}
