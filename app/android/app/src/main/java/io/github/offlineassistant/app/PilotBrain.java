package io.github.offlineassistant.app;

import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorCompletionService;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

/**
 * Bloom's line to the AI provider. Everything here is about a short wait: the quickest model first, little or no
 * thinking before the answer, one warm connection that is used again, and a second model that is asked as well when
 * the first one takes too long. The key stays in memory and is never written down or logged.
 */
final class PilotBrain {
    /** How long one model may be silent before the next one is asked too. */
    private static final long HEDGE_MS = 2600;
    private static final long LIMIT_MS = 15000;
    private static final int MAX_TOKENS = 1000;

    static final class HttpError extends IOException {
        final int code;
        HttpError(int code) { super("HTTP " + code); this.code = code; }
    }

    /** One question on its way. It can be taken back, e.g. when the person goes on speaking. */
    static final class Turn {
        volatile boolean cancelled;
        private final Set<HttpURLConnection> lines = Collections.newSetFromMap(new ConcurrentHashMap<>());
        void cancel() {
            cancelled = true;
            List<HttpURLConnection> open = new ArrayList<>(lines);
            if (!open.isEmpty()) new Thread(() -> { for (HttpURLConnection c : open) try { c.disconnect(); } catch (Exception ignored) {} }).start();
        }
    }

    private volatile String kind = "", key = "", base = "";
    private volatile List<String> models = new ArrayList<>();
    private volatile String good = "";
    private final Map<String, Long> resting = new ConcurrentHashMap<>();
    private final Set<String> plain = Collections.newSetFromMap(new ConcurrentHashMap<>());
    private final ExecutorService net = Executors.newCachedThreadPool();
    private volatile long lastUse;

    void configure(String providerKind, String apiKey, String baseUrl, String model, Collection<String> quickest) {
        kind = low(providerKind);
        key = apiKey == null ? "" : apiKey.trim();
        base = baseUrl == null ? "" : baseUrl.trim().replaceAll("/+$", "");
        Set<String> list = new LinkedHashSet<>();
        String own = model == null ? "" : model.trim().replaceFirst("^models/", "");
        if (!own.isEmpty() && !"auto".equalsIgnoreCase(own)) list.add(own);
        if (quickest != null) for (String m : quickest) if (m != null && !m.trim().isEmpty()) list.add(m.trim().replaceFirst("^models/", ""));
        Collections.addAll(list, usual(kind));
        models = new ArrayList<>(list);
        good = "";
        resting.clear();
    }

    void close() { net.shutdownNow(); key = ""; }

    boolean hasKey() { return !key.isEmpty(); }
    boolean isGemini() { return "gemini".equals(kind) || base.contains("generativelanguage.googleapis.com"); }
    private boolean isGroq() { return "groq".equals(kind) || base.contains("api.groq.com"); }
    private boolean isOpenAi() { return "openai".equals(kind) || base.contains("api.openai.com"); }
    boolean hears() { return hasKey() && (isGemini() || isGroq() || isOpenAi()); }

    /** Used only when the app gave no list of its own (an older web part). */
    private static String[] usual(String kind) {
        switch (kind) {
            case "gemini": return new String[] { "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.6-flash", "gemini-2.5-flash-lite" };
            case "groq": return new String[] { "openai/gpt-oss-20b", "openai/gpt-oss-120b" };
            case "openai": return new String[] { "gpt-6-luna", "gpt-6.1-terra", "gpt-4o-mini" };
            case "anthropic": return new String[] { "claude-haiku-5-5", "claude-sonnet-5-6" };
            case "cerebras": return new String[] { "gpt-oss-120b" };
            case "deepseek": return new String[] { "deepseek-flash" };
            case "mistral": return new String[] { "mistral-small-latest" };
            case "xai": return new String[] { "grok-4.7" };
            case "perplexity": return new String[] { "sonar" };
            default: return new String[0];
        }
    }

