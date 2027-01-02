package io.github.offlineassistant.app;

import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;

/** The recorded voice as a small file. AAC is about a tenth of a WAV, which is what a mobile connection feels. */
final class PilotAudio {
    static final class Clip {
        final String mime;
        final byte[] bytes;
        Clip(String mime, byte[] bytes) { this.mime = mime; this.bytes = bytes; }
    }

    /** How long the last packing took. On a phone where it costs more than it saves, the WAV goes out as it is. */
    private static volatile long packing = 0;

    private PilotAudio() {}

    /** Quiet speech is raised so it is understood the first time. Returns the same array when it is loud enough. */
    static byte[] louder(byte[] pcm) {
        int max = 0;
        for (int i = 0; i + 1 < pcm.length; i += 2) max = Math.max(max, Math.abs((int) (short) ((pcm[i] & 0xFF) | (pcm[i + 1] << 8))));
        double gain = max > 180 && max < 18000 ? Math.min(3.0, 21000.0 / max) : 1;
        if (gain <= 1.15) return pcm;
        byte[] out = new byte[pcm.length];
        for (int i = 0; i + 1 < pcm.length; i += 2) {
            int v = (int) Math.round((short) ((pcm[i] & 0xFF) | (pcm[i + 1] << 8)) * gain);
            v = Math.max(Short.MIN_VALUE, Math.min(Short.MAX_VALUE, v));
            out[i] = (byte) v;
            out[i + 1] = (byte) (v >> 8);
        }
        return out;
    }

    static Clip wav(byte[] pcm, int rate) {
        ByteBuffer b = ByteBuffer.allocate(44 + pcm.length).order(ByteOrder.LITTLE_ENDIAN);
        b.put("RIFF".getBytes(StandardCharsets.US_ASCII)).putInt(pcm.length + 36).put("WAVEfmt ".getBytes(StandardCharsets.US_ASCII));
        b.putInt(16).putShort((short) 1).putShort((short) 1).putInt(rate).putInt(rate * 2).putShort((short) 2).putShort((short) 16);
        b.put("data".getBytes(StandardCharsets.US_ASCII)).putInt(pcm.length).put(pcm);
        return new Clip("audio/wav", b.array());
    }

    /** AAC in ADTS form (16 kHz, one channel), or a WAV when this phone's encoder does not want to. */
    static Clip small(byte[] pcm, int rate) {
        if (rate != 16000 || packing > 180) return wav(pcm, rate);
        long began = System.currentTimeMillis();
        MediaCodec codec = null;
        try {
            MediaFormat f = MediaFormat.createAudioFormat(MediaFormat.MIMETYPE_AUDIO_AAC, rate, 1);
            f.setInteger(MediaFormat.KEY_AAC_PROFILE, MediaCodecInfo.CodecProfileLevel.AACObjectLC);
            f.setInteger(MediaFormat.KEY_BIT_RATE, 32000);
            f.setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, 8192);
            codec = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_AUDIO_AAC);
            codec.configure(f, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
            codec.start();
            ByteArrayOutputStream out = new ByteArrayOutputStream(pcm.length / 6);
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            int at = 0;
            boolean fed = false;
            long end = began + 500;
            while (System.currentTimeMillis() < end) {
                if (!fed) {
                    int i = codec.dequeueInputBuffer(2000);
                    if (i >= 0) {
                        ByteBuffer in = codec.getInputBuffer(i);
                        int n = in == null ? 0 : Math.min(Math.min(in.capacity(), 8192), pcm.length - at);
                        if (in != null) { in.clear(); in.put(pcm, at, n); }
                        fed = at + n >= pcm.length;
                        codec.queueInputBuffer(i, 0, n, at / 2 * 1_000_000L / rate, fed ? MediaCodec.BUFFER_FLAG_END_OF_STREAM : 0);
                        at += n;
                    }
                }
                int o = codec.dequeueOutputBuffer(info, fed ? 5000 : 0);
                if (o < 0) continue;
                ByteBuffer got = codec.getOutputBuffer(o);
                if (got != null && info.size > 0 && (info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0) {
                    byte[] frame = new byte[info.size];
                    got.position(info.offset);
                    got.get(frame);
                    int len = frame.length + 7;
                    out.write(0xFF);
                    out.write(0xF1);
                    out.write((1 << 6) | (8 << 2));            // LC, 16 kHz
                    out.write((1 << 6) | (len >> 11));          // one channel
                    out.write((len >> 3) & 0xFF);
                    out.write(((len & 7) << 5) | 0x1F);
                    out.write(0xFC);
                    out.write(frame, 0, frame.length);
                }
                codec.releaseOutputBuffer(o, false);
                if ((info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) {
                    return out.size() > 200 ? new Clip("audio/aac", out.toByteArray()) : wav(pcm, rate);
                }
            }
        } catch (Exception ignored) {
        } finally {
            if (codec != null) {
                try { codec.stop(); } catch (Exception ignored) {}
                try { codec.release(); } catch (Exception ignored) {}
            }
            packing = System.currentTimeMillis() - began;
        }
        return wav(pcm, rate);
    }
}
