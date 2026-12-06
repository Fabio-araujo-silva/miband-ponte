package org.apache.commons.lang3;

import java.util.Arrays;

/** Só o subarray usado pelo Huami2021ChunkedDecoder, com a mesma semântica do commons-lang3. */
public final class ArrayUtils {
    private ArrayUtils() {}

    public static byte[] subarray(byte[] array, int start, int end) {
        if (array == null) return null;
        start = Math.max(start, 0);
        end = Math.min(end, array.length);
        if (end <= start) return new byte[0];
        return Arrays.copyOfRange(array, start, end);
    }
}
