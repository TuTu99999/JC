package releasepass.card;

import javacard.framework.*;
import javacard.security.*;
import javacardx.apdu.ExtendedLength;

/**
 * ReleasePass identity, authenticated encrypted records, PIN rotation and
 * release signing.
 */
public final class ReleasePassApplet extends Applet implements ExtendedLength {
    private static final short MAX_INPUT_LENGTH = 1104;
    private static final short SW_PIN_BLOCKED = (short) 0x6983;
    private static final short SW_PIN_REUSED = (short) 0x6A89;
    private static final byte PERMIT_IDENTITY_PROOF = 0;
    private static final byte PERMIT_DECISION = 1;
    private static final byte RECEIPT_DECISION = 3;

    // Transient workspace: input <=1104, hashes/counter/signature <1280,
    // response [1280,2400), then reserved receipt fields. These regions must not overlap.
    private static final short BUFFER_SIZE = 2560;
    private static final short OUTPUT = 1280;
    private static final short HASH = 1120;
    private static final short OLD_HASH = 1152;
    private static final short COUNTER = 1184;
    private static final short LENGTH = 1192;
    private static final short SIGNATURE = 1200;
    private static final short NEW_PIN = 1088;
    private static final short ENROLL_TICKET = 1104;
    private static final short BEFORE = 2400;
    private static final short AFTER = 2408;
    // Persistent fields: allocated once at install; kept in the existing order.
    // Oracle persists this state in card.nvm. Only makeTransient* arrays are RAM.
    private final OwnerPIN pin = new OwnerPIN((byte) 3, (byte) 12);
    private final byte[] identity = new byte[34]; // keyVersion || cardId || userId
    private final byte[] ticket = new byte[95];
    private final byte[] scratch = JCSystem.makeTransientByteArray(BUFFER_SIZE, JCSystem.CLEAR_ON_DESELECT);
    private final byte[] permission = JCSystem.makeTransientByteArray((short) 3, JCSystem.CLEAR_ON_DESELECT);
    private final byte[] claimNonce = JCSystem.makeTransientByteArray((short) 32, JCSystem.CLEAR_ON_DESELECT);
    private final RandomData random = RandomData.getInstance(RandomData.ALG_SECURE_RANDOM);
    private final MessageDigest sha = MessageDigest.getInstance(MessageDigest.ALG_SHA_256, false);
    private final CardRecords records = new CardRecords(scratch, sha);
    private final ECPublicKey backendKey;
    private KeyPair pair;
    private KeyPair sparePair;
    private byte[] rotationProof = new byte[512];
    private byte[] rotationStaging = new byte[512];
    private short rotationLength;
    private final byte[] pinGeneration = new byte[4];
    private final byte[] previousPinFingerprint = new byte[32];
    private boolean hasPreviousPin;
    private final Signature signature;
    private boolean personalized;
    private final byte[] currentPinFingerprint = new byte[32];
    private final byte[] resetState = JCSystem.makeTransientByteArray((short) 71, JCSystem.CLEAR_ON_DESELECT);
    private final byte[] lastResetHash = new byte[32];
    private final byte[] lastResetGeneration = new byte[4];
    private final CardRecovery recovery = new CardRecovery();
    private final CardAuthorization authorization = new CardAuthorization();
    private final CardPinUnlock pinUnlock = new CardPinUnlock();

    private ReleasePassApplet() {
        backendKey = (ECPublicKey) KeyBuilder.buildKey(KeyBuilder.TYPE_EC_FP_PUBLIC,
                KeyBuilder.LENGTH_EC_FP_256, false);
        Curve.configure(backendKey);
        backendKey.setW(TrustAnchor.PUBLIC_KEY, (short) 0, (short) 65);
        pair = new KeyPair(KeyPair.ALG_EC_FP, KeyBuilder.LENGTH_EC_FP_256);
        Curve.configure((ECKey) pair.getPublic());
        Curve.configure((ECKey) pair.getPrivate());
        sparePair = new KeyPair(KeyPair.ALG_EC_FP, KeyBuilder.LENGTH_EC_FP_256);
        Curve.configure((ECKey) sparePair.getPublic());
        Curve.configure((ECKey) sparePair.getPrivate());
        signature = Signature.getInstance(Signature.ALG_ECDSA_SHA_256, false);
        register();
    }

    public static void install(byte[] b, short o, byte n) {
        new ReleasePassApplet();
    }

    private void clearAuthentication() {
        authorization.clear();
        pin.reset();
        records.clear();
        Util.arrayFillNonAtomic(permission, (short) 0, (short) permission.length, (byte) 0);
        Util.arrayFillNonAtomic(claimNonce, (short) 0, (short) 32, (byte) 0);
    }

    public boolean select() {
        deselect();
        return true;
    }

    public void deselect() {
        pinUnlock.clear();
        recovery.clear();
        clearReset();
        clearAuthentication();
        Util.arrayFillNonAtomic(scratch, (short) 0, (short) scratch.length, (byte) 0);
    }

    private void requirePin() {
        authorization.requireActive();
        if (pin.getTriesRemaining() == 0)
            ISOException.throwIt(SW_PIN_BLOCKED);
        if (!personalized || !pin.isValidated())
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
    }

    private short validateEnvelope(short total, byte[] domain, short expected) {
        if (total < (short) (expected + 3))
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short length = Util.getShort(scratch, (short) 0);
        if (length != expected
                || Util.arrayCompare(scratch, (short) 2, domain, (short) 0, (short) domain.length) != 0)
            ISOException.throwIt(ISO7816.SW_WRONG_DATA);
        short sigOffset = (short) (length + 3);
        short sigLength = (short) (scratch[(short) (length + 2)] & 0xff);
        if (sigLength < 8 || sigLength > 80 || (short) (sigOffset + sigLength) > total)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        signature.init(backendKey, Signature.MODE_VERIFY);
        if (!signature.verify(scratch, (short) 2, length, scratch, sigOffset, sigLength))
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        return (short) (sigOffset + sigLength);
    }

