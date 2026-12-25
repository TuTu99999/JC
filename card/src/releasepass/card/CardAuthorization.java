package releasepass.card;

import javacard.framework.*;
import javacard.security.*;

/**
 * Fresh one-operation online grant. Persistent denial cannot be undone by
 * reset.
 */
final class CardAuthorization {
    private static final byte CHALLENGE_PENDING = 0;
    private static final byte GRANT_READY = 1;
    private static final byte GRANTED_INSTRUCTION = 2;
    private static final byte GRANT_FLAGS = 3;
    private static final byte FLAG_ACTIVE = 1;
    private static final byte FLAGS_ACTIVE_PIN_KEY = 7;
    private static final byte FLAG_RELEASE_ALLOWED = 8;

    // One-operation permissions are RAM only; reset/deselect discards them.
    private final byte[] nonce = JCSystem.makeTransientByteArray((short) 32, JCSystem.CLEAR_ON_DESELECT);
    private final byte[] payloadHash = JCSystem.makeTransientByteArray((short) 32,
            JCSystem.CLEAR_ON_DESELECT);
    private final byte[] control = JCSystem.makeTransientByteArray((short) 4, JCSystem.CLEAR_ON_DESELECT);
    // Persist the highest authority-signed time and denial across power loss.
    // The card has no wall clock: window() uses this trusted time watermark.
    private final byte[] trustedTime = new byte[8];
    private final RandomData random = RandomData.getInstance(RandomData.ALG_SECURE_RANDOM);
    private boolean revoked;

    void clear() {
        Util.arrayFillNonAtomic(nonce, (short) 0, (short) 32, (byte) 0);
        Util.arrayFillNonAtomic(payloadHash, (short) 0, (short) 32, (byte) 0);
        Util.arrayFillNonAtomic(control, (short) 0, (short) 4, (byte) 0);
    }

    void requireActive() {
        if (revoked)
            ISOException.throwIt((short) 0x6984);
    }

    short challenge(byte[] out) {
        requireActive();
        clear();
        random.generateData(nonce, (short) 0, (short) 32);
        control[CHALLENGE_PENDING] = 1;
        Util.arrayCopyNonAtomic(nonce, (short) 0, out, (short) 0, (short) 32);
        return 32;
    }

    private short compare(byte[] data, short one, byte[] other, short two) {
        return CardData.compareUnsigned(data, one, other, two, (short) 8);
    }

    void accept(byte[] data, short total, byte[] identity, ECPublicKey key, Signature signature) {
        requireActive();
        boolean pending = control[CHALLENGE_PENDING] == 1;
        control[CHALLENGE_PENDING] = 0;
        control[GRANT_READY] = 0;
        short length = (short) (Domains.CARD_GRANT.length + 124);
        if (!pending || total < (short) (length + 3) || Util.getShort(data, (short) 0) != length
                || Util.arrayCompare(data, (short) 2, Domains.CARD_GRANT, (short) 0,
                        (short) Domains.CARD_GRANT.length) != 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        short sigOffset = (short) (length + 3), sigLength = (short) (data[(short) (length + 2)] & 255);
        if (sigLength < 8 || sigLength > 80 || (short) (sigOffset + sigLength) != total)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        signature.init(key, Signature.MODE_VERIFY);
        if (!signature.verify(data, (short) 2, length, data, sigOffset, sigLength))
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        short start = (short) (2 + Domains.CARD_GRANT.length);
        if (Util.arrayCompare(data, start, identity, (short) 2, (short) 16) != 0
                || Util.arrayCompare(data, (short) (start + 16), identity, (short) 18, (short) 16) != 0
                || Util.arrayCompare(data, (short) (start + 32), identity, (short) 0, (short) 2) != 0
                || Util.arrayCompare(data, (short) (start + 34), nonce, (short) 0, (short) 32) != 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        short issued = (short) (start + 100);
        if (compare(data, issued, trustedTime, (short) 0) < 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        byte flags = data[(short) (start + 67)];
        JCSystem.beginTransaction();
        Util.arrayCopy(data, issued, trustedTime, (short) 0, (short) 8);
        if ((flags & FLAG_ACTIVE) == 0)
            revoked = true;
        JCSystem.commitTransaction();
        requireActive();
        if ((flags & FLAGS_ACTIVE_PIN_KEY) != FLAGS_ACTIVE_PIN_KEY
                || compare(data, (short) (issued + 8), data, issued) <= 0
                || compare(data, (short) (issued + 16), data, issued) <= 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        control[GRANT_READY] = 1;
        control[GRANTED_INSTRUCTION] = data[(short) (start + 66)];
        control[GRANT_FLAGS] = flags;
        Util.arrayCopyNonAtomic(data, (short) (start + 68), payloadHash, (short) 0, (short) 32);
    }

    void consume(byte ins, byte[] data, short length, MessageDigest sha, short hashOffset) {
        requireActive();
        boolean granted = control[GRANT_READY] == 1 && control[GRANTED_INSTRUCTION] == ins;
        control[GRANT_READY] = 0;
        sha.doFinal(data, (short) 0, length, data, hashOffset);
        if (!granted || Util.arrayCompare(data, hashOffset, payloadHash, (short) 0, (short) 32) != 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
    }

    void recoveryWindow(byte[] data, short issued, short expires) {
        requireActive();
        if (compare(data, issued, trustedTime, (short) 0) < 0
                || compare(data, expires, data, issued) <= 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        Util.arrayCopy(data, issued, trustedTime, (short) 0, (short) 8);
    }

    void requireRelease() {
        if ((control[GRANT_FLAGS] & FLAG_RELEASE_ALLOWED) == 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
    }

    void window(byte[] data, short issued, short expires) {
        if (compare(data, issued, trustedTime, (short) 0) > 0
                || compare(data, expires, trustedTime, (short) 0) <= 0
                || compare(data, expires, data, issued) <= 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
    }
}
