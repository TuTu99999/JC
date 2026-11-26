package releasepass.card;

import javacard.framework.*;
import javacard.security.*;
import javacardx.crypto.Cipher;

/** Encrypted double-buffered records. Only small metadata updates enter a transaction. */
final class CardRecords {
    static final short CAPACITY = 32;
    static final short ROUNDS = 10000;
    private static final short STRIDE = 1088;
    private static final short HEADER = 26;
    private final byte[] profile0 = new byte[576];
    private final byte[] profile1 = new byte[576];
    private final byte[] receipts0a = new byte[17408];
    private final byte[] receipts0b = new byte[17408];
    private final byte[] receipts1a = new byte[17408];
    private final byte[] receipts1b = new byte[17408];
    private final byte[] active = new byte[33];
    private final byte[] salts = new byte[32];
    private final byte[] secret = new byte[32];
    private final byte[] counter = new byte[8];
    private byte saltSlot;
    private short count;
    // Share the applet APDU scratch instead of reserving another plaintext buffer.
    private final byte[] work;
    private final byte[] kdf = JCSystem.makeTransientByteArray((short)192, JCSystem.CLEAR_ON_DESELECT);
    private final AESKey enc = key();
    private final AESKey mac = key();
    private final AESKey newEnc = key();
    private final AESKey newMac = key();
    private final CardHmac hmac = new CardHmac();
    private final RandomData random = RandomData.getInstance(RandomData.ALG_SECURE_RANDOM);
    private final Cipher cipher = Cipher.getInstance(Cipher.ALG_AES_BLOCK_128_CBC_NOPAD, false);
    private final Signature cmac = Signature.getInstance(Signature.ALG_AES_CMAC_128, false);

    CardRecords(byte[] scratch) { work = scratch; }

    private static AESKey key() {
        return (AESKey)KeyBuilder.buildKey(KeyBuilder.TYPE_AES_TRANSIENT_DESELECT, KeyBuilder.LENGTH_AES_128, false);
    }

    void clearWork() {
        Util.arrayFillNonAtomic(kdf, (short)0, (short)kdf.length, (byte)0);
        hmac.clear();
    }

    void clear() {
        enc.clearKey(); mac.clearKey(); newEnc.clearKey(); newMac.clearKey();
        clearWork();
    }

    void pinFingerprint(byte[] input, short start, short length, byte[] output, short offset) {
        try {
            hmac.init(secret, (short)0, (short)secret.length);
            Util.arrayCopyNonAtomic(Domains.PIN_HISTORY, (short)0, kdf, (short)0, (short)Domains.PIN_HISTORY.length);
            Util.arrayCopyNonAtomic(input, start, kdf, (short)Domains.PIN_HISTORY.length, length);
            hmac.sign(kdf, (short)0, (short)(Domains.PIN_HISTORY.length + length), output, offset);
        } finally {
            clearWork();
        }
    }

    private byte[] bank(short record, byte side) {
        if (record == 0) return side == 0 ? profile0 : profile1;
        if (record <= 16) return side == 0 ? receipts0a : receipts1a;
        return side == 0 ? receipts0b : receipts1b;
    }

    private short offset(short record) {
        if (record == 0) return 0;
        return (short)((short)((short)(record - 1) % 16) * STRIDE);
    }

