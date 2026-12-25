package releasepass.card;

import javacard.framework.JCSystem;
import javacard.framework.Util;
import javacard.security.CryptoException;
import javacard.security.MessageDigest;

/** RFC 2104 HMAC-SHA256 using the card SHA-256 engine. No host-side KDF. */
final class CardHmac {
    private static final short BLOCK_LENGTH = 64;
    private static final short DIGEST_LENGTH = 32;
    private static final short INNER_PAD = 0;
    private static final short OUTER_PAD = 64;
    private static final short INNER_DIGEST = 128;
    private static final short INITIALIZED = 160;
    private final MessageDigest digest;
    CardHmac(MessageDigest sharedDigest) { digest=sharedDigest; }
    // ipad[64] || opad[64] || inner digest[32] || initialized flag[1].
    private final byte[] work = JCSystem.makeTransientByteArray((short) 161, JCSystem.CLEAR_ON_DESELECT);

    void clear() {
        Util.arrayFillNonAtomic(work, (short) 0, (short) work.length, (byte) 0);
        digest.reset();
    }

    void init(byte[] key, short offset, short length) {
        clear();
        if (length < 0)
            CryptoException.throwIt(CryptoException.ILLEGAL_VALUE);
        if (length > BLOCK_LENGTH) {
            digest.doFinal(key, offset, length, work, INNER_DIGEST);
            key = work;
            offset = INNER_DIGEST;
            length = DIGEST_LENGTH;
        }
        Util.arrayFillNonAtomic(work, INNER_PAD, BLOCK_LENGTH, (byte) 0x36);
        Util.arrayFillNonAtomic(work, OUTER_PAD, BLOCK_LENGTH, (byte) 0x5c);
        for (short i = 0; i < length; i++) {
            work[i] ^= key[(short) (offset + i)];
            work[(short) (OUTER_PAD + i)] ^= key[(short) (offset + i)];
        }
        Util.arrayFillNonAtomic(work, INNER_DIGEST, DIGEST_LENGTH, (byte) 0);
        work[INITIALIZED] = 1;
    }

    short sign(byte[] input, short offset, short length, byte[] output, short outputOffset) {
        if (work[INITIALIZED] != 1)
            CryptoException.throwIt(CryptoException.UNINITIALIZED_KEY);
        try {
            digest.reset();
            digest.update(work, INNER_PAD, BLOCK_LENGTH);
            digest.doFinal(input, offset, length, work, INNER_DIGEST);
            digest.update(work, OUTER_PAD, BLOCK_LENGTH);
            return digest.doFinal(work, INNER_DIGEST, DIGEST_LENGTH, output, outputOffset);
        } finally {
            Util.arrayFillNonAtomic(work, INNER_DIGEST, DIGEST_LENGTH, (byte) 0);
        }
    }
}
