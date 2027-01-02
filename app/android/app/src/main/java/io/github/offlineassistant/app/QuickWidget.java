package io.github.offlineassistant.app;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;

/** The bar on the home screen: ask, talk or translate in one tap. It only opens FULATO and shows nothing of anybody's chats. */
public class QuickWidget extends AppWidgetProvider {
    @Override
    public void onUpdate(Context ctx, AppWidgetManager manager, int[] ids) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.quick_widget);
        v.setOnClickPendingIntent(R.id.quick_ask, open(ctx, "ask", 1));
        v.setOnClickPendingIntent(R.id.quick_talk, open(ctx, "talk", 2));
        v.setOnClickPendingIntent(R.id.quick_translate, open(ctx, "translate", 3));
        manager.updateAppWidget(ids, v);
    }

    private static PendingIntent open(Context ctx, String what, int code) {
        Intent i = new Intent(ctx, MainActivity.class).setAction(ShareReceiverPlugin.OPEN).putExtra("what", what)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        return PendingIntent.getActivity(ctx, code, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }
}
