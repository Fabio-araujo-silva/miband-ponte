package nodomain.freeyourgadget.gadgetbridge.util;

import java.util.zip.CRC32;

/** Só os getCRC32 do original (que depende de Android para outras funções), com o mesmo corpo. */
public class CheckSums {
    public static int getCRC32(byte[] seq) {
        CRC32 crc = new CRC32();
        crc.update(seq);
        return (int) (crc.getValue());
    }

    public static int getCRC32(byte[] seq, int offset, int length) {
        CRC32 crc = new CRC32();
        crc.update(seq, offset, length);
        return (int) (crc.getValue());
    }
}
