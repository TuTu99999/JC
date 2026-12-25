package releasepass.card;

import javacard.framework.ISO7816;
import javacard.framework.ISOException;
import javacard.framework.Util;

/**
 * Canonical byte schemas. No JSON, normalization, or host-supplied identity
 * updates.
 */
final class CardData {
    private static final short[] DECISION_SIZES = { 23, 1, 1, 16, 16, 32, 16, 16, 4, 16, 16, 255, 64, 8, 32,
            8, 32, 16, 16, 16, 16, 16, 2, 8, 8 };
    private static final short[] PROFILE_LIMITS = { 1, 128, 64, 128, 128 };
    private static final short[] PROFILE_V3_LIMITS = { 1, 128, 64, 128, 128, 128 };
    private static final short[] ROLLBACK_SIZES = { 23, 1, 1, 16, 16, 32, 16, 16, 4, 16, 16, 255, 64, 8, 32,
            8, 32, 16, 16, 16, 16, 16, 2, 8, 8, 16, 32 };
    private static final short[] REVOCATION_SIZES = { 23, 1, 1, 16, 16, 32, 16, 16, 4, 16, 16, 255, 64, 8, 32,
            8, 32, 16, 16, 16, 16, 16, 2, 8, 8, 16, 32, 32 };
    private static final short[] POSITIVE_FIELDS = { 9, 14, 16, 23, 24, 25 };

    static void invalid() {
        ISOException.throwIt(ISO7816.SW_WRONG_DATA);
    }

    private static short base64Value(byte value) {
        if (value >= 'A' && value <= 'Z')
            return (short) (value - 'A');
        if (value >= 'a' && value <= 'z')
            return (short) (value - 'a' + 26);
        if (value >= '0' && value <= '9')
            return (short) (value - '0' + 52);
        if (value == '+')
            return 62;
        if (value == '/')
            return 63;
        invalid();
        return 0;
    }

    static short decodeTransport(byte[] data, short length) {
        if (length == 0 || length % 4 != 0)
            invalid();
        short output = 0;
        for (short offset = 0; offset < length; offset += 4) {
            short a = base64Value(data[offset]);
            short b = base64Value(data[(short) (offset + 1)]);
            byte third = data[(short) (offset + 2)], fourth = data[(short) (offset + 3)];
            boolean pad2 = third == '=', pad1 = fourth == '=';
            if ((pad2 && !pad1) || ((pad1 || pad2) && (short) (offset + 4) != length))
                invalid();
            short c = pad2 ? (short) 0 : base64Value(third);
            short d = pad1 ? (short) 0 : base64Value(fourth);
            if ((pad2 && (b & 15) != 0) || (pad1 && !pad2 && (c & 3) != 0))
                invalid();
            data[output++] = (byte) ((a << 2) | (b >> 4));
            if (!pad2)
                data[output++] = (byte) ((b << 4) | (c >> 2));
            if (!pad1)
                data[output++] = (byte) ((c << 6) | d);
        }
        Util.arrayFillNonAtomic(data, output, (short) (length - output), (byte) 0);
        return output;
    }

    static short field(byte[] data, short start, short tag) {
        short offset = start;
        for (short current = 1; current < tag; current++) {
            offset += (short) (4 + Util.getShort(data, (short) (offset + 2)));
        }
        return (short) (offset + 4);
    }

    static short fieldLength(byte[] data, short start, short tag) {
        return Util.getShort(data, (short) (field(data, start, tag) - 2));
    }

    static void utf8(byte[] data, short offset, short length) {
        short end = (short) (offset + length);
        while (offset < end) {
            short first = (short) (data[offset++] & 255);
            if (first < 128) {
                if (first < 32 || first == 127)
                    invalid();
                continue;
            }
            short count;
            if (first >= 194 && first <= 223)
                count = 1;
            else if (first >= 224 && first <= 239)
                count = 2;
            else if (first >= 240 && first <= 244)
                count = 3;
            else {
                invalid();
                return;
            }
            if ((short) (offset + count) > end)
                invalid();
            short second = (short) (data[offset] & 255);
            if ((first == 224 && second < 160) || (first == 237 && second > 159)
                    || (first == 240 && second < 144) || (first == 244 && second > 143))
                invalid();
            for (short i = 0; i < count; i++) {
                short next = (short) (data[offset++] & 255);
                if (next < 128 || next > 191)
                    invalid();
            }
        }
    }