    private void derive(byte[] pin, short start, short length, byte side, boolean next) {
        try {
            Util.arrayFillNonAtomic(kdf, (short)0, (short)kdf.length, (byte)0);
            hmac.init(pin, start, length);
            Util.arrayCopyNonAtomic(salts, (short)(side * 16), kdf, (short)0, (short)16);
            kdf[19] = 1;
            hmac.sign(kdf, (short)0, (short)20, kdf, (short)32);
            Util.arrayCopyNonAtomic(kdf, (short)32, kdf, (short)64, (short)32);
            for (short round = 1; round < ROUNDS; round++) {
                hmac.sign(kdf, (short)32, (short)32, kdf, (short)96);
                for (short i = 0; i < 32; i++) kdf[(short)(64 + i)] ^= kdf[(short)(96 + i)];
                Util.arrayCopyNonAtomic(kdf, (short)96, kdf, (short)32, (short)32);
            }
            hmac.init(secret, (short)0, (short)32);
            Util.arrayCopyNonAtomic(Domains.KDF_ENC, (short)0, kdf, (short)0, (short)Domains.KDF_ENC.length);
            Util.arrayCopyNonAtomic(kdf, (short)64, kdf, (short)Domains.KDF_ENC.length, (short)32);
            hmac.sign(kdf, (short)0, (short)(Domains.KDF_ENC.length + 32), kdf, (short)128);
            (next ? newEnc : enc).setKey(kdf, (short)128);
            Util.arrayCopyNonAtomic(Domains.KDF_MAC, (short)0, kdf, (short)0, (short)Domains.KDF_MAC.length);
            Util.arrayCopyNonAtomic(kdf, (short)64, kdf, (short)Domains.KDF_MAC.length, (short)32);
            hmac.sign(kdf, (short)0, (short)(Domains.KDF_MAC.length + 32), kdf, (short)128);
            (next ? newMac : mac).setKey(kdf, (short)128);
        } finally {
            Util.arrayFillNonAtomic(kdf, (short)0, (short)kdf.length, (byte)0);
            hmac.clear();
        }
    }

    void initialize(byte[] pin, short start, short length, byte[] profile, short po, short pl) {
        random.generateData(secret, (short)0, (short)32);
        random.generateData(salts, (short)0, (short)16);
        derive(pin, start, length, (byte)0, false);
        // The initial record becomes visible only when PERSONALIZE commits.
        active[0] = 1;
        stage((short)0, profile, po, pl, false);
        active[0] = 0;
        clear();
    }

    void unlock(byte[] pin, short start, short length) {
        cleanup();
        derive(pin, start, length, saltSlot, false);
        verify((short)0, active[0], false);
    }

    private short verify(short record, byte side, boolean next) {
        byte[] data = bank(record, side);
        short base = offset(record);
        short length = Util.getShort(data, (short)(base + 24));
        short maximum = record == 0 ? (short)528 : (short)1040;
        if (data[base] != 1 || data[(short)(base + 1)] != (record == 0 ? (byte)1 : (byte)2)
                || Util.getShort(data, (short)(base + 2)) != record
                || CardData.zero(data, (short)(base + 4), (short)4)
                || length <= 0 || length > maximum || length % 16 != 0) {
            ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        }
        cmac.init(next ? newMac : mac, Signature.MODE_VERIFY);
        if (!cmac.verify(data, base, (short)(HEADER + length), data,
                (short)(base + HEADER + length), (short)16)) {
            ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        }
        return length;
    }

    short read(short record, byte[] output, short out) {
        if (record < 0 || record > count) ISOException.throwIt(ISO7816.SW_FILE_NOT_FOUND);
        byte[] data = bank(record, active[record]);
        short base = offset(record);
        short length = verify(record, active[record], false);
        cipher.init(enc, Cipher.MODE_DECRYPT, data, (short)(base + 8), (short)16);
        cipher.doFinal(data, (short)(base + HEADER), length, output, out);
        short end = (short)(out + length - 1);
        while (end >= out && output[end] == 0) end--;
        if (end < out || output[end] != (byte)0x80 || (short)(out + length - end) > 16) {
            ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        }
        return (short)(end - out);
    }

    private void stage(short record, byte[] input, short start, short length, boolean next) {
        short maximum = record == 0 ? (short)512 : (short)1024;
        if (length < 0 || length > maximum) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        byte side = (byte)(1 - active[record]);
        byte[] data = bank(record, side);
        short base = offset(record);
        byte[] old = bank(record, active[record]);
        data[base] = 1; data[(short)(base + 1)] = record == 0 ? (byte)1 : (byte)2;
        Util.setShort(data, (short)(base + 2), record);
        Util.arrayCopyNonAtomic(old, (short)(base + 4), data, (short)(base + 4), (short)4);
        CardData.increment(data, (short)(base + 4), (short)4);
        random.generateData(data, (short)(base + 8), (short)16);
        short padded = (short)(((length / 16) + 1) * 16);
        Util.arrayCopyNonAtomic(input, start, work, (short)0, length);
        Util.arrayFillNonAtomic(work, length, (short)(padded - length), (byte)0);
        work[length] = (byte)0x80;
        Util.setShort(data, (short)(base + 24), padded);
        cipher.init(next ? newEnc : enc, Cipher.MODE_ENCRYPT, data, (short)(base + 8), (short)16);
        cipher.doFinal(work, (short)0, padded, data, (short)(base + HEADER));
        cmac.init(next ? newMac : mac, Signature.MODE_SIGN);
        cmac.sign(data, base, (short)(HEADER + padded), data, (short)(base + HEADER + padded));
        verify(record, side, next);
    }

