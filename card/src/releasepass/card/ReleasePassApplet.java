package releasepass.card;

import javacard.framework.*;
import javacard.security.*;
import javacardx.apdu.ExtendedLength;

/** ReleasePass identity, authenticated encrypted records, PIN rotation and release signing. */
public final class ReleasePassApplet extends Applet implements ExtendedLength {
    // Decoded input <=1104; receipt output and quota workspace are disjoint.
    private static final short BUFFER_SIZE=2560;
    private static final short OUTPUT=1280;
    private static final short HASH=1120;
    private static final short OLD_HASH=1152;
    private static final short COUNTER=1184;
    private static final short LENGTH=1192;
    private static final short SIGNATURE=1200;
    private static final short NEW_PIN=1088;
    private static final short ENROLL_TICKET=1104;
    private static final short BEFORE=2400;
    private static final short AFTER=2408;
    private static final short SEQUENCE=2416;
    private final OwnerPIN pin = new OwnerPIN((byte)3,(byte)12);
    private final byte[] identity = new byte[34]; // keyVersion || cardId || userId
    private final byte[] ticket = new byte[95];
    private final byte[] scratch = JCSystem.makeTransientByteArray(BUFFER_SIZE,JCSystem.CLEAR_ON_DESELECT);
    private final byte[] permission = JCSystem.makeTransientByteArray((short)3,JCSystem.CLEAR_ON_DESELECT);
    private final byte[] claimNonce = JCSystem.makeTransientByteArray((short)32,JCSystem.CLEAR_ON_DESELECT);
    private final RandomData random = RandomData.getInstance(RandomData.ALG_SECURE_RANDOM);
    private final CardRecords records = new CardRecords(scratch);
    private final MessageDigest sha = MessageDigest.getInstance(MessageDigest.ALG_SHA_256,false);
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
    private final CardAuthorization authorization = new CardAuthorization();