    private static void ordered(byte[] data, short start, short total, short[] sizes, boolean profile) {
        short offset = start;
        short end = (short) (start + total);
        for (short tag = 1; tag <= sizes.length; tag++) {
            if ((short) (offset + 4) > end || Util.getShort(data, offset) != tag)
                invalid();
            short length = Util.getShort(data, (short) (offset + 2));
            offset += 4;
            if (length < 0 || length > (short) (end - offset))
                invalid();
            boolean text = profile ? tag > 1 : tag == 12 || tag == 13;
            if (text) {
                if (length > sizes[(short) (tag - 1)] || (!profile && length == 0))
                    invalid();
                utf8(data, offset, length);
            } else if (length != sizes[(short) (tag - 1)])
                invalid();
            offset += length;
        }
        if (offset != end)
            invalid();
    }

    static void profile(byte[] data, short offset, short length) {
        if (length < 5 || length > 640)
            invalid();
        byte version = data[(short) (offset + 4)];
        if (version != 1 && version != 2)
            invalid();
        if (version == 1 && length > 512)
            invalid();
        ordered(data, offset, length, version == 1 ? PROFILE_LIMITS : PROFILE_V3_LIMITS, true);
    }

    static void decision(byte[] data, short offset, short length) {
        if (length > 900)
            invalid();
        if (length < 134)
            invalid();
        byte action = data[(short) (offset + 36)];
        if (action < 1 || action > 3)
            invalid();
        short[] sizes = action == 1 ? DECISION_SIZES : action == 2 ? ROLLBACK_SIZES : REVOCATION_SIZES;
        ordered(data, offset, (short) (length - 97), sizes, false);
        short extra = (short) (offset + length - 97);
        for (short i = 0; i < 4; i++) {
            short expected = i == 0 ? (short) 16 : i == 3 ? (short) 1 : (short) 32;
            if (Util.getShort(data, extra) != (short) (sizes.length + i + 1)
                    || Util.getShort(data, (short) (extra + 2)) != expected)
                invalid();
            extra += 4;
            if (CardData.zero(data, extra, expected))
                invalid();
            if (i == 3 && data[extra] != 1 && data[extra] != 2)
                invalid();
            extra += expected;
        }
        if (Util.arrayCompare(data, field(data, offset, (short) 1), Domains.DECISION_V3, (short) 0,
                (short) Domains.DECISION_V3.length) != 0 || data[field(data, offset, (short) 2)] != 2
                || data[field(data, offset, (short) 3)] != action)
            invalid();
        for (short i = 0; i < POSITIVE_FIELDS.length; i++) {
            short tag = POSITIVE_FIELDS[i];
            if (zero(data, field(data, offset, tag), fieldLength(data, offset, tag)))
                invalid();
        }
        if (compareUnsigned(data, field(data, offset, (short) 25), data, field(data, offset, (short) 24),
                (short) 8) <= 0)
            invalid();
        if (Util.arrayCompare(data, field(data, offset, (short) 20), data, field(data, offset, (short) 21),
                (short) 16) == 0)
            invalid();
        short packageOffset = field(data, offset, (short) 12);
        short packageLength = fieldLength(data, offset, (short) 12);
        boolean segmentStart = true;
        boolean hasDot = false;
        for (short i = 0; i < packageLength; i++) {
            byte value = data[(short) (packageOffset + i)];
            boolean letter = (value >= 'a' && value <= 'z') || (value >= 'A' && value <= 'Z') || value == '_';
            if (value == '.' && !segmentStart) {
                segmentStart = true;
                hasDot = true;
            } else {
                if (!letter && (segmentStart || value < '0' || value > '9'))
                    invalid();
                segmentStart = false;
            }
        }
        if (segmentStart || !hasDot)
            invalid();
    }

    static boolean zero(byte[] data, short offset, short length) {
        byte value = 0;
        for (short i = 0; i < length; i++)
            value |= data[(short) (offset + i)];
        return value == 0;
    }

    static short compareUnsigned(byte[] left, short lo, byte[] right, short ro, short length) {
        for (short i = 0; i < length; i++) {
            short difference = (short) ((left[(short) (lo + i)] & 255) - (right[(short) (ro + i)] & 255));
            if (difference != 0)
                return difference;
        }
        return 0;
    }

    static void increment(byte[] data, short offset, short length) {
        for (short i = (short) (offset + length - 1); i >= offset; i--) {
            data[i]++;
            if (data[i] != 0)
                return;
        }
        ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
    }
}