    void updateProfile(byte[] profile, short length) {
        stage((short)0, profile, (short)0, length, false);
        JCSystem.beginTransaction();
        active[0] = (byte)(1 - active[0]);
        JCSystem.commitTransaction();
        cleanup();
    }

    void preparePinChange(byte[] pin, short start, short length) {
        byte next = (byte)(1 - saltSlot);
        random.generateData(salts, (short)(next * 16), (short)16);
        derive(pin, start, length, next, true);
        for (short record = 0; record <= count; record++) {
            short size = read(record, work, (short)0);
            stage(record, work, (short)0, size, true);
        }
    }

    // Caller commits these pointer updates atomically with OwnerPIN.update.
    void activatePinChange() {
        for (short record = 0; record <= count; record++) active[record] = (byte)(1 - active[record]);
        saltSlot = (byte)(1 - saltSlot);
    }

    void nextCounter(byte[] output, short out) {
        if (count == CAPACITY) ISOException.throwIt(ISO7816.SW_FILE_FULL);
        Util.arrayCopyNonAtomic(counter, (short)0, output, out, (short)8);
        CardData.increment(output, out, (short)8);
    }

    void append(byte[] receipt, short start, short length, byte[] next, short nextOffset) {
        short record = (short)(count + 1);
        if (record > CAPACITY) ISOException.throwIt(ISO7816.SW_FILE_FULL);
        stage(record, receipt, start, length, false);
        JCSystem.beginTransaction();
        active[record] = (byte)(1 - active[record]);
        Util.arrayCopy(next, nextOffset, counter, (short)0, (short)8);
        count = record;
        JCSystem.commitTransaction();
        cleanup();
    }

    void cleanup() {
        for (short record = 0; record <= count; record++) {
            byte[] data = bank(record, (byte)(1 - active[record]));
            Util.arrayFillNonAtomic(data, offset(record), record == 0 ? (short)576 : STRIDE, (byte)0);
        }
        Util.arrayFillNonAtomic(salts, (short)((1 - saltSlot) * 16), (short)16, (byte)0);
    }

    short count() { return count; }

    void archive(short expectedCount,byte[] expectedCounter,short position) {
        if(expectedCount!=count || Util.arrayCompare(counter,(short)0,expectedCounter,position,(short)8)!=0)
            ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        JCSystem.beginTransaction();
        count=0;
        JCSystem.commitTransaction();
        // A crash during wiping is safe: the committed count hides every old slot.
        Util.arrayFillNonAtomic(receipts0a,(short)0,(short)receipts0a.length,(byte)0);
        Util.arrayFillNonAtomic(receipts0b,(short)0,(short)receipts0b.length,(byte)0);
        Util.arrayFillNonAtomic(receipts1a,(short)0,(short)receipts1a.length,(byte)0);
        Util.arrayFillNonAtomic(receipts1b,(short)0,(short)receipts1b.length,(byte)0);
    }

    short information(byte[] output) {
        output[0] = 1;
        Util.setShort(output, (short)1, ROUNDS);
        Util.arrayCopyNonAtomic(salts, (short)(saltSlot * 16), output, (short)3, (short)16);
        Util.setShort(output, (short)19, count);
        Util.setShort(output, (short)21, CAPACITY);
        Util.setShort(output, (short)23, (short)512);
        Util.setShort(output, (short)25, (short)1024);
        Util.arrayCopyNonAtomic(counter, (short)0, output, (short)27, (short)8);
        return 35;
    }
}