    private ReleasePassApplet() {
        backendKey=(ECPublicKey)KeyBuilder.buildKey(KeyBuilder.TYPE_EC_FP_PUBLIC,KeyBuilder.LENGTH_EC_FP_256,false);
        Curve.configure(backendKey); backendKey.setW(TrustAnchor.PUBLIC_KEY,(short)0,(short)65);
        pair=new KeyPair(KeyPair.ALG_EC_FP,KeyBuilder.LENGTH_EC_FP_256);
        Curve.configure((ECKey)pair.getPublic()); Curve.configure((ECKey)pair.getPrivate());
        sparePair=new KeyPair(KeyPair.ALG_EC_FP,KeyBuilder.LENGTH_EC_FP_256);
        Curve.configure((ECKey)sparePair.getPublic()); Curve.configure((ECKey)sparePair.getPrivate());
        signature=Signature.getInstance(Signature.ALG_ECDSA_SHA_256,false);
        register();
    }
    public static void install(byte[] b,short o,byte n) { new ReleasePassApplet(); }
    private void clearAuthentication() {
        authorization.clear();
        pin.reset(); records.clear();
        Util.arrayFillNonAtomic(permission,(short)0,(short)permission.length,(byte)0);
        Util.arrayFillNonAtomic(claimNonce,(short)0,(short)32,(byte)0);
    }
    public void deselect() {
        clearAuthentication();
        Util.arrayFillNonAtomic(scratch,(short)0,(short)scratch.length,(byte)0);
    }
    private void requirePin() {
        authorization.requireActive();
        if(pin.getTriesRemaining()==0) ISOException.throwIt((short)0x6983);
        if(!personalized || !pin.isValidated()) ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
    }
    private short validateEnvelope(short total,byte[] domain,short expected) {
        if(total<(short)(expected+3)) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short length=Util.getShort(scratch,(short)0);
        if(length!=expected || Util.arrayCompare(scratch,(short)2,domain,(short)0,(short)domain.length)!=0)
            ISOException.throwIt(ISO7816.SW_WRONG_DATA);
        short sigOffset=(short)(length+3);
        short sigLength=(short)(scratch[(short)(length+2)]&0xff);
        if(sigLength<8 || sigLength>80 || (short)(sigOffset+sigLength)>total) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        signature.init(backendKey,Signature.MODE_VERIFY);
        if(!signature.verify(scratch,(short)2,length,scratch,sigOffset,sigLength)) ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        return (short)(sigOffset+sigLength);
    }
    private short buildProof(byte[] enrollment,short offset) {
        ((ECPublicKey)pair.getPublic()).getW(scratch,(short)0);
        signature.init(pair.getPrivate(),Signature.MODE_SIGN);
        signature.update(Domains.PROOF,(short)0,(short)Domains.PROOF.length);
        short s=signature.sign(enrollment,offset,(short)ticket.length,scratch,(short)67);
        Util.setShort(scratch,(short)65,s);
        return (short)(67+s);
    }
    private void proof(APDU a) {
        short length=buildProof(ticket,(short)0);
        send(a,(short)0,length);
    }
    private void pinFormat(short start, short length) {
        if(length<6 || length>12) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        for(short i=start;i<(short)(start+length);i++) {
            if(scratch[i]<'0' || scratch[i]>'9') ISOException.throwIt(ISO7816.SW_WRONG_DATA);
        }
    }
    private void verifyPin(short start, byte length) {
        authorization.requireActive();
        if(pin.getTriesRemaining()==0) ISOException.throwIt((short)0x6983);
        if(!pin.check(scratch,start,length)) ISOException.throwIt((short)(0x63C0|pin.getTriesRemaining()));
        try { records.unlock(scratch,start,length); }
        catch(CardRuntimeException error) { clearAuthentication(); throw error; }
        permission[0]=1; permission[1]=1;
    }
    private void changePin(short length) {
        clearAuthentication();
        if(!personalized) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        if(length<2) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short oldLength=(short)(scratch[0]&255);
        if((short)(oldLength+2)>length) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short newLength=(short)(scratch[(short)(oldLength+1)]&255);
        if(length!=(short)(oldLength+newLength+2)) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        pinFormat((short)1,oldLength); pinFormat((short)(oldLength+2),newLength);
        Util.arrayCopyNonAtomic(scratch,(short)(oldLength+2),scratch,NEW_PIN,newLength);
        try {
            verifyPin((short)1,(byte)oldLength);
            if(oldLength==newLength && Util.arrayCompare(scratch,(short)1,scratch,NEW_PIN,newLength)==0)
                ISOException.throwIt((short)0x6A89);
            records.pinFingerprint(scratch,NEW_PIN,newLength,scratch,HASH);
            if(hasPreviousPin && Util.arrayCompare(scratch,HASH,previousPinFingerprint,(short)0,(short)32)==0)
                ISOException.throwIt((short)0x6A89);
            records.pinFingerprint(scratch,(short)1,oldLength,scratch,OLD_HASH);
            Util.arrayCopyNonAtomic(pinGeneration,(short)0,scratch,COUNTER,(short)4);
            CardData.increment(scratch,COUNTER,(short)4);
            // PIN_CHANGE_BEFORE_PREPARE
            records.preparePinChange(scratch,NEW_PIN,newLength);
            JCSystem.beginTransaction();
            pin.update(scratch,NEW_PIN,(byte)newLength);
            // PIN_CHANGE_AFTER_PIN_UPDATE
            records.activatePinChange();
            Util.arrayCopy(scratch,OLD_HASH,previousPinFingerprint,(short)0,(short)32);
            Util.arrayCopy(scratch,COUNTER,pinGeneration,(short)0,(short)4);
            hasPreviousPin=true;
            // PIN_CHANGE_BEFORE_COMMIT
            JCSystem.commitTransaction();
            // PIN_CHANGE_AFTER_COMMIT
            records.cleanup();
        } finally {
            if(JCSystem.getTransactionDepth()!=0) JCSystem.abortTransaction();
            clearAuthentication();
        }
    }
    private void prepareOutgoing(APDU apdu,short length) {
        short expected=apdu.setOutgoing();
        if(expected<length) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        apdu.setOutgoingLength(length);
    }
    private void send(APDU apdu,short offset,short length) {
        prepareOutgoing(apdu,length); apdu.sendBytesLong(scratch,offset,length);
    }
    private short signDecision(APDU apdu,short total) {
        boolean fresh=permission[1]==1;
        permission[1]=0;
        if(total<2) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short length=Util.getShort(scratch,(short)0);
        if(length<=0 || length>900 || (short)(length+5)>total) CardData.invalid();
        CardData.decision(scratch,(short)2,length);
        short envelope=(short)(length+2);
        short backendLength=Util.getShort(scratch,envelope);
        short expected=(short)(Domains.DECISION_TICKET_V3.length+90);
        short backendStart=(short)(envelope+2);
        short signatureLengthOffset=(short)(backendStart+expected);
        if(backendLength!=expected || signatureLengthOffset>=total) CardData.invalid();
        short signatureLength=(short)(scratch[signatureLengthOffset]&255);
        if(signatureLength<8 || signatureLength>80 || (short)(signatureLengthOffset+1+signatureLength)!=total) CardData.invalid();
        signature.init(backendKey,Signature.MODE_VERIFY);
        if(!signature.verify(scratch,backendStart,expected,scratch,(short)(signatureLengthOffset+1),signatureLength)) {
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        }
        sha.doFinal(scratch,(short)2,length,scratch,HASH);
        short binding=(short)(backendStart+Domains.DECISION_TICKET_V3.length);
        if(Util.arrayCompare(scratch,backendStart,Domains.DECISION_TICKET_V3,(short)0,(short)Domains.DECISION_TICKET_V3.length)!=0
                || Util.arrayCompare(scratch,binding,scratch,HASH,(short)32)!=0
                || Util.arrayCompare(scratch,(short)(binding+32),scratch,CardData.field(scratch,(short)2,(short)4),(short)16)!=0
                || Util.arrayCompare(scratch,(short)(binding+48),identity,(short)2,(short)16)!=0
                || Util.arrayCompare(scratch,(short)(binding+64),identity,(short)0,(short)2)!=0
                || Util.arrayCompare(scratch,CardData.field(scratch,(short)2,(short)21),identity,(short)18,(short)16)!=0
                || Util.arrayCompare(scratch,CardData.field(scratch,(short)2,(short)22),identity,(short)2,(short)16)!=0
                || Util.arrayCompare(scratch,CardData.field(scratch,(short)2,(short)23),identity,(short)0,(short)2)!=0) {
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        }
        for(short record=1;record<=records.count();record++) {
            short receiptLength=records.read(record,scratch,OUTPUT);
            if(scratch[OUTPUT]!=3) continue;
            if(Util.arrayCompare(scratch,CardData.field(scratch,(short)(OUTPUT+3),(short)4),
                    scratch,CardData.field(scratch,(short)2,(short)4),(short)16)==0) {
                short savedLength=Util.getShort(scratch,(short)(OUTPUT+1));
                sha.doFinal(scratch,(short)(OUTPUT+3),savedLength,scratch,OLD_HASH);
                if(Util.arrayCompare(scratch,HASH,scratch,OLD_HASH,(short)32)!=0) {
                    ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
                }
                prepareOutgoing(apdu,receiptLength);
                return receiptLength;
            }
        }
        if(!fresh) ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        records.currentCounter(scratch,COUNTER);
        if(Util.arrayCompare(scratch,COUNTER,scratch,(short)(binding+66),(short)8)!=0)
            ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        authorization.window(scratch,(short)(binding+74),(short)(binding+82));
        authorization.window(scratch,CardData.field(scratch,(short)2,(short)24),CardData.field(scratch,(short)2,(short)25));
        boolean spend=scratch[CardData.field(scratch,(short)2,(short)3)]!=3;
        if(spend) authorization.requireRelease();
        records.quotaValues(scratch,BEFORE,AFTER,spend);
        records.nextCounter(scratch,COUNTER);
        Util.arrayFillNonAtomic(scratch,LENGTH,(short)4,(byte)0);
        Util.setShort(scratch,(short)(LENGTH+2),length);
        signature.init(pair.getPrivate(),Signature.MODE_SIGN);
        signature.update(Domains.DECISION_SIGNATURE_V3,(short)0,(short)Domains.DECISION_SIGNATURE_V3.length);
        signature.update(scratch,COUNTER,(short)8);
        signature.update(scratch,BEFORE,(short)8);
        signature.update(scratch,AFTER,(short)8);
        signature.update(scratch,LENGTH,(short)4);
        short signed=signature.sign(scratch,(short)2,length,scratch,SIGNATURE);
        scratch[OUTPUT]=3; Util.setShort(scratch,(short)(OUTPUT+1),length);
        short end=Util.arrayCopyNonAtomic(scratch,(short)2,scratch,(short)(OUTPUT+3),length);
        end=Util.arrayCopyNonAtomic(scratch,COUNTER,scratch,end,(short)8);
        end=Util.arrayCopyNonAtomic(scratch,BEFORE,scratch,end,(short)8);
        end=Util.arrayCopyNonAtomic(scratch,AFTER,scratch,end,(short)8);
        scratch[end++]=(byte)signed;
        end=Util.arrayCopyNonAtomic(scratch,SIGNATURE,scratch,end,signed);
        short receiptLength=(short)(end-OUTPUT);
        prepareOutgoing(apdu,receiptLength);
        if(spend) records.prepareSpend(scratch,AFTER);
        // DECISION_BEFORE_COMMIT
        records.append(scratch,OUTPUT,receiptLength,scratch,COUNTER,spend);
        // DECISION_AFTER_COMMIT
        return receiptLength;
    }