    private short buildProof(byte[] enrollment, short offset) {
        ((ECPublicKey) pair.getPublic()).getW(scratch, (short) 0);
        signature.init(pair.getPrivate(), Signature.MODE_SIGN);
        signature.update(Domains.PROOF, (short) 0, (short) Domains.PROOF.length);
        short s = signature.sign(enrollment, offset, (short) ticket.length, scratch, (short) 67);
        Util.setShort(scratch, (short) 65, s);
        return (short) (67 + s);
    }

    private void proof(APDU a) {
        short length = buildProof(ticket, (short) 0);
        send(a, (short) 0, length);
    }

    private void pinFormat(short start, short length) {
        if (length < 6 || length > 12)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        for (short i = start; i < (short) (start + length); i++) {
            if (scratch[i] < '0' || scratch[i] > '9')
                ISOException.throwIt(ISO7816.SW_WRONG_DATA);
        }
    }

    private void verifyPin(short start, byte length) {
        authorization.requireActive();
        if (pin.getTriesRemaining() == 0)
            ISOException.throwIt(SW_PIN_BLOCKED);
        if (!pin.check(scratch, start, length))
            ISOException.throwIt((short) (0x63C0 | pin.getTriesRemaining()));
        try {
            records.unlock(scratch, start, length);
        } catch (CardRuntimeException error) {
            clearAuthentication();
            throw error;
        }
        permission[PERMIT_IDENTITY_PROOF] = 1;
        permission[PERMIT_DECISION] = 1;
    }

    private void clearReset() {
        Util.arrayFillNonAtomic(resetState, (short) 0, (short) resetState.length, (byte) 0);
    }

    private void beginPinReset(APDU apdu, short length) {
        pinUnlock.clear();
        clearReset(); clearAuthentication(); authorization.requireActive();
        if (!personalized) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        if (!records.hasExternalRecovery()) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        if (length != 6) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        pinFormat((short) 0, length);
        records.pinFingerprint(scratch, (short) 0, length, scratch, HASH);
        if (Util.arrayCompare(scratch, HASH, currentPinFingerprint, (short) 0, (short) 32) == 0
                || (hasPreviousPin && Util.arrayCompare(scratch, HASH, previousPinFingerprint, (short) 0, (short) 32) == 0))
            ISOException.throwIt(SW_PIN_REUSED);
        Util.arrayCopyNonAtomic(scratch, (short) 0, resetState, (short) 64, (short) 6);
        random.generateData(resetState, (short) 0, (short) 32);
        Util.arrayCopyNonAtomic(resetState, (short) 0, scratch, (short) 0, (short) 32);
        Util.arrayCopyNonAtomic(resetState, (short) 64, scratch, (short) 32, (short) 6);
        records.recoveryCommitment(scratch, (short) 0, (short) 38, resetState, (short) 32);
        Util.arrayCopyNonAtomic(resetState, (short) 0, scratch, OUTPUT, (short) 64);
        Util.arrayCopyNonAtomic(pinGeneration, (short) 0, scratch, (short) (OUTPUT + 64), (short) 4);
        signature.init(pair.getPrivate(), Signature.MODE_SIGN);
        signature.update(Domains.RESET_REQUEST, (short) 0, (short) Domains.RESET_REQUEST.length);
        signature.update(identity, (short) 0, (short) identity.length);
        short size = signature.sign(scratch, OUTPUT, (short) 68, scratch, (short) (OUTPUT + 69));
        scratch[(short) (OUTPUT + 68)] = (byte) size;
        resetState[70] = 1;
        Util.arrayFillNonAtomic(scratch, (short) 0, OUTPUT, (byte) 0);
        send(apdu, OUTPUT, (short) (69 + size));
    }

    private void resetPin(APDU apdu, short total) {
        clearAuthentication(); authorization.requireActive();
        if (!personalized) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        short size = (short) (Domains.RESET.length + 154);

        short envelopeEnd = validateEnvelope(total, Domains.RESET, size);

        short start = (short) (2 + Domains.RESET.length);
        if (Util.arrayCompare(scratch, start, identity, (short) 2, (short) 16) != 0
                || Util.arrayCompare(scratch, (short) (start + 16), identity, (short) 18, (short) 16) != 0
                || Util.arrayCompare(scratch, (short) (start + 32), identity, (short) 0, (short) 2) != 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        sha.doFinal(scratch, (short) 2, size, scratch, OLD_HASH);
        boolean replay = Util.arrayCompare(scratch, OLD_HASH, lastResetHash, (short) 0, (short) 32) == 0
                && Util.arrayCompare(pinGeneration, (short) 0, lastResetGeneration, (short) 0, (short) 4) == 0;
        Util.arrayCopyNonAtomic(scratch, (short) 2, scratch, (short) 1600, size);
        try {
            if (!replay) {
                if (resetState[70] != 1
                        || Util.arrayCompare(scratch, (short) (start + 34), pinGeneration, (short) 0, (short) 4) != 0
                        || Util.arrayCompare(scratch, (short) (start + 54), resetState, (short) 0, (short) 64) != 0)
                    ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
                resetState[70] = 0;
                // Every reset needs a fresh live challenge. Card clock limitations match online grants.
                authorization.recoveryWindow(scratch, (short) (start + 38), (short) (start + 46));
                Util.arrayCopyNonAtomic(resetState, (short) 64, scratch, NEW_PIN, (short) 6);
                Util.arrayCopyNonAtomic(pinGeneration, (short) 0, scratch, COUNTER, (short) 4);
                CardData.increment(scratch, COUNTER, (short) 4);
                if (total != (short)(envelopeEnd+256)) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                sha.doFinal(scratch,envelopeEnd,(short)256,scratch,HASH);
                if (Util.arrayCompare(scratch,HASH,scratch,(short)(start+122),(short)32)!=0)
                    ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);

                recovery.decrypt(scratch,envelopeEnd,(short)84);
                if (Util.arrayCompare(recovery.plain,(short)64,identity,(short)2,(short)16)!=0
                        || recovery.integer((short)80)!=recovery.version)
                    ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);

                records.recoverExternal(recovery.plain,(short)0,identity,(short)2,recovery.version);

                records.preparePinChange(scratch, NEW_PIN, (short) 6);

                records.stageExternalRecovery(recovery.plain,(short)32,identity,(short)2,(short)(recovery.version+1));
                // All ciphertext and recovery capsule writes are staged before publishing.

                records.pinFingerprint(scratch, NEW_PIN, (short) 6, scratch, HASH);
                JCSystem.beginTransaction();

                pin.update(scratch, NEW_PIN, (byte) 6);
                records.activatePinChange();
                records.publishExternalRecovery();
                recovery.version++;
                Util.arrayCopy(currentPinFingerprint, (short) 0, previousPinFingerprint, (short) 0, (short) 32);
                Util.arrayCopy(scratch, HASH, currentPinFingerprint, (short) 0, (short) 32);
                Util.arrayCopy(scratch, COUNTER, pinGeneration, (short) 0, (short) 4);
                Util.arrayCopy(scratch, COUNTER, lastResetGeneration, (short) 0, (short) 4);
                Util.arrayCopy(scratch, OLD_HASH, lastResetHash, (short) 0, (short) 32);
                hasPreviousPin = true;
                // PIN_RESET_BEFORE_COMMIT
                JCSystem.commitTransaction();
                // PIN_RESET_AFTER_COMMIT

                records.cleanup();
            }
        } finally {
            if (JCSystem.getTransactionDepth() != 0) JCSystem.abortTransaction();
            recovery.clear(); clearAuthentication(); clearReset();
        }

