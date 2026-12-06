package io.github.offlineassistant.app;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.http.SslCertificate;
import android.os.Build;
import android.os.Bundle;

import java.io.ByteArrayInputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.Certificate;
import java.security.cert.CertificateException;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.Locale;

import javax.net.ssl.HostnameVerifier;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLPeerUnverifiedException;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** Stores and verifies the pinned SHA-256 certificate fingerprint for the paired PC. */
final class TlsPinStore {
    private static final String PREFS = "fulato_tls_pin";
    private static final String KEY_HOST = "host";
    private static final String KEY_FP = "fingerprint";

    private TlsPinStore() { }

    static SharedPreferences prefs(Context c) {
        return c.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static String normalize(String fp) {
        if (fp == null) return "";
        String s = fp.trim();
        if (s.toLowerCase(Locale.US).startsWith("sha256:")) {
            s = s.substring(7);
        }
        s = s.replaceAll("[\\s:-]+", "").toLowerCase(Locale.US);
        return s.matches("[0-9a-f]{64}") ? s : "";
    }

    static String extractHost(String baseUrl) {
        if (baseUrl == null || baseUrl.trim().isEmpty()) return "";
        try {
            String host = new URL(baseUrl.trim()).getHost();
            return host == null ? "" : host.trim().toLowerCase(Locale.US);
        } catch (Exception e) {
            return "";
        }
    }

    static void save(Context c, String host, String fp) {
        String h = host == null ? "" : host.trim().toLowerCase(Locale.US);
        String norm = normalize(fp);
        if (h.isEmpty() || norm.isEmpty()) return;
        prefs(c).edit().putString(KEY_HOST, h).putString(KEY_FP, norm).apply();
    }

    static void clear(Context c) {
        prefs(c).edit().remove(KEY_HOST).remove(KEY_FP).apply();
    }

    static String pinnedHost(Context c) {
        return prefs(c).getString(KEY_HOST, "");
    }

    static String pinnedFingerprint(Context c) {
        return prefs(c).getString(KEY_FP, "");
    }

    static String sha256(X509Certificate cert) {
        if (cert == null) return "";
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(cert.getEncoded());
            StringBuilder sb = new StringBuilder(64);
            for (byte b : digest) {
                sb.append(String.format(Locale.US, "%02x", b & 0xff));
            }
            return sb.toString();
        } catch (Exception e) {
            return "";
        }
    }

    static String sha256(SslCertificate sslCert) {
        if (sslCert == null) return "";
        X509Certificate x509 = null;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            x509 = sslCert.getX509Certificate();
        }
        if (x509 == null) {
            try {
                Bundle b = SslCertificate.saveState(sslCert);
                byte[] der = b != null ? b.getByteArray("x509-certificate") : null;
                if (der != null) {
                    x509 = (X509Certificate) CertificateFactory.getInstance("X.509")
                            .generateCertificate(new ByteArrayInputStream(der));
                }
            } catch (Exception ignored) {
                return "";
            }
        }
        return sha256(x509);
    }

    static boolean matches(Context c, String host, X509Certificate cert) {
        return matchesHash(c, host, sha256(cert));
    }

    static boolean matches(Context c, String host, SslCertificate cert) {
        return matchesHash(c, host, sha256(cert));
    }

    private static boolean matchesHash(Context c, String host, String actualHex) {
        if (host == null || host.trim().isEmpty() || actualHex == null || actualHex.length() != 64) {
            return false;
        }
        String pinnedH = pinnedHost(c);
        String pinnedFp = normalize(pinnedFingerprint(c));
        if (pinnedH.isEmpty() || pinnedFp.isEmpty()) {
            return false;
        }
        if (!pinnedH.equalsIgnoreCase(host.trim())) {
            return false;
        }
        return MessageDigest.isEqual(
                pinnedFp.getBytes(StandardCharsets.US_ASCII),
                actualHex.toLowerCase(Locale.US).getBytes(StandardCharsets.US_ASCII)
        );
    }

    static void applyToConnection(Context c, HttpsURLConnection conn) throws Exception {
        final Context appCtx = c.getApplicationContext();
        final String targetHost = conn.getURL() != null ? conn.getURL().getHost() : "";
        TrustManager[] tms = new TrustManager[] {
                new X509TrustManager() {
                    @Override
                    public void checkClientTrusted(X509Certificate[] chain, String authType) throws CertificateException {
                        throw new CertificateException("Client certificates are not supported");
                    }

                    @Override
                    public void checkServerTrusted(X509Certificate[] chain, String authType) throws CertificateException {
                        if (chain == null || chain.length == 0 || !matches(appCtx, targetHost, chain[0])) {
                            throw new CertificateException("TLS certificate pin mismatch");
                        }
                    }

                    @Override
                    public X509Certificate[] getAcceptedIssuers() {
                        return new X509Certificate[0];
                    }
                }
        };
        SSLContext sc = SSLContext.getInstance("TLS");
        sc.init(null, tms, new SecureRandom());
        conn.setSSLSocketFactory(sc.getSocketFactory());
        HostnameVerifier verifier = (hostname, session) -> {
            try {
                Certificate[] certs = session.getPeerCertificates();
                return certs != null && certs.length > 0 && certs[0] instanceof X509Certificate
                        && matches(appCtx, hostname, (X509Certificate) certs[0]);
            } catch (SSLPeerUnverifiedException e) {
                return false;
            }
        };
        conn.setHostnameVerifier(verifier);
    }
}
