package nodomain.freeyourgadget.gadgetbridge.service.btle;

/** Só o calcMaxWriteChunk, copiado do original. */
public abstract class AbstractBTLEDeviceSupport {
    public static int calcMaxWriteChunk(int mtu) {
        // the minimum MTU is 23 (Bluetooth spec)
        int safeMtu = Math.max(23, mtu);
        // GATT_MAX_ATTR_LEN: no larger than 512 (Bluetooth spec)
        return Math.min(512, safeMtu - 3);
    }
}
