package nodomain.freeyourgadget.gadgetbridge.util;

/** Só o hexdump usado em mensagens de log. */
public final class GB {
    private GB() {}

    public static String hexdump(byte[] buffer) {
        if (buffer == null) return "(null)";
        StringBuilder sb = new StringBuilder();
        for (byte b : buffer) sb.append(String.format("%02x", b));
        return sb.toString();
    }
}