    private static String defaultBase(String kind) {
        switch (kind) {
            case "groq": return "https://api.groq.com/openai/v1";
            case "openrouter": return "https://openrouter.ai/api/v1";
            case "github": return "https://models.inference.ai.azure.com";
            case "cerebras": return "https://api.cerebras.ai/v1";
            case "deepseek": return "https://api.deepseek.com/v1";
            case "mistral": return "https://api.mistral.ai/v1";
            case "xai": return "https://api.x.ai/v1";
            case "perplexity": return "https://api.perplexity.ai";
            case "nvidia": return "https://integrate.api.nvidia.com/v1";
            case "sambanova": return "https://api.sambanova.ai/v1";
            case "together": return "https://api.together.xyz/v1";
            case "fireworks": return "https://api.fireworks.ai/inference/v1";
            case "huggingface": return "https://router.huggingface.co/v1";
            case "anthropic": return "https://api.anthropic.com/v1";
            case "gemini": return "https://generativelanguage.googleapis.com/v1beta";
            default: return "https://api.openai.com/v1";
        }
    }
    private String root() {
        String r = base.isEmpty() ? defaultBase(kind) : base;
        return isGemini() ? r.replaceFirst("/openai$", "") : r;
    }

    private static String low(String s) { return s == null ? "" : s.trim().toLowerCase(Locale.US); }

    /** Opens the connection while the person is still speaking, so the question itself does not wait for it. */
    void warmUp() {
        if (!hasKey() || System.currentTimeMillis() - lastUse < 45_000) return;
        lastUse = System.currentTimeMillis();
        try {
            net.execute(() -> {
                try {
                    URL u = new URL(root());
                    HttpURLConnection c = (HttpURLConnection) new URL(u.getProtocol(), u.getHost(), u.getPort(), "/").openConnection();
                    c.setConnectTimeout(5000);
                    c.setReadTimeout(5000);
                    int code = c.getResponseCode();
                    read(code >= 400 ? c.getErrorStream() : c.getInputStream());
                } catch (Exception ignored) {}
            });
        } catch (Exception ignored) {}
    }

    /** Sound in, Bloom's answer out, in one step. Gemini only. */
    String hear(Turn turn, String system, String instruction, PilotAudio.Clip clip) throws Exception {
        JSONArray parts = new JSONArray()
                .put(new JSONObject().put("text", instruction))
                .put(new JSONObject().put("inlineData", new JSONObject()
                        .put("mimeType", clip.mime)
                        .put("data", Base64.encodeToString(clip.bytes, Base64.NO_WRAP))));
        return firstAnswer(turn, m -> gemini(turn, m, system, parts, true));
    }

    /** Words in, Bloom's answer out. */
    String ask(Turn turn, String system, String text) throws Exception { return ask(turn, system, text, true); }

    String ask(Turn turn, String system, String text, boolean json) throws Exception {
        if (isGemini()) {
            JSONArray parts = new JSONArray().put(new JSONObject().put("text", text));
            return firstAnswer(turn, m -> gemini(turn, m, system, parts, json));
        }
        if ("anthropic".equals(kind)) return firstAnswer(turn, m -> claude(turn, m, system, text));
        return firstAnswer(turn, m -> openAiStyle(turn, m, system, text));
    }

    private interface Ask { String with(String model) throws Exception; }

    /** The first good answer. A model that fails is followed by the next at once; one that is slow gets company. */
    private String firstAnswer(Turn turn, Ask ask) throws Exception {
        List<String> order = new ArrayList<>();
        long now = System.currentTimeMillis();
        if (!good.isEmpty() && !rests(good, now)) order.add(good);
        for (String m : models) if (!order.contains(m) && !rests(m, now)) order.add(m);
        for (String m : models) if (!order.contains(m)) order.add(m);
        if (order.isEmpty()) throw new HttpError(404);

        ExecutorCompletionService<String[]> race = new ExecutorCompletionService<>(net);
        List<Future<String[]>> running = new ArrayList<>();
        int next = 0, open = 0;
        Exception last = null;
        long end = now + LIMIT_MS;
        try {
            while (!turn.cancelled && System.currentTimeMillis() < end) {
                if (open == 0) {
                    if (next >= Math.min(order.size(), 5)) break;
                    running.add(race.submit(job(ask, order.get(next++))));
                    open++;
                }
                Future<String[]> done = race.poll(open == 1 && next < order.size() ? HEDGE_MS : 400, TimeUnit.MILLISECONDS);
                if (done == null) {
                    if (open == 1 && next < order.size()) { running.add(race.submit(job(ask, order.get(next++)))); open++; }
                    continue;
                }
                open--;
                try {
                    String[] r = done.get();
                    good = r[0];
                    lastUse = System.currentTimeMillis();
                    return r[1];
                } catch (ExecutionException e) {
                    last = e.getCause() instanceof Exception ? (Exception) e.getCause() : e;
                    if (last instanceof HttpError && (((HttpError) last).code == 401 || ((HttpError) last).code == 403)) throw last;
                    if (!(last instanceof HttpError) && !(last instanceof JSONException) && next >= 2) throw last;  // no internet: more models do not help
                }
            }
        } finally {
            for (Future<String[]> f : running) f.cancel(true);
        }
        throw last != null ? last : new IOException("No answer");
    }

