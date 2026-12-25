package releasepass.card;

import javacard.framework.*;
import javacard.security.*;

/** Authority-approved PIN retry reset. Never changes PIN, PIN generation or record keys. */
final class CardPinUnlock {
    private static final byte STAGED = 1;
    private static final byte COMPLETE = 2;
    private final byte[] pending = JCSystem.makeTransientByteArray((short) 33, JCSystem.CLEAR_ON_DESELECT);
    private final byte[] counter = new byte[4];
    private final byte[] lastHash = new byte[32];
    private byte phase;

    void clear() { Util.arrayFillNonAtomic(pending, (short) 0, (short) 33, (byte) 0); }

    void guard(byte instruction) {
        if (phase != STAGED) return;
        // A power loss after staging must be reconciled before another PIN attempt.
        if (instruction != CardCommands.UNLOCK_PIN && instruction != CardCommands.UNLOCK_SUPPORT
                && instruction != CardCommands.GET_INFO && instruction != CardCommands.GET_PUBLIC_KEY
                && instruction != CardCommands.GET_PIN_GENERATION && instruction != CardCommands.GET_PROTOCOL_VERSION
                && instruction != CardCommands.GET_CAPABILITIES && instruction != CardCommands.LOGOUT
                && instruction != CardCommands.GET_ONLINE_CHALLENGE && instruction != CardCommands.ACCEPT_ONLINE_GRANT)
            ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
    }

    short support(byte[] work, short length, byte[] identity, PrivateKey key, Signature signature, short output) {
        if (length != 32) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        signature.init(key, Signature.MODE_SIGN);
        signature.update(Domains.PIN_UNLOCK_SUPPORT, (short) 0, (short) Domains.PIN_UNLOCK_SUPPORT.length);
        signature.update(identity, (short) 0, (short) 34);
        return signature.sign(work, (short) 0, (short) 32, work, output);
    }

    short begin(byte[] work, short length, byte[] identity, byte[] generation, OwnerPIN pin,
            PrivateKey key, Signature signature, RandomData random, short output) {
        clear();
        if (length != 0) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        if (pin.getTriesRemaining() != 0 || phase == STAGED)
            ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        random.generateData(pending, (short) 0, (short) 32);
        pending[32] = 1;
        Util.arrayCopyNonAtomic(pending, (short) 0, work, output, (short) 32);
        Util.arrayCopyNonAtomic(generation, (short) 0, work, (short) (output + 32), (short) 4);
        Util.arrayCopyNonAtomic(counter, (short) 0, work, (short) (output + 36), (short) 4);
        signature.init(key, Signature.MODE_SIGN);
        signature.update(Domains.PIN_UNLOCK_REQUEST, (short) 0, (short) Domains.PIN_UNLOCK_REQUEST.length);
        signature.update(identity, (short) 0, (short) 34);
        short size = signature.sign(work, output, (short) 40, work, (short) (output + 41));
        work[(short) (output + 40)] = (byte) size;
        return (short) (41 + size);
    }

    short complete(byte[] work, short total, byte[] identity, byte[] generation, OwnerPIN pin,
            PublicKey authority, PrivateKey ownKey, Signature signature, MessageDigest sha,
            CardAuthorization authorization, short output) {
        short size = (short) (Domains.PIN_UNLOCK.length + 106);
        if (total < (short) (size + 11) || Util.getShort(work, (short) 0) != size
                || Util.arrayCompare(work, (short) 2, Domains.PIN_UNLOCK, (short) 0,
                    (short) Domains.PIN_UNLOCK.length) != 0)
            ISOException.throwIt(ISO7816.SW_WRONG_DATA);
        short sig = (short) (size + 3), sigLength = (short) (work[(short) (size + 2)] & 255);
        if (sigLength < 8 || sigLength > 80 || total != (short) (sig + sigLength))
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        signature.init(authority, Signature.MODE_VERIFY);
        if (!signature.verify(work, (short) 2, size, work, sig, sigLength))
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        short base = (short) (2 + Domains.PIN_UNLOCK.length);
        if (Util.arrayCompare(work, base, identity, (short) 2, (short) 32) != 0
                || Util.arrayCompare(work, (short) (base + 32), identity, (short) 0, (short) 2) != 0
                || Util.arrayCompare(work, (short) (base + 34), generation, (short) 0, (short) 4) != 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        sha.doFinal(work, (short) 2, size, work, (short) 1120);
        boolean replay = phase != 0 && Util.arrayCompare(work, (short) 1120, lastHash, (short) 0, (short) 32) == 0;
        if (!replay) {
            if (phase == STAGED || pending[32] != 1 || pin.getTriesRemaining() != 0
                    || Util.arrayCompare(work, (short) (base + 38), counter, (short) 0, (short) 4) != 0
                    || Util.arrayCompare(work, (short) (base + 74), pending, (short) 0, (short) 32) != 0)
                ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
            authorization.recoveryWindow(work, (short) (base + 42), (short) (base + 50));
            Util.arrayCopyNonAtomic(counter, (short) 0, work, (short) 1152, (short) 4);
            CardData.increment(work, (short) 1152, (short) 4);
            JCSystem.beginTransaction();
            Util.arrayCopy(work, (short) 1120, lastHash, (short) 0, (short) 32);
            Util.arrayCopy(work, (short) 1152, counter, (short) 0, (short) 4);
            phase = STAGED;
            JCSystem.commitTransaction();
            // PIN_UNLOCK_AFTER_STAGE
        }
        clear();
        if (phase == STAGED) {
            pin.resetAndUnblock();
            // PIN_UNLOCK_AFTER_RETRY_RESET
            phase = COMPLETE;
        }
        // Replayed receipts never reset retries a second time.
        signature.init(ownKey, Signature.MODE_SIGN);
        signature.update(Domains.PIN_UNLOCK_PROOF, (short) 0, (short) Domains.PIN_UNLOCK_PROOF.length);
        signature.update(work, (short) 2, size);
        Util.arrayCopyNonAtomic(counter, (short) 0, work, output, (short) 4);
        short n = signature.sign(work, output, (short) 4, work, (short) (output + 5));
        work[(short) (output + 4)] = (byte) n;
        return (short) (5 + n);
    }
}