    private short claimQuota(APDU apdu,short total) {
        requirePin();
        boolean fresh=permission[1]==1, pending=permission[2]==1;
        permission[1]=0; permission[2]=0;
        short length=(short)(Domains.QUOTA_GRANT.length+154);
        if(validateEnvelope(total,Domains.QUOTA_GRANT,length)!=total) CardData.invalid();
        short start=(short)(2+Domains.QUOTA_GRANT.length);
        if(Util.arrayCompare(scratch,(short)(start+16),identity,(short)2,(short)16)!=0
            || Util.arrayCompare(scratch,(short)(start+32),identity,(short)18,(short)16)!=0
            || Util.arrayCompare(scratch,(short)(start+48),identity,(short)0,(short)2)!=0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        sha.doFinal(scratch,(short)2,length,scratch,HASH);
        short cached=records.cachedGrant(scratch,HASH,scratch,OUTPUT);
        if(cached>0) { prepareOutgoing(apdu,cached); return cached; }
        if(!fresh || !pending || Util.arrayCompare(scratch,(short)(start+74),claimNonce,(short)0,(short)32)!=0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        authorization.window(scratch,(short)(start+106),(short)(start+114));
        if(CardData.zero(scratch,start,(short)16) || CardData.zero(scratch,(short)(start+58),(short)8)
            || CardData.zero(scratch,(short)(start+122),(short)16) || CardData.zero(scratch,(short)(start+138),(short)16)) CardData.invalid();
        records.quotaState(scratch,OUTPUT);
        Util.arrayCopyNonAtomic(scratch,OUTPUT,scratch,BEFORE,(short)8);
        Util.arrayCopyNonAtomic(scratch,(short)(OUTPUT+8),scratch,SEQUENCE,(short)8);
        CardData.increment(scratch,SEQUENCE,(short)8);
        if(Util.arrayCompare(scratch,SEQUENCE,scratch,(short)(start+50),(short)8)!=0
            || Util.arrayCompare(scratch,BEFORE,scratch,(short)(start+66),(short)8)!=0)
            ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        short carry=0;
        for(short i=7;i>=0;i--) {
            short sum=(short)((scratch[(short)(BEFORE+i)]&255)+(scratch[(short)(start+58+i)]&255)+carry);
            scratch[(short)(AFTER+i)]=(byte)sum; carry=(short)(sum>>8);
        }
        if(carry!=0) CardData.invalid();
        records.nextCounter(scratch,COUNTER);
        signature.init(pair.getPrivate(),Signature.MODE_SIGN);
        signature.update(Domains.QUOTA_RECEIPT,(short)0,(short)Domains.QUOTA_RECEIPT.length);
        signature.update(scratch,(short)2,length);
        signature.update(scratch,COUNTER,(short)8);
        signature.update(scratch,BEFORE,(short)8);
        short signed=signature.sign(scratch,AFTER,(short)8,scratch,SIGNATURE);
        scratch[OUTPUT]=2; Util.setShort(scratch,(short)(OUTPUT+1),length);
        short end=Util.arrayCopyNonAtomic(scratch,(short)2,scratch,(short)(OUTPUT+3),length);
        end=Util.arrayCopyNonAtomic(scratch,COUNTER,scratch,end,(short)8);
        end=Util.arrayCopyNonAtomic(scratch,BEFORE,scratch,end,(short)8);
        end=Util.arrayCopyNonAtomic(scratch,AFTER,scratch,end,(short)8);
        scratch[end++]=(byte)signed;
        end=Util.arrayCopyNonAtomic(scratch,SIGNATURE,scratch,end,signed);
        short receiptLength=(short)(end-OUTPUT);
        prepareOutgoing(apdu,receiptLength);
        records.prepareGrant(scratch,AFTER,(short)(start+50),HASH,OUTPUT,receiptLength);
        // QUOTA_BEFORE_COMMIT
        records.append(scratch,OUTPUT,receiptLength,scratch,COUNTER,true);
        // QUOTA_AFTER_COMMIT
        return receiptLength;
    }
    private short rotateKey(APDU apdu,short total) {
        requirePin();
        short ticketLength=(short)(Domains.ROTATE.length+116);
        if(validateEnvelope(total,Domains.ROTATE,ticketLength)!=total) CardData.invalid();
        // A durable proof allows retry after the key switch or loss of the response.
        if(rotationLength>0 && Util.getShort(rotationProof,(short)1)==ticketLength
                && Util.arrayCompare(rotationProof,(short)3,scratch,(short)2,ticketLength)==0) {
            prepareOutgoing(apdu,rotationLength); return rotationLength;
        }
        if(permission[0]!=1) ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        permission[0]=0; permission[1]=0;
        short start=(short)(2+Domains.ROTATE.length);
        short version=(short)(start+50);
        if(Util.arrayCompare(scratch,(short)(start+16),identity,(short)2,(short)16)!=0
                || Util.arrayCompare(scratch,(short)(start+32),identity,(short)18,(short)16)!=0
                || Util.arrayCompare(scratch,(short)(start+48),identity,(short)0,(short)2)!=0
                || !((scratch[version]&255)>(identity[0]&255)
                    || ((scratch[version]&255)==(identity[0]&255) && (scratch[(short)(version+1)]&255)>(identity[1]&255))))
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        ((ECPublicKey)pair.getPublic()).getW(scratch,(short)512);
        sha.doFinal(scratch,(short)512,(short)65,scratch,(short)600);
        if(Util.arrayCompare(scratch,(short)600,scratch,(short)(start+52),(short)32)!=0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        // Generate only in the inactive slot; the active key survives an interrupted preparation.
        Curve.configure((ECKey)sparePair.getPublic()); Curve.configure((ECKey)sparePair.getPrivate());
        sparePair.genKeyPair();
        ((ECPublicKey)sparePair.getPublic()).getW(scratch,(short)512);
        signature.init(pair.getPrivate(),Signature.MODE_SIGN);
        signature.update(Domains.ROTATE_OLD,(short)0,(short)Domains.ROTATE_OLD.length);
        signature.update(scratch,(short)2,ticketLength);
        short oldLength=signature.sign(scratch,(short)512,(short)65,scratch,(short)600);
        signature.init(sparePair.getPrivate(),Signature.MODE_SIGN);
        signature.update(Domains.ROTATE_NEW,(short)0,(short)Domains.ROTATE_NEW.length);
        signature.update(scratch,(short)2,ticketLength);
        short newLength=signature.sign(scratch,(short)512,(short)65,scratch,(short)700);
        // Never overwrite the published proof before the corresponding key commits.
        rotationStaging[0]=1; Util.setShort(rotationStaging,(short)1,ticketLength);
        short end=Util.arrayCopyNonAtomic(scratch,(short)2,rotationStaging,(short)3,ticketLength);
        end=Util.arrayCopyNonAtomic(scratch,(short)512,rotationStaging,end,(short)65);
        rotationStaging[end++]=(byte)oldLength;
        end=Util.arrayCopyNonAtomic(scratch,(short)600,rotationStaging,end,oldLength);
        rotationStaging[end++]=(byte)newLength;
        end=Util.arrayCopyNonAtomic(scratch,(short)700,rotationStaging,end,newLength);
        prepareOutgoing(apdu,end);
        // ROTATION_BEFORE_COMMIT
        JCSystem.beginTransaction();
        KeyPair previous=pair; pair=sparePair; sparePair=previous;
        byte[] previousProof=rotationProof; rotationProof=rotationStaging; rotationStaging=previousProof;
        Util.arrayCopy(scratch,version,identity,(short)0,(short)2);
        rotationLength=end;
        JCSystem.commitTransaction();
        // ROTATION_AFTER_COMMIT
        sparePair.getPrivate().clearKey();
        Util.arrayFillNonAtomic(rotationStaging,(short)0,(short)rotationStaging.length,(byte)0);
        clearAuthentication();
        return end;
    }
    public void process(APDU a) {
        if(selectingApplet()) return;
        Util.arrayFillNonAtomic(scratch,(short)0,(short)scratch.length,(byte)0);
        byte[] b=a.getBuffer();
        if(b[0]!=(byte)0x80) ISOException.throwIt(ISO7816.SW_CLA_NOT_SUPPORTED);
        byte encoding=b[2];
        if((encoding!=0 && encoding!=1) || b[3]!=0) ISOException.throwIt(ISO7816.SW_INCORRECT_P1P2);
        short n=0;
        boolean retainOutput=false;
        byte instruction=b[1];
        if(instruction==0x20 || instruction==0x22) clearAuthentication();
        try {
        {
            short chunk=a.setIncomingAndReceive();
            n=a.getIncomingLength();
            short offset=a.getOffsetCdata();
            short copied=0;
            if(n>scratch.length) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
            while(chunk>0) {
                if((short)(copied+chunk)>n) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                Util.arrayCopyNonAtomic(b,offset,scratch,copied,chunk);
                copied+=chunk;
                if(copied==n) break;
                offset=ISO7816.OFFSET_CDATA;
                chunk=a.receiveBytes(offset);
            }
            if(copied!=n) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        }
        if(encoding==1) {
            if(instruction!=0x31 && instruction!=0x40 && instruction!=0x70 && instruction!=0x52 && instruction!=0x62) ISOException.throwIt(ISO7816.SW_INCORRECT_P1P2);
            n=CardData.decodeTransport(scratch,n);
        }
        if(n>1104) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        if(n!=0 && (instruction==0x10 || instruction==0x11 || instruction==0x12 || instruction==0x13
                || instruction==0x14 || instruction==0x15 || instruction==0x16 || instruction==0x21
                || instruction==0x30 || instruction==0x72 || instruction==0x75))
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        if(instruction==0x30 || instruction==0x31 || instruction==0x40 || instruction==0x41 || instruction==0x42 || instruction==0x43
                || (instruction>=0x50 && instruction<=0x53) || (instruction>=0x60 && instruction<=0x65))
            authorization.consume(instruction,scratch,n,sha,HASH);
        switch(instruction) {
            case 0x15: b[0]=3; a.setOutgoingAndSend((short)0,(short)1); return;
            case 0x16:
                b[0]=3; b[1]=2; b[2]=1; b[3]=1;
                Util.setShort(b,(short)4,CardRecords.PHOTO_MAX);
                Util.setShort(b,(short)6,CardRecords.PHOTO_CHUNK);
                Util.setShort(b,(short)8,(short)640); b[10]=32;
                a.setOutgoingAndSend((short)0,(short)11); return;
            case 0x50:
                requirePin(); if(n!=0) CardData.invalid();
                n=records.quotaState(scratch,(short)0); send(a,(short)0,n); retainOutput=true; return;
            case 0x51:
                requirePin(); if(n!=0) CardData.invalid();
                random.generateData(claimNonce,(short)0,(short)32); permission[2]=1;
                Util.arrayCopyNonAtomic(claimNonce,(short)0,scratch,(short)0,(short)32);
                records.quotaState(scratch,(short)32); send(a,(short)0,(short)56); retainOutput=true; return;
            case 0x52:
                n=claimQuota(a,n); a.sendBytesLong(scratch,OUTPUT,n); retainOutput=true; return;
            case 0x53:
                requirePin(); if(n!=32) CardData.invalid();
                n=records.cachedGrant(scratch,(short)0,scratch,OUTPUT);
                if(n==0) ISOException.throwIt(ISO7816.SW_FILE_NOT_FOUND);
                send(a,OUTPUT,n); retainOutput=true; return;
            case 0x60:
                requirePin(); if(n!=0) CardData.invalid();
                n=records.read(CardRecords.PHOTO_META,scratch,(short)0); send(a,(short)0,n); retainOutput=true; return;
            case 0x61:
                requirePin(); prepareOutgoing(a,(short)16); n=records.photoBegin(scratch,n,scratch,OUTPUT);
                a.sendBytesLong(scratch,OUTPUT,n); retainOutput=true; return;
            case 0x62:
                requirePin(); records.photoChunk(scratch,n); return;
            case 0x63:
                requirePin(); records.photoCommit(scratch,n); return;
            case 0x64:
                requirePin(); if(n!=2) CardData.invalid();
                short photoIndex=Util.getShort(scratch,(short)0);
                if(photoIndex<0 || photoIndex>=32) CardData.invalid();
                n=records.read((short)(CardRecords.PHOTO_FIRST+photoIndex),scratch,(short)0);
                send(a,(short)0,n); retainOutput=true; return;
            case 0x65:
                requirePin(); if(n!=0) CardData.invalid(); records.photoAbort(); return;
            case 0x75: n=authorization.challenge(b); a.setOutgoingAndSend((short)0,n); return;
            case 0x76: authorization.accept(scratch,n,identity,backendKey,signature); return;
            case 0x43:
                requirePin();
                short archiveLength=(short)(Domains.ARCHIVE.length+60);
                if(validateEnvelope(n,Domains.ARCHIVE,archiveLength)!=n) CardData.invalid();
                short archiveStart=(short)(2+Domains.ARCHIVE.length);
                if(Util.arrayCompare(scratch,archiveStart,identity,(short)2,(short)16)!=0
                        || Util.arrayCompare(scratch,(short)(archiveStart+16),identity,(short)0,(short)2)!=0)
                    ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
                short archiveCount=Util.getShort(scratch,(short)(archiveStart+18));
                if(archiveCount<=0 || archiveCount!=records.count()) CardData.invalid();
                Util.arrayCopyNonAtomic(scratch,(short)(archiveStart+20),scratch,COUNTER,(short)8);
                Util.arrayCopyNonAtomic(scratch,(short)(archiveStart+28),scratch,OLD_HASH,(short)32);
                sha.reset();
                for(short archived=1;archived<=archiveCount;archived++) {
                    short archivedLength=records.read(archived,scratch,OUTPUT);
                    Util.setShort(scratch,LENGTH,archivedLength);
                    sha.update(scratch,LENGTH,(short)2); sha.update(scratch,OUTPUT,archivedLength);
                }
                sha.doFinal(scratch,LENGTH,(short)0,scratch,HASH);
                if(Util.arrayCompare(scratch,HASH,scratch,OLD_HASH,(short)32)!=0)
                    ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
                records.archive(archiveCount,scratch,COUNTER); return;
            case 0x10:
                b[0]=1; b[1]=personalized?(byte)1:(byte)0; b[2]=pin.getTriesRemaining(); b[3]=pin.isValidated()?(byte)1:(byte)0;
                Util.arrayCopyNonAtomic(identity,(short)0,b,(short)4,(short)34);
                a.setOutgoingAndSend((short)0,(short)38); return;
            case 0x11:
                if(!personalized) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
                n=((ECPublicKey)pair.getPublic()).getW(b,(short)0); a.setOutgoingAndSend((short)0,n); return;
            case 0x12: requirePin(); proof(a); retainOutput=true; return;
            case 0x13:
                if(!personalized) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
                n=records.information(b); a.setOutgoingAndSend((short)0,n); return;
            case 0x71:
                n=rotateKey(a,n);
                a.sendBytesLong(rotationProof,(short)0,n); return;
            case 0x72:
                requirePin();
                if(rotationLength==0) ISOException.throwIt(ISO7816.SW_FILE_NOT_FOUND);
                a.setOutgoing(); a.setOutgoingLength(rotationLength);
                a.sendBytesLong(rotationProof,(short)0,rotationLength); return;
            case 0x14:
                if(!personalized) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
                Util.arrayCopyNonAtomic(pinGeneration,(short)0,b,(short)0,(short)4);
                a.setOutgoingAndSend((short)0,(short)4); return;
            case 0x74:
                requirePin();
                if(permission[0]!=1) ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
                permission[0]=0;
                short stateLength=(short)(Domains.PIN_STATE.length+120);
                if(validateEnvelope(n,Domains.PIN_STATE,stateLength)!=n) CardData.invalid();
                short stateStart=(short)(2+Domains.PIN_STATE.length);
                if(Util.arrayCompare(scratch,(short)(stateStart+16),identity,(short)2,(short)16)!=0
                        || Util.arrayCompare(scratch,(short)(stateStart+32),identity,(short)18,(short)16)!=0)
                    ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
                signature.init(pair.getPrivate(),Signature.MODE_SIGN);
                signature.update(Domains.PIN_STATE_PROOF,(short)0,(short)Domains.PIN_STATE_PROOF.length);
                signature.update(scratch,(short)2,stateLength);
                short stateSignature=signature.sign(pinGeneration,(short)0,(short)4,scratch,(short)600);
                Util.arrayCopyNonAtomic(pinGeneration,(short)0,scratch,(short)512,(short)4);
                scratch[516]=(byte)stateSignature;
                Util.arrayCopyNonAtomic(scratch,(short)600,scratch,(short)517,stateSignature);
                send(a,(short)512,(short)(5+stateSignature)); retainOutput=true; return;
            case 0x20:
                if(!personalized) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
                clearAuthentication();
                if(pin.getTriesRemaining()==0) ISOException.throwIt((short)0x6983);

                pinFormat((short)0,n); verifyPin((short)0,(byte)n); return;
            case 0x21: deselect(); return;
            case 0x22: changePin(n); return;
            case 0x30:
                requirePin(); n=records.read((short)0,scratch,(short)0);
                send(a,(short)0,n); retainOutput=true; return;
            case 0x31:
                requirePin(); CardData.profile(scratch,(short)0,n);
                records.read((short)0,scratch,(short)1024);
                short employeeLength=CardData.fieldLength(scratch,(short)0,(short)3);
                if(employeeLength!=CardData.fieldLength(scratch,(short)1024,(short)3)
                        || Util.arrayCompare(scratch,CardData.field(scratch,(short)0,(short)3),
                        scratch,CardData.field(scratch,(short)1024,(short)3),employeeLength)!=0) CardData.invalid();
                records.updateProfile(scratch,n); return;
            case 0x40:
                requirePin(); n=signDecision(a,n);
                a.sendBytesLong(scratch,OUTPUT,n); retainOutput=true; return;
            case 0x41:
                requirePin();
                if(n!=3) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                short start=Util.getShort(scratch,(short)0), limit=(short)(scratch[2]&255);
                if(start<0 || start>records.count() || limit<1 || limit>32) CardData.invalid();
                short returned=(short)(records.count()-start);
                if(returned>limit) returned=limit;
                Util.setShort(b,(short)0,records.count()); Util.setShort(b,(short)2,start); b[4]=(byte)returned;
                for(short i=0;i<returned;i++) Util.setShort(b,(short)(5+2*i),(short)(start+i));
                a.setOutgoingAndSend((short)0,(short)(5+2*returned)); return;
            case 0x42:
                requirePin();
                if(n!=2) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                short index=Util.getShort(scratch,(short)0);
                if(index<0 || index>=records.count()) ISOException.throwIt(ISO7816.SW_FILE_NOT_FOUND);
                n=records.read((short)(index+1),scratch,(short)0);
                send(a,(short)0,n); retainOutput=true; return;
            case 0x23:
                requirePin();
                if(permission[0]!=1) ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
                permission[0]=0;
                if(validateEnvelope(n,Domains.AUTH,(short)131)!=n) ISOException.throwIt(ISO7816.SW_WRONG_DATA);
                if(Util.arrayCompare(scratch,(short)29,identity,(short)2,(short)16)!=0 || Util.arrayCompare(scratch,(short)45,identity,(short)18,(short)16)!=0)
                    ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
                signature.init(pair.getPrivate(),Signature.MODE_SIGN);
                signature.update(Domains.AUTH_PROOF,(short)0,(short)Domains.AUTH_PROOF.length);
                n=signature.sign(scratch,(short)2,(short)131,scratch,(short)256);
                a.setOutgoing(); a.setOutgoingLength(n); a.sendBytesLong(scratch,(short)256,n); retainOutput=true; return;
            case 0x70:
                if(personalized) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
                short end=validateEnvelope(n,Domains.ENROLL,(short)95);
                if(end>=n) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                byte pl=scratch[end];
                if(pl<6 || pl>12 || (short)(end+1+pl)>n) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                pinFormat((short)(end+1),pl);
                short profileStart=(short)(end+1+pl);
                short profileLength;
                if(profileStart==n) {
                    profileStart=1024;
                    for(short tag=1;tag<=5;tag++) {
                        short position=(short)(profileStart+(tag==1?0:5+4*(tag-2)));
                        Util.setShort(scratch,position,tag);
                        Util.setShort(scratch,(short)(position+2),tag==1?(short)1:(short)0);
                    }
                    scratch[(short)(profileStart+4)]=1; profileLength=21;
                } else {
                    if((short)(profileStart+2)>n) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                    profileLength=Util.getShort(scratch,profileStart); profileStart+=2;
                    if(profileLength<0 || (short)(profileStart+profileLength)!=n) CardData.invalid();
                }
                CardData.profile(scratch,profileStart,profileLength);
                Util.arrayCopyNonAtomic(scratch,(short)(end+1),scratch,NEW_PIN,pl);
                Util.arrayCopyNonAtomic(scratch,(short)2,scratch,ENROLL_TICKET,(short)95);
                records.initialize(scratch,NEW_PIN,pl,scratch,profileStart,profileLength);
                pair.genKeyPair();
                short enrollmentProofLength=buildProof(scratch,ENROLL_TICKET);
                prepareOutgoing(a,enrollmentProofLength);
                JCSystem.beginTransaction();
                Util.arrayCopy(scratch,ENROLL_TICKET,ticket,(short)0,(short)95);
                Util.arrayCopy(scratch,(short)(ENROLL_TICKET+61),identity,(short)0,(short)2);
                Util.arrayCopy(scratch,(short)(ENROLL_TICKET+29),identity,(short)2,(short)16);
                Util.arrayCopy(scratch,(short)(ENROLL_TICKET+45),identity,(short)18,(short)16);
                pin.update(scratch,NEW_PIN,pl); personalized=true;
                JCSystem.commitTransaction();
                Util.arrayFillNonAtomic(scratch,enrollmentProofLength,(short)(scratch.length-enrollmentProofLength),(byte)0);
                a.sendBytesLong(scratch,(short)0,enrollmentProofLength); retainOutput=true; return;
            default: ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
        }
        } finally {
            if(JCSystem.getTransactionDepth()!=0) JCSystem.abortTransaction();
            records.clearWork();
            // The runtime can transmit the final response after process returns.
            // Retained response data is transient and cleared on the next APDU,
            // logout, deselect or power reset. PIN commands retain no output.
            if(!retainOutput) Util.arrayFillNonAtomic(scratch,(short)0,(short)scratch.length,(byte)0);
        }
    }
}