    private Callable<String[]> job(Ask ask, String model) {
        return () -> {
            try {
                String text = ask.with(model).trim();
                if (text.isEmpty()) throw new JSONException("empty answer");
                return new String[] { model, text };
            } catch (HttpError e) {
                long rest = e.code == 404 ? 3_600_000L : e.code == 429 || e.code >= 500 ? 120_000L : 0L;
                if (rest > 0) resting.put(model, System.currentTimeMillis() + rest);
                if (model.equals(good)) good = "";
                throw e;
            }
        };
    }
    private boolean rests(String m, long now) { Long t = resting.get(m); return t != null && t > now; }

    private String gemini(Turn turn, String model, String system, JSONArray parts, boolean json) throws Exception {
        String m = low(model);
        JSONObject cfg = new JSONObject().put("temperature", 0.2).put("maxOutputTokens", MAX_TOKENS);
        if (json && m.startsWith("gemini-")) cfg.put("responseMimeType", "application/json");
        JSONObject think = m.matches("gemini-2\\.5-(?!pro).*") ? new JSONObject().put("thinkingBudget", 0)
                : m.matches("gemini-(4|3\\.8).*|gemini-.*pro.*") ? new JSONObject().put("thinkingLevel", "low")
                : m.matches("gemini-([3-9]|helium).*") ? new JSONObject().put("thinkingLevel", "minimal") : null;
        JSONObject body = new JSONObject()
                .put("systemInstruction", new JSONObject().put("parts", new JSONArray().put(new JSONObject().put("text", system))))
                .put("contents", new JSONArray().put(new JSONObject().put("role", "user").put("parts", parts)))
                .put("generationConfig", cfg);
        String url = root() + "/models/" + URLEncoder.encode(model, "UTF-8") + ":generateContent";
        JSONObject j = new JSONObject(quickly(model, think != null,
                fast -> {
                    if (fast) cfg.put("thinkingConfig", think); else cfg.remove("thinkingConfig");
                    return post(turn, url, body, "x-goog-api-key", key);
                }));
        JSONArray out = j.getJSONArray("candidates").getJSONObject(0).getJSONObject("content").getJSONArray("parts");
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < out.length(); i++) {
            JSONObject p = out.getJSONObject(i);
            if (!p.optBoolean("thought")) sb.append(p.optString("text", ""));
        }
        return sb.toString();
    }

    private String claude(Turn turn, String model, String system, String text) throws Exception {
        String m = low(model);
        boolean off = m.contains("haiku-4-5") || m.contains("haiku-5");
        boolean effort = !off && m.matches(".*(sonnet|opus)-5.*");
        JSONObject body = new JSONObject().put("model", model).put("max_tokens", MAX_TOKENS).put("system", system)
                .put("messages", new JSONArray().put(new JSONObject().put("role", "user").put("content", text)));
        JSONArray content = new JSONObject(quickly(model, off || effort, fast -> {
            body.remove("thinking");
            body.remove("output_config");
            if (fast && off) body.put("thinking", new JSONObject().put("type", "disabled"));
            else if (fast) body.put("output_config", new JSONObject().put("effort", "low"));
            return post(turn, root() + "/messages", body, "x-api-key", key, "anthropic-version", "2023-06-01");
        })).getJSONArray("content");
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < content.length(); i++) {
            if ("text".equals(content.getJSONObject(i).optString("type"))) sb.append(content.getJSONObject(i).optString("text", ""));
        }
        return sb.toString();
    }

    private String openAiStyle(Turn turn, String model, String system, String text) throws Exception {
        String m = low(model).replaceFirst("^.*/", "");
        boolean reasoning = m.matches("(gpt-[5-9]|o[1-9]).*");
        JSONObject body = new JSONObject().put("model", model)
                .put(reasoning ? "max_completion_tokens" : "max_tokens", MAX_TOKENS)
                .put("messages", new JSONArray()
                        .put(new JSONObject().put("role", "system").put("content", system))
                        .put(new JSONObject().put("role", "user").put("content", text)));
        if (!reasoning) body.put("temperature", 0.2);
        String effort = m.contains("gpt-oss") ? "low" : m.matches("gpt-[6-9].*(luna|terra).*") ? "none" : reasoning ? "low"
                : "xai".equals(kind) && m.matches("grok-(4\\.[5-9]|[5-9]).*") ? "low" : isGroq() && m.contains("qwen") ? "none" : "";
        boolean thinkingField = "deepseek".equals(kind) && !m.contains("reasoner");
        boolean router = "openrouter".equals(kind);
        String resp = quickly(model, !effort.isEmpty() || thinkingField || router, fast -> {
            body.remove("reasoning_effort");
            body.remove("thinking");
            body.remove("reasoning");
            if (fast && router) body.put("reasoning", new JSONObject().put("effort", "low"));
            else if (fast && thinkingField) body.put("thinking", new JSONObject().put("type", "disabled"));
            else if (fast) body.put("reasoning_effort", effort);
            return post(turn, root() + "/chat/completions", body, "Authorization", "Bearer " + key, "X-Title", router ? "FULATO" : null);
        });
        JSONObject msg = new JSONObject(resp).getJSONArray("choices").getJSONObject(0).getJSONObject("message");
        return msg.isNull("content") ? "" : msg.optString("content", "");
    }

    private interface Send { String go(boolean fast) throws Exception; }

    /** With the "think little" fields first; a model that refuses them is asked without, now and from then on. */
    private String quickly(String model, boolean has, Send send) throws Exception {
        boolean fast = has && !plain.contains(model);
        try {
            return send.go(fast);
        } catch (HttpError e) {
            if (!fast || (e.code != 400 && e.code != 422)) throw e;
            String r = send.go(false);
            plain.add(model);
            return r;
        }
    }

    /** Sound to words, for Groq and OpenAI. */
    String transcribe(Turn turn, PilotAudio.Clip clip) throws Exception {
        String edge = "----FulatoPilot" + System.nanoTime();
        ByteArrayOutputStream b = new ByteArrayOutputStream(clip.bytes.length + 600);
        b.write(("--" + edge + "\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n"
                + (isGroq() ? "whisper-large-v3-turbo" : "whisper-1") + "\r\n--" + edge
                + "\r\nContent-Disposition: form-data; name=\"temperature\"\r\n\r\n0\r\n--" + edge
                + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\"voice.wav\"\r\nContent-Type: audio/wav\r\n\r\n")
                .getBytes(StandardCharsets.UTF_8));
        b.write(clip.bytes);
        b.write(("\r\n--" + edge + "--\r\n").getBytes(StandardCharsets.UTF_8));
        String resp = send(turn, root() + "/audio/transcriptions", "multipart/form-data; boundary=" + edge, b.toByteArray(), "Authorization", "Bearer " + key);
        return new JSONObject(resp).optString("text", "").trim();
    }

    private String post(Turn turn, String url, JSONObject body, String... headers) throws Exception {
        return send(turn, url, "application/json", body.toString().getBytes(StandardCharsets.UTF_8), headers);
    }

    private String send(Turn turn, String url, String type, byte[] body, String... headers) throws Exception {
        try {
            return sendOnce(turn, url, type, body, headers);
        } catch (HttpError e) {
            throw e;
        } catch (IOException e) {  // a kept connection that the other side had closed meanwhile
            if (turn.cancelled || Thread.currentThread().isInterrupted()) throw e;
            return sendOnce(turn, url, type, body, headers);
        }
    }

    private String sendOnce(Turn turn, String url, String type, byte[] body, String... headers) throws Exception {
        if (turn.cancelled) throw new IOException("cancelled");
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        turn.lines.add(c);
        try {
            c.setRequestMethod("POST");
            c.setConnectTimeout(6000);
            c.setReadTimeout(12000);
            c.setDoOutput(true);
            c.setFixedLengthStreamingMode(body.length);
            c.setRequestProperty("Content-Type", type);
            for (int i = 0; i + 1 < headers.length; i += 2) if (headers[i + 1] != null) c.setRequestProperty(headers[i], headers[i + 1]);
            try (OutputStream os = c.getOutputStream()) { os.write(body); }
            int code = c.getResponseCode();
            String resp = read(code >= 400 ? c.getErrorStream() : c.getInputStream());
            if (code < 200 || code >= 300) throw new HttpError(code);
            return resp;
        } finally {
            turn.lines.remove(c);
        }
    }

    /** Reads to the very end and closes: only then is the connection kept for the next question. */
    private static String read(InputStream is) throws IOException {
        if (is == null) return "";
        try (InputStream in = is) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
            return out.toString("UTF-8");
        }
    }
}