        // Reconstruct signed proof from supplied authority ticket after a lost response too.
        signature.init(pair.getPrivate(), Signature.MODE_SIGN);
        signature.update(Domains.RESET_PROOF, (short) 0, (short) Domains.RESET_PROOF.length);
        signature.update(scratch, (short) 1600, size);
        short sig = signature.sign(pinGeneration, (short) 0, (short) 4, scratch, (short) (OUTPUT + 5));
        Util.arrayCopyNonAtomic(pinGeneration, (short) 0, scratch, OUTPUT, (short) 4);
        scratch[(short) (OUTPUT + 4)] = (byte) sig;
        Util.arrayFillNonAtomic(scratch, (short) 0, OUTPUT, (byte) 0);

        send(apdu, OUTPUT, (short) (5 + sig));
    }


    private void recoveryPublic(APDU apdu) {
        if (!personalized) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        short size=recovery.publicKey(scratch,OUTPUT);
        signature.init(pair.getPrivate(),Signature.MODE_SIGN);
        signature.update(Domains.RECOVERY_PUBLIC,(short)0,(short)Domains.RECOVERY_PUBLIC.length);
        signature.update(identity,(short)0,(short)34);
        short n=signature.sign(scratch,OUTPUT,size,scratch,(short)(OUTPUT+261));
        Util.setShort(scratch,(short)(OUTPUT+259),n);
        send(apdu,OUTPUT,(short)(261+n));
    }

    private void provisionRecovery(APDU apdu, short total) {
        requirePin();
        short size=(short)(Domains.RECOVERY_SET.length+70);
        short end=validateEnvelope(total,Domains.RECOVERY_SET,size);
        short base=(short)(2+Domains.RECOVERY_SET.length);
        if (total!=(short)(end+256) || Util.arrayCompare(scratch,base,identity,(short)0,(short)34)!=0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        sha.doFinal(scratch,end,(short)256,scratch,HASH);
        if (Util.arrayCompare(scratch,HASH,scratch,(short)(base+38),(short)32)!=0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        try {
            recovery.decrypt(scratch,end,(short)52);
            if (Util.arrayCompare(recovery.plain,(short)32,identity,(short)2,(short)16)!=0
                    || recovery.integer((short)48)!=0)
                ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
            if (!records.hasExternalRecovery()) {
                records.stageExternalRecovery(recovery.plain,(short)0,identity,(short)2,(short)0);
                JCSystem.beginTransaction(); records.publishExternalRecovery(); recovery.version=0; JCSystem.commitTransaction();

                records.cleanup();
            }
            signature.init(pair.getPrivate(),Signature.MODE_SIGN);
            signature.update(Domains.RECOVERY_SET,(short)0,(short)Domains.RECOVERY_SET.length);
            short n=signature.sign(scratch,(short)2,size,scratch,OUTPUT);
            send(apdu,OUTPUT,n);
        } finally { recovery.clear(); }
    }

    private void changePin(short length) {
        clearAuthentication();
        if (!personalized)
            ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        if (length < 2)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short oldLength = (short) (scratch[0] & 255);
        if ((short) (oldLength + 2) > length)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short newLength = (short) (scratch[(short) (oldLength + 1)] & 255);
        if (newLength != 6)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        if (length != (short) (oldLength + newLength + 2))
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        pinFormat((short) 1, oldLength);
        pinFormat((short) (oldLength + 2), newLength);
        Util.arrayCopyNonAtomic(scratch, (short) (oldLength + 2), scratch, NEW_PIN, newLength);
        try {
            verifyPin((short) 1, (byte) oldLength);
            if (oldLength == newLength
                    && Util.arrayCompare(scratch, (short) 1, scratch, NEW_PIN, newLength) == 0)
                ISOException.throwIt(SW_PIN_REUSED);
            records.pinFingerprint(scratch, NEW_PIN, newLength, scratch, HASH);
            if (hasPreviousPin
                    && Util.arrayCompare(scratch, HASH, previousPinFingerprint, (short) 0, (short) 32) == 0)
                ISOException.throwIt(SW_PIN_REUSED);
            records.pinFingerprint(scratch, (short) 1, oldLength, scratch, OLD_HASH);
            Util.arrayCopyNonAtomic(pinGeneration, (short) 0, scratch, COUNTER, (short) 4);
            CardData.increment(scratch, COUNTER, (short) 4);
            // PIN_CHANGE_BEFORE_PREPARE
            records.preparePinChange(scratch, NEW_PIN, newLength);
            JCSystem.beginTransaction();
            pin.update(scratch, NEW_PIN, (byte) newLength);
            // PIN_CHANGE_AFTER_PIN_UPDATE
            records.activatePinChange();
            Util.arrayCopy(scratch, OLD_HASH, previousPinFingerprint, (short) 0, (short) 32);
            Util.arrayCopy(scratch, COUNTER, pinGeneration, (short) 0, (short) 4);
            records.pinFingerprint(scratch, NEW_PIN, newLength, scratch, HASH);
            Util.arrayCopy(scratch, HASH, currentPinFingerprint, (short) 0, (short) 32);
            hasPreviousPin = true;
            // PIN_CHANGE_BEFORE_COMMIT
            JCSystem.commitTransaction();
            // PIN_CHANGE_AFTER_COMMIT
            records.cleanup();
        } finally {
            if (JCSystem.getTransactionDepth() != 0)
                JCSystem.abortTransaction();
            clearAuthentication();
        }
    }

    private void prepareOutgoing(APDU apdu, short length) {
        short expected = apdu.setOutgoing();
        if (expected < length)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        apdu.setOutgoingLength(length);
    }

    private void send(APDU apdu, short offset, short length) {
        prepareOutgoing(apdu, length);
        apdu.sendBytesLong(scratch, offset, length);
    }

    private short signDecision(APDU apdu, short total) {
        boolean fresh = permission[PERMIT_DECISION] == 1;
        permission[PERMIT_DECISION] = 0;
        if (total < 2)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short length = Util.getShort(scratch, (short) 0);
        if (length <= 0 || length > 900 || (short) (length + 5) > total)
            CardData.invalid();
        CardData.decision(scratch, (short) 2, length);
        short binding = validateDecisionTicket(total, length);
        short cached = findDecisionReceipt(apdu);
        if (cached > 0)
            return cached;
        if (!fresh)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        records.currentCounter(scratch, COUNTER);
        if (Util.arrayCompare(scratch, COUNTER, scratch, (short) (binding + 66), (short) 8) != 0)
            ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        authorization.window(scratch, (short) (binding + 74), (short) (binding + 82));
        authorization.window(scratch, CardData.field(scratch, (short) 2, (short) 24),
                CardData.field(scratch, (short) 2, (short) 25));
        boolean spend = scratch[CardData.field(scratch, (short) 2, (short) 3)] != 3;
        if (spend)
            authorization.requireRelease();
        // Preserve the signed receipt layout; these legacy balance slots are reserved.
        // Approval authorization comes from the PIN and bound backend ticket, not credits.
        Util.arrayFillNonAtomic(scratch, BEFORE, (short) 8, (byte) 0);
        Util.arrayFillNonAtomic(scratch, AFTER, (short) 8, (byte) 0);
        records.nextCounter(scratch, COUNTER);
        Util.arrayFillNonAtomic(scratch, LENGTH, (short) 4, (byte) 0);
        Util.setShort(scratch, (short) (LENGTH + 2), length);
        signature.init(pair.getPrivate(), Signature.MODE_SIGN);
        signature.update(Domains.DECISION_SIGNATURE_V3, (short) 0,
                (short) Domains.DECISION_SIGNATURE_V3.length);
        signature.update(scratch, COUNTER, (short) 8);
        signature.update(scratch, BEFORE, (short) 8);
        signature.update(scratch, AFTER, (short) 8);
        signature.update(scratch, LENGTH, (short) 4);
        short signed = signature.sign(scratch, (short) 2, length, scratch, SIGNATURE);
        short receiptLength = buildReceipt(RECEIPT_DECISION, length, signed);
        prepareOutgoing(apdu, receiptLength);
        // DECISION_BEFORE_COMMIT
        records.append(scratch, OUTPUT, receiptLength, scratch, COUNTER, false);
        // DECISION_AFTER_COMMIT
        return receiptLength;
    }

    /** Validate authority signature and all descriptor/owner/key bindings. */
    private short validateDecisionTicket(short total, short length) {
        short envelope = (short) (length + 2);
        short backendLength = Util.getShort(scratch, envelope);
        short expected = (short) (Domains.DECISION_TICKET_V3.length + 90);
        short backendStart = (short) (envelope + 2);
        short signatureLengthOffset = (short) (backendStart + expected);
        if (backendLength != expected || signatureLengthOffset >= total)
            CardData.invalid();
        short signatureLength = (short) (scratch[signatureLengthOffset] & 255);
        if (signatureLength < 8 || signatureLength > 80
                || (short) (signatureLengthOffset + 1 + signatureLength) != total)
            CardData.invalid();
        signature.init(backendKey, Signature.MODE_VERIFY);
        if (!signature.verify(scratch, backendStart, expected, scratch, (short) (signatureLengthOffset + 1),
                signatureLength)) {
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        }
        sha.doFinal(scratch, (short) 2, length, scratch, HASH);
        short binding = (short) (backendStart + Domains.DECISION_TICKET_V3.length);
        if (Util.arrayCompare(scratch, backendStart, Domains.DECISION_TICKET_V3, (short) 0,
                (short) Domains.DECISION_TICKET_V3.length) != 0
                || Util.arrayCompare(scratch, binding, scratch, HASH, (short) 32) != 0
                || Util.arrayCompare(scratch, (short) (binding + 32), scratch,
                        CardData.field(scratch, (short) 2, (short) 4), (short) 16) != 0
                || Util.arrayCompare(scratch, (short) (binding + 48), identity, (short) 2, (short) 16) != 0
                || Util.arrayCompare(scratch, (short) (binding + 64), identity, (short) 0, (short) 2) != 0
                || Util.arrayCompare(scratch, CardData.field(scratch, (short) 2, (short) 21), identity,
                        (short) 18, (short) 16) != 0
                || Util.arrayCompare(scratch, CardData.field(scratch, (short) 2, (short) 22), identity,
                        (short) 2, (short) 16) != 0
                || Util.arrayCompare(scratch, CardData.field(scratch, (short) 2, (short) 23), identity,
                        (short) 0, (short) 2) != 0) {
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        }
        return binding;
    }

    /** Identical retries return their saved receipt without spending again. */
    private short findDecisionReceipt(APDU apdu) {
        for (short record = 1; record <= records.count(); record++) {
            short receiptLength = records.read(record, scratch, OUTPUT);
            if (scratch[OUTPUT] != RECEIPT_DECISION)
                continue;
            if (Util.arrayCompare(scratch, CardData.field(scratch, (short) (OUTPUT + 3), (short) 4), scratch,
                    CardData.field(scratch, (short) 2, (short) 4), (short) 16) == 0) {
                short savedLength = Util.getShort(scratch, (short) (OUTPUT + 1));
                sha.doFinal(scratch, (short) (OUTPUT + 3), savedLength, scratch, OLD_HASH);
                if (Util.arrayCompare(scratch, HASH, scratch, OLD_HASH, (short) 32) != 0) {
                    ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
                }
                prepareOutgoing(apdu, receiptLength);
                return receiptLength;
            }
        }
        return 0;
    }

    /**
     * type || payloadLength || payload || counter || before || after || signature.
     */
    private short buildReceipt(byte type, short length, short signed) {
        scratch[OUTPUT] = type;
        Util.setShort(scratch, (short) (OUTPUT + 1), length);
        short end = Util.arrayCopyNonAtomic(scratch, (short) 2, scratch, (short) (OUTPUT + 3), length);
        end = Util.arrayCopyNonAtomic(scratch, COUNTER, scratch, end, (short) 8);
        end = Util.arrayCopyNonAtomic(scratch, BEFORE, scratch, end, (short) 8);
        end = Util.arrayCopyNonAtomic(scratch, AFTER, scratch, end, (short) 8);
        scratch[end++] = (byte) signed;
        end = Util.arrayCopyNonAtomic(scratch, SIGNATURE, scratch, end, signed);
        return (short) (end - OUTPUT);
    }

    private short rotateKey(APDU apdu, short total) {
        requirePin();
        short ticketLength = (short) (Domains.ROTATE.length + 116);
        if (validateEnvelope(total, Domains.ROTATE, ticketLength) != total)
            CardData.invalid();
        // A durable proof allows retry after the key switch or loss of the response.
        if (rotationLength > 0 && Util.getShort(rotationProof, (short) 1) == ticketLength
                && Util.arrayCompare(rotationProof, (short) 3, scratch, (short) 2, ticketLength) == 0) {
            prepareOutgoing(apdu, rotationLength);
            return rotationLength;
        }
        if (permission[PERMIT_IDENTITY_PROOF] != 1)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        permission[PERMIT_IDENTITY_PROOF] = 0;
        permission[PERMIT_DECISION] = 0;
        short start = (short) (2 + Domains.ROTATE.length);
        short version = (short) (start + 50);
        if (Util.arrayCompare(scratch, (short) (start + 16), identity, (short) 2, (short) 16) != 0
                || Util.arrayCompare(scratch, (short) (start + 32), identity, (short) 18, (short) 16) != 0
                || Util.arrayCompare(scratch, (short) (start + 48), identity, (short) 0, (short) 2) != 0
                || !((scratch[version] & 255) > (identity[0] & 255)
                        || ((scratch[version] & 255) == (identity[0] & 255)
                                && (scratch[(short) (version + 1)] & 255) > (identity[1] & 255))))
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        ((ECPublicKey) pair.getPublic()).getW(scratch, (short) 512);
        sha.doFinal(scratch, (short) 512, (short) 65, scratch, (short) 600);
        if (Util.arrayCompare(scratch, (short) 600, scratch, (short) (start + 52), (short) 32) != 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        // Generate only in the inactive slot; the active key survives an interrupted
        // preparation.
        Curve.configure((ECKey) sparePair.getPublic());
        Curve.configure((ECKey) sparePair.getPrivate());
        sparePair.genKeyPair();
        ((ECPublicKey) sparePair.getPublic()).getW(scratch, (short) 512);
        signature.init(pair.getPrivate(), Signature.MODE_SIGN);
        signature.update(Domains.ROTATE_OLD, (short) 0, (short) Domains.ROTATE_OLD.length);
        signature.update(scratch, (short) 2, ticketLength);
        short oldLength = signature.sign(scratch, (short) 512, (short) 65, scratch, (short) 600);
        signature.init(sparePair.getPrivate(), Signature.MODE_SIGN);
        signature.update(Domains.ROTATE_NEW, (short) 0, (short) Domains.ROTATE_NEW.length);
        signature.update(scratch, (short) 2, ticketLength);
        short newLength = signature.sign(scratch, (short) 512, (short) 65, scratch, (short) 700);
        // Never overwrite the published proof before the corresponding key commits.
        rotationStaging[0] = 1;
        Util.setShort(rotationStaging, (short) 1, ticketLength);
        short end = Util.arrayCopyNonAtomic(scratch, (short) 2, rotationStaging, (short) 3, ticketLength);
        end = Util.arrayCopyNonAtomic(scratch, (short) 512, rotationStaging, end, (short) 65);
        rotationStaging[end++] = (byte) oldLength;
        end = Util.arrayCopyNonAtomic(scratch, (short) 600, rotationStaging, end, oldLength);
        rotationStaging[end++] = (byte) newLength;
        end = Util.arrayCopyNonAtomic(scratch, (short) 700, rotationStaging, end, newLength);
        prepareOutgoing(apdu, end);
        // ROTATION_BEFORE_COMMIT
        JCSystem.beginTransaction();
        KeyPair previous = pair;
        pair = sparePair;
        sparePair = previous;
        byte[] previousProof = rotationProof;
        rotationProof = rotationStaging;
        rotationStaging = previousProof;
        Util.arrayCopy(scratch, version, identity, (short) 0, (short) 2);
        rotationLength = end;
        JCSystem.commitTransaction();
        // ROTATION_AFTER_COMMIT
        sparePair.getPrivate().clearKey();
        Util.arrayFillNonAtomic(rotationStaging, (short) 0, (short) rotationStaging.length, (byte) 0);
        clearAuthentication();
        return end;
    }

    private void archiveReceipts(short length) {
        requirePin();
        short archiveLength = (short) (Domains.ARCHIVE.length + 60);
        if (validateEnvelope(length, Domains.ARCHIVE, archiveLength) != length)
            CardData.invalid();
        short archiveStart = (short) (2 + Domains.ARCHIVE.length);
        if (Util.arrayCompare(scratch, archiveStart, identity, (short) 2, (short) 16) != 0 || Util
                .arrayCompare(scratch, (short) (archiveStart + 16), identity, (short) 0, (short) 2) != 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        short archiveCount = Util.getShort(scratch, (short) (archiveStart + 18));
        if (archiveCount <= 0 || archiveCount != records.count())
            CardData.invalid();
        Util.arrayCopyNonAtomic(scratch, (short) (archiveStart + 20), scratch, COUNTER, (short) 8);
        Util.arrayCopyNonAtomic(scratch, (short) (archiveStart + 28), scratch, OLD_HASH, (short) 32);
        sha.reset();
        for (short archived = 1; archived <= archiveCount; archived++) {
            short archivedLength = records.read(archived, scratch, OUTPUT);
            Util.setShort(scratch, LENGTH, archivedLength);
            sha.update(scratch, LENGTH, (short) 2);
            sha.update(scratch, OUTPUT, archivedLength);
        }
        sha.doFinal(scratch, LENGTH, (short) 0, scratch, HASH);
        if (Util.arrayCompare(scratch, HASH, scratch, OLD_HASH, (short) 32) != 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        records.archive(archiveCount, scratch, COUNTER);
    }

    private void provePinState(APDU apdu, short length) {
        requirePin();
        if (permission[PERMIT_IDENTITY_PROOF] != 1)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        permission[PERMIT_IDENTITY_PROOF] = 0;
        short stateLength = (short) (Domains.PIN_STATE.length + 120);
        if (validateEnvelope(length, Domains.PIN_STATE, stateLength) != length)
            CardData.invalid();
        short stateStart = (short) (2 + Domains.PIN_STATE.length);
        if (Util.arrayCompare(scratch, (short) (stateStart + 16), identity, (short) 2, (short) 16) != 0
                || Util.arrayCompare(scratch, (short) (stateStart + 32), identity, (short) 18,
                        (short) 16) != 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        signature.init(pair.getPrivate(), Signature.MODE_SIGN);
        signature.update(Domains.PIN_STATE_PROOF, (short) 0, (short) Domains.PIN_STATE_PROOF.length);
        signature.update(scratch, (short) 2, stateLength);
        short stateSignature = signature.sign(pinGeneration, (short) 0, (short) 4, scratch, (short) 600);
        Util.arrayCopyNonAtomic(pinGeneration, (short) 0, scratch, (short) 512, (short) 4);
        scratch[516] = (byte) stateSignature;
        Util.arrayCopyNonAtomic(scratch, (short) 600, scratch, (short) 517, stateSignature);
        send(apdu, (short) 512, (short) (5 + stateSignature));
    }

    private void updateProfile(short length) {
        requirePin();
        CardData.profile(scratch, (short) 0, length);
        records.read((short) 0, scratch, (short) 1024);
        short employeeLength = CardData.fieldLength(scratch, (short) 0, (short) 3);
        if (employeeLength != CardData.fieldLength(scratch, (short) 1024, (short) 3)
                || Util.arrayCompare(scratch, CardData.field(scratch, (short) 0, (short) 3), scratch,
                        CardData.field(scratch, (short) 1024, (short) 3), employeeLength) != 0)
            CardData.invalid();
        records.updateProfile(scratch, length);
    }

    private void listReceipts(APDU apdu, short length) {
        byte[] buffer = apdu.getBuffer();
        requirePin();
        if (length != 3)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short start = Util.getShort(scratch, (short) 0), limit = (short) (scratch[2] & 255);
        if (start < 0 || start > records.count() || limit < 1 || limit > 32)
            CardData.invalid();
        short returned = (short) (records.count() - start);
        if (returned > limit)
            returned = limit;
        Util.setShort(buffer, (short) 0, records.count());
        Util.setShort(buffer, (short) 2, start);
        buffer[4] = (byte) returned;
        for (short i = 0; i < returned; i++)
            Util.setShort(buffer, (short) (5 + 2 * i), (short) (start + i));
        apdu.setOutgoingAndSend((short) 0, (short) (5 + 2 * returned));
    }

    private void readReceipt(APDU apdu, short length) {
        requirePin();
        if (length != 2)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short index = Util.getShort(scratch, (short) 0);
        if (index < 0 || index >= records.count())
            ISOException.throwIt(ISO7816.SW_FILE_NOT_FOUND);
        length = records.read((short) (index + 1), scratch, (short) 0);
        send(apdu, (short) 0, length);
    }

    private void authenticate(APDU apdu, short length) {
        requirePin();
        if (permission[PERMIT_IDENTITY_PROOF] != 1)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        permission[PERMIT_IDENTITY_PROOF] = 0;
        if (validateEnvelope(length, Domains.AUTH, (short) 131) != length)
            ISOException.throwIt(ISO7816.SW_WRONG_DATA);
        if (Util.arrayCompare(scratch, (short) 29, identity, (short) 2, (short) 16) != 0
                || Util.arrayCompare(scratch, (short) 45, identity, (short) 18, (short) 16) != 0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        signature.init(pair.getPrivate(), Signature.MODE_SIGN);
        signature.update(Domains.AUTH_PROOF, (short) 0, (short) Domains.AUTH_PROOF.length);
        length = signature.sign(scratch, (short) 2, (short) 131, scratch, (short) 256);
        apdu.setOutgoing();
        apdu.setOutgoingLength(length);
        apdu.sendBytesLong(scratch, (short) 256, length);
    }

    private void personalize(APDU apdu, short length) {
        if (personalized)
            ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        short end = validateEnvelope(length, Domains.ENROLL, (short) 95);
        if (end >= length)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        byte pl = scratch[end];
        if (pl != 6 || (short) (end + 1 + pl) > length)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        pinFormat((short) (end + 1), pl);
        short profileStart = (short) (end + 1 + pl);
        short profileLength;
        if (profileStart == length) {
            profileStart = 1024;
            for (short tag = 1; tag <= 5; tag++) {
                short position = (short) (profileStart + (tag == 1 ? 0 : 5 + 4 * (tag - 2)));
                Util.setShort(scratch, position, tag);
                Util.setShort(scratch, (short) (position + 2), tag == 1 ? (short) 1 : (short) 0);
            }
            scratch[(short) (profileStart + 4)] = 1;
            profileLength = 21;
        } else {
            if ((short) (profileStart + 2) > length)
                ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
            profileLength = Util.getShort(scratch, profileStart);
            profileStart += 2;
            if (profileLength < 0 || (short) (profileStart + profileLength) != length)
                CardData.invalid();
        }
        CardData.profile(scratch, profileStart, profileLength);
        Util.arrayCopyNonAtomic(scratch, (short) (end + 1), scratch, NEW_PIN, pl);
        Util.arrayCopyNonAtomic(scratch, (short) 2, scratch, ENROLL_TICKET, (short) 95);
        records.initialize(scratch, NEW_PIN, pl, scratch, profileStart, profileLength);
        records.pinFingerprint(scratch, NEW_PIN, pl, currentPinFingerprint, (short) 0);
        pair.genKeyPair();
        short enrollmentProofLength = buildProof(scratch, ENROLL_TICKET);
        prepareOutgoing(apdu, enrollmentProofLength);
        JCSystem.beginTransaction();
        Util.arrayCopy(scratch, ENROLL_TICKET, ticket, (short) 0, (short) 95);
        Util.arrayCopy(scratch, (short) (ENROLL_TICKET + 61), identity, (short) 0, (short) 2);
        Util.arrayCopy(scratch, (short) (ENROLL_TICKET + 29), identity, (short) 2, (short) 16);
        Util.arrayCopy(scratch, (short) (ENROLL_TICKET + 45), identity, (short) 18, (short) 16);
        pin.update(scratch, NEW_PIN, pl);
        personalized = true;
        JCSystem.commitTransaction();
        Util.arrayFillNonAtomic(scratch, enrollmentProofLength,
                (short) (scratch.length - enrollmentProofLength), (byte) 0);
        apdu.sendBytesLong(scratch, (short) 0, enrollmentProofLength);
    }

    /** Validate transport, authorize one operation, then execute its handler. */
    public void process(APDU apdu) {
        if (selectingApplet())
            return;
        Util.arrayFillNonAtomic(scratch, (short) 0, (short) scratch.length, (byte) 0);
        byte[] header = apdu.getBuffer();
        if (header[ISO7816.OFFSET_CLA] != CardCommands.CLA)
            ISOException.throwIt(ISO7816.SW_CLA_NOT_SUPPORTED);
        byte encoding = header[ISO7816.OFFSET_P1];
        if ((encoding != 0 && encoding != 1) || header[ISO7816.OFFSET_P2] != 0)
            ISOException.throwIt(ISO7816.SW_INCORRECT_P1P2);
        byte instruction = header[ISO7816.OFFSET_INS];
        if (instruction == CardCommands.VERIFY_PIN || instruction == CardCommands.CHANGE_PIN) {
            clearReset();
            clearAuthentication();
        }
        boolean retainOutput = false;
        try {
            short length = receivePayload(apdu, instruction, encoding);
            pinUnlock.guard(instruction);
            if (CardCommands.requiresOnlineGrant(instruction))
                authorization.consume(instruction, scratch, length, sha, HASH);
            retainOutput = dispatch(apdu, instruction, length);
        } finally {
            if (JCSystem.getTransactionDepth() != 0)
                JCSystem.abortTransaction();
            records.clearWork();
            // The JCRE may send the response after process returns. Keep only
            // response scratch, never PIN input; the next APDU/deselect wipes it.
            if (!retainOutput)
                Util.arrayFillNonAtomic(scratch, (short) 0, (short) scratch.length, (byte) 0);
        }
    }

    /**
     * Receive short/extended APDUs, including payloads split across JCRE chunks.
     */
    private short receivePayload(APDU apdu, byte instruction, byte encoding) {
        byte[] buffer = apdu.getBuffer();
        short chunk = apdu.setIncomingAndReceive();
        short length = apdu.getIncomingLength();
        short offset = apdu.getOffsetCdata();
        short copied = 0;
        if (length > scratch.length)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        while (chunk > 0) {
            if ((short) (copied + chunk) > length)
                ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
            Util.arrayCopyNonAtomic(buffer, offset, scratch, copied, chunk);
            copied += chunk;
            if (copied == length)
                break;
            offset = ISO7816.OFFSET_CDATA;
            chunk = apdu.receiveBytes(offset);
        }
        if (copied != length)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        if (encoding == 1) {
            if (!CardCommands.supportsEncodedPayload(instruction))
                ISOException.throwIt(ISO7816.SW_INCORRECT_P1P2);
            length = CardData.decodeTransport(scratch, length);
        }
        if (length > MAX_INPUT_LENGTH)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        if (length != 0 && CardCommands.requiresEmptyPayload(instruction))
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        return length;
    }

    /** True only when a handler's response still references the scratch buffer. */
    private boolean dispatch(APDU apdu, byte instruction, short length) {
        byte[] buffer = apdu.getBuffer();
        switch (instruction) {
        case CardCommands.GET_INFO:
            buffer[0] = 1;
            buffer[1] = personalized ? (byte) 1 : (byte) 0;
            buffer[2] = pin.getTriesRemaining();
            buffer[3] = pin.isValidated() ? (byte) 1 : (byte) 0;
            Util.arrayCopyNonAtomic(identity, (short) 0, buffer, (short) 4, (short) 34);
            apdu.setOutgoingAndSend((short) 0, (short) 38);
            return false;
        case CardCommands.GET_PUBLIC_KEY:
            if (!personalized)
                ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
            length = ((ECPublicKey) pair.getPublic()).getW(buffer, (short) 0);
            apdu.setOutgoingAndSend((short) 0, length);
            return false;
        case CardCommands.GET_ENROLLMENT_PROOF:
            requirePin();
            proof(apdu);
            return true;
        case CardCommands.GET_STORAGE_INFO:
            if (!personalized)
                ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
            length = records.information(buffer);
            apdu.setOutgoingAndSend((short) 0, length);
            return false;
        case CardCommands.GET_PIN_GENERATION:
            if (!personalized)
                ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
            Util.arrayCopyNonAtomic(pinGeneration, (short) 0, buffer, (short) 0, (short) 4);
            apdu.setOutgoingAndSend((short) 0, (short) 4);
            return false;
        case CardCommands.GET_PROTOCOL_VERSION:
            buffer[0] = 3;
            apdu.setOutgoingAndSend((short) 0, (short) 1);
            return false;
        case CardCommands.GET_CAPABILITIES:
            buffer[0] = 3;
            buffer[1] = 2;
            buffer[2] = 0; // grant/credit operations are retired
            buffer[3] = 1;
            Util.setShort(buffer, (short) 4, CardRecords.PHOTO_MAX);
            Util.setShort(buffer, (short) 6, CardRecords.PHOTO_CHUNK);
            Util.setShort(buffer, (short) 8, (short) 640);
            buffer[10] = 32;
            buffer[11] = 2; // backend-held recovery S, owner completes
            buffer[12] = 4; // random DEK + PBKDF2(PIN,salt) KEK envelopes
            buffer[13] = 1; // unlimited signing, still PIN/ticket/counter protected
            buffer[14] = 1; // separate, authority-approved PIN retry unlock
            apdu.setOutgoingAndSend((short) 0, (short) 15);
            return false;
        case (byte)0x79:
            recoveryPublic(apdu); return true;
        case (byte)0x7A:
            provisionRecovery(apdu,length); return true;
        case CardCommands.BEGIN_PIN_RESET:
            beginPinReset(apdu, length);
            return true;
        case CardCommands.RESET_PIN:
            resetPin(apdu, length);
            return true;
        case CardCommands.UNLOCK_SUPPORT:
            authorization.requireActive();
            if (!personalized) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
            length = pinUnlock.support(scratch, length, identity, pair.getPrivate(), signature, OUTPUT);
            send(apdu, OUTPUT, length);
            return true;
        case CardCommands.BEGIN_PIN_UNLOCK:
            clearReset(); clearAuthentication(); authorization.requireActive();
            if (!personalized) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
            length = pinUnlock.begin(scratch, length, identity, pinGeneration, pin, pair.getPrivate(), signature, random, OUTPUT);
            send(apdu, OUTPUT, length);
            return true;
        case CardCommands.UNLOCK_PIN:
            clearReset(); clearAuthentication(); authorization.requireActive();
            if (!personalized) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
            length = pinUnlock.complete(scratch, length, identity, pinGeneration, pin, backendKey, pair.getPrivate(), signature, sha, authorization, OUTPUT);
            clearAuthentication();
            send(apdu, OUTPUT, length);
            return true;
        case CardCommands.VERIFY_PIN:
            if (!personalized)
                ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
            clearAuthentication();
            if (pin.getTriesRemaining() == 0)
                ISOException.throwIt(SW_PIN_BLOCKED);

            pinFormat((short) 0, length);
            verifyPin((short) 0, (byte) length);
            return false;
        case CardCommands.LOGOUT:
            deselect();
            return false;
        case CardCommands.CHANGE_PIN:
            changePin(length);
            return false;
        case CardCommands.AUTHENTICATE:
            authenticate(apdu, length);
            return true;
        case CardCommands.READ_PROFILE:
            requirePin();
            length = records.read((short) 0, scratch, (short) 0);
            send(apdu, (short) 0, length);
            return true;
        case CardCommands.UPDATE_PROFILE:
            updateProfile(length);
            return false;
        case CardCommands.SIGN_DECISION:
            requirePin();
            length = signDecision(apdu, length);
            apdu.sendBytesLong(scratch, OUTPUT, length);
            return true;
        case CardCommands.LIST_RECEIPTS:
            listReceipts(apdu, length);
            return false;
        case CardCommands.READ_RECEIPT:
            readReceipt(apdu, length);
            return true;
        case CardCommands.ARCHIVE_RECEIPTS:
            archiveReceipts(length);
            return false;
        case CardCommands.GET_QUOTA:
            requirePin();
            if (length != 0)
                CardData.invalid();
            Util.arrayFillNonAtomic(scratch, (short) 0, (short) 16, (byte) 0);
            records.currentCounter(scratch, (short) 16);
            length = 24;
            send(apdu, (short) 0, length);
            return true;
        case CardCommands.BEGIN_QUOTA_CLAIM:
        case CardCommands.CLAIM_QUOTA:
        case CardCommands.GET_CACHED_GRANT:
            ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
            return false;
        case CardCommands.GET_PHOTO_META:
            requirePin();
            if (length != 0)
                CardData.invalid();
            length = records.read(CardRecords.PHOTO_META, scratch, (short) 0);
            send(apdu, (short) 0, length);
            return true;
        case CardCommands.BEGIN_PHOTO:
            requirePin();
            prepareOutgoing(apdu, (short) 16);
            length = records.photoBegin(scratch, length, scratch, OUTPUT);
            apdu.sendBytesLong(scratch, OUTPUT, length);
            return true;
        case CardCommands.WRITE_PHOTO_CHUNK:
            requirePin();
            records.photoChunk(scratch, length);
            return false;
        case CardCommands.COMMIT_PHOTO:
            requirePin();
            records.photoCommit(scratch, length);
            return false;
        case CardCommands.READ_PHOTO_CHUNK:
            requirePin();
            if (length != 2)
                CardData.invalid();
            short photoIndex = Util.getShort(scratch, (short) 0);
            if (photoIndex < 0 || photoIndex >= 32)
                CardData.invalid();
            length = records.read((short) (CardRecords.PHOTO_FIRST + photoIndex), scratch, (short) 0);
            send(apdu, (short) 0, length);
            return true;
        case CardCommands.ABORT_PHOTO:
            requirePin();
            if (length != 0)
                CardData.invalid();
            records.photoAbort();
            return false;
        case CardCommands.PERSONALIZE:
            personalize(apdu, length);
            return true;
        case CardCommands.ROTATE_KEY:
            length = rotateKey(apdu, length);
            apdu.sendBytesLong(rotationProof, (short) 0, length);
            return false;
        case CardCommands.GET_ROTATION_PROOF:
            requirePin();
            if (rotationLength == 0)
                ISOException.throwIt(ISO7816.SW_FILE_NOT_FOUND);
            apdu.setOutgoing();
            apdu.setOutgoingLength(rotationLength);
            apdu.sendBytesLong(rotationProof, (short) 0, rotationLength);
            return false;
        case CardCommands.PROVE_PIN_STATE:
            provePinState(apdu, length);
            return true;
        case CardCommands.GET_ONLINE_CHALLENGE:
            length = authorization.challenge(buffer);
            apdu.setOutgoingAndSend((short) 0, length);
            return false;
        case CardCommands.ACCEPT_ONLINE_GRANT:
            authorization.accept(scratch, length, identity, backendKey, signature);
            return false;
        default:
            ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
            return false;
        }
    }
}
