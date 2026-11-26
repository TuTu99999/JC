package releasepass.card;

import javacard.framework.*;
import javacard.security.*;
import javacardx.crypto.Cipher;

/** Encrypted double-buffered records. Only small metadata updates enter a transaction. */
final class CardRecords {
    static final short CAPACITY = 32;
    static final short ROUNDS = 10000;
    static final short QUOTA = 33;
    static final short PHOTO_META = 34;
    static final short PHOTO_FIRST = 35;
    static final short PHOTO_MAX = 32000;
    static final short PHOTO_CHUNK = 1000;
    private static final short STRIDE = 1088;
    private static final short HEADER = 26;
    private final byte[] profile0 = new byte[704];
    private final byte[] profile1 = new byte[704];
    private final byte[] receipts0a = new byte[17408];
    private final byte[] receipts0b = new byte[17408];
    private final byte[] receipts1a = new byte[17408];
    private final byte[] receipts1b = new byte[17408];
    private final byte[] aux0 = new byte[2176];
    private final byte[] aux1 = new byte[2176];
    private final byte[] photos0a = new byte[17408];
    private final byte[] photos0b = new byte[17408];
    private final byte[] photos1a = new byte[17408];
    private final byte[] photos1b = new byte[17408];
    private final byte[] active = new byte[67];
    private short photoPages;
    private final byte[] state = JCSystem.makeTransientByteArray((short)512, JCSystem.CLEAR_ON_DESELECT);
    private final byte[] upload = JCSystem.makeTransientByteArray((short)51, JCSystem.CLEAR_ON_DESELECT);
    private final short[] uploadState = JCSystem.makeTransientShortArray((short)2, JCSystem.CLEAR_ON_DESELECT);
    private final MessageDigest photoSha = MessageDigest.getInstance(MessageDigest.ALG_SHA_256, false);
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
        Util.arrayFillNonAtomic(state, (short)0, (short)state.length, (byte)0);
        hmac.clear();
    }

    void clear() {
        enc.clearKey(); mac.clearKey(); newEnc.clearKey(); newMac.clearKey();
        clearWork();
        clearUpload();
        Util.arrayFillNonAtomic(state,(short)0,(short)state.length,(byte)0);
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
        if (record == QUOTA || record == PHOTO_META) return side == 0 ? aux0 : aux1;
        if (record >= PHOTO_FIRST) {
            if (record < (short)(PHOTO_FIRST+16)) return side == 0 ? photos0a : photos1a;
            return side == 0 ? photos0b : photos1b;
        }
        if (record <= 16) return side == 0 ? receipts0a : receipts1a;
        return side == 0 ? receipts0b : receipts1b;
    }

    private short offset(short record) {
        if (record == 0) return 0;
        if (record == QUOTA || record == PHOTO_META) return (short)((short)(record-QUOTA)*STRIDE);
        if (record >= PHOTO_FIRST) return (short)((short)((short)(record-PHOTO_FIRST)%16)*STRIDE);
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
        Util.arrayFillNonAtomic(state,(short)0,(short)state.length,(byte)0);
        // balance8, grantSequence8, lastTicketHash32, cachedReceiptLength2.
        active[QUOTA]=1;
        stage(QUOTA,state,(short)0,(short)50,false);
        active[QUOTA]=0;
        active[PHOTO_META]=1;
        stage(PHOTO_META,state,(short)0,(short)39,false);
        active[PHOTO_META]=0;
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
        short maximum = record == 0 ? (short)656 : (short)1040;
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
        if (!visible(record)) ISOException.throwIt(ISO7816.SW_FILE_NOT_FOUND);
        return readSide(record,active[record],output,out);
    }

    private boolean visible(short record) {
        return record>=0 && (record<=count || record==QUOTA || record==PHOTO_META
            || (record>=PHOTO_FIRST && record<(short)(PHOTO_FIRST+photoPages)));
    }

    private short readSide(short record,byte side,byte[] output,short out) {
        byte[] data = bank(record, side);
        short base = offset(record);
        short length = verify(record, side, false);
        if(out<0 || out>(short)(output.length-length)) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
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
        short maximum = record == 0 ? (short)640 : (short)1024;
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
        clearUpload();
        for (short record = 0; record < active.length; record++) {
            if(!visible(record)) continue;
            short size = read(record, work, (short)0);
            stage(record, work, (short)0, size, true);
        }
    }

    // Caller commits these pointer updates atomically with OwnerPIN.update.
    void activatePinChange() {
        for (short record = 0; record < active.length; record++) {
            if(visible(record)) active[record] = (byte)(1 - active[record]);
        }
        saltSlot = (byte)(1 - saltSlot);
    }

    void nextCounter(byte[] output, short out) {
        if (count == CAPACITY) ISOException.throwIt(ISO7816.SW_FILE_FULL);
        Util.arrayCopyNonAtomic(counter, (short)0, output, out, (short)8);
        CardData.increment(output, out, (short)8);
    }

    void append(byte[] receipt, short start, short length, byte[] next, short nextOffset) {
        append(receipt,start,length,next,nextOffset,false);
    }

    void append(byte[] receipt, short start, short length, byte[] next, short nextOffset,boolean quotaChanged) {
        short record = (short)(count + 1);
        if (record > CAPACITY) ISOException.throwIt(ISO7816.SW_FILE_FULL);
        stage(record, receipt, start, length, false);
        JCSystem.beginTransaction();
        active[record] = (byte)(1 - active[record]);
        if(quotaChanged) active[QUOTA]=(byte)(1-active[QUOTA]);
        Util.arrayCopy(next, nextOffset, counter, (short)0, (short)8);
        count = record;
        // RECORDS_BEFORE_TRANSACTION_COMMIT
        JCSystem.commitTransaction();
        // RECORDS_AFTER_COMMIT
        cleanup();
    }

    void cleanup() {
        for (short record = 0; record < active.length; record++) {
            if(!visible(record)) {
                if(record>=PHOTO_FIRST) {
                    Util.arrayFillNonAtomic(bank(record,(byte)0),offset(record),STRIDE,(byte)0);
                    Util.arrayFillNonAtomic(bank(record,(byte)1),offset(record),STRIDE,(byte)0);
                }
                continue;
            }
            byte[] data = bank(record, (byte)(1 - active[record]));
            Util.arrayFillNonAtomic(data, offset(record), record == 0 ? (short)704 : STRIDE, (byte)0);
        }
        Util.arrayFillNonAtomic(salts, (short)((1 - saltSlot) * 16), (short)16, (byte)0);
    }

    short count() { return count; }

    short quotaState(byte[] output,short out) {
        read(QUOTA,state,(short)0);
        Util.arrayCopyNonAtomic(state,(short)0,output,out,(short)16);
        Util.arrayCopyNonAtomic(counter,(short)0,output,(short)(out+16),(short)8);
        return 24;
    }

    void currentCounter(byte[] output,short out) {
        Util.arrayCopyNonAtomic(counter,(short)0,output,out,(short)8);
    }

    void quotaValues(byte[] output,short before,short after,boolean spend) {
        read(QUOTA,state,(short)0);
        Util.arrayCopyNonAtomic(state,(short)0,output,before,(short)8);
        Util.arrayCopyNonAtomic(state,(short)0,output,after,(short)8);
        if(spend) {
            if(CardData.zero(state,(short)0,(short)8)) ISOException.throwIt((short)0x6A85);
            for(short i=(short)(after+7);i>=after;i--) {
                byte old=output[i]; output[i]--;
                if(old!=0) break;
            }
        }
    }

    void prepareSpend(byte[] balance,short position) {
        short size=read(QUOTA,state,(short)0);
        Util.arrayCopyNonAtomic(balance,position,state,(short)0,(short)8);
        stage(QUOTA,state,(short)0,size,false);
    }

    short cachedGrant(byte[] digest,short start,byte[] output,short out) {
        short size=read(QUOTA,state,(short)0);
        short length=Util.getShort(state,(short)48);
        if(length<0 || (short)(50+length)!=size) CardData.invalid();
        if(length==0 || Util.arrayCompare(state,(short)16,digest,start,(short)32)!=0) return 0;
        Util.arrayCopyNonAtomic(state,(short)50,output,out,length);
        return length;
    }

    void prepareGrant(byte[] data,short balance,short sequence,short digest,short receipt,short size) {
        if(size<0 || size>462) CardData.invalid();
        Util.arrayCopyNonAtomic(data,balance,state,(short)0,(short)8);
        Util.arrayCopyNonAtomic(data,sequence,state,(short)8,(short)8);
        Util.arrayCopyNonAtomic(data,digest,state,(short)16,(short)32);
        Util.setShort(state,(short)48,size);
        Util.arrayCopyNonAtomic(data,receipt,state,(short)50,size);
        stage(QUOTA,state,(short)0,(short)(50+size),false);
    }

    private void clearUpload() {
        Util.arrayFillNonAtomic(upload,(short)0,(short)upload.length,(byte)0);
        uploadState[0]=0; uploadState[1]=0;
    }

    short photoBegin(byte[] data,short length,byte[] output,short out) {
        if(length!=35) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short size=Util.getShort(data,(short)0);
        if(size<1 || size>PHOTO_MAX || (data[2]!=1 && data[2]!=2)) CardData.invalid();
        clearUpload();
        random.generateData(upload,(short)0,(short)16);
        Util.arrayCopyNonAtomic(data,(short)0,upload,(short)16,(short)35);
        uploadState[0]=size;
        Util.arrayCopyNonAtomic(upload,(short)0,output,out,(short)16);
        return 16;
    }

    private void requireUpload(byte[] data,short length) {
        if(length<16 || uploadState[0]==0 || Util.arrayCompare(data,(short)0,upload,(short)0,(short)16)!=0)
            ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
    }

    void photoChunk(byte[] data,short length) {
        requireUpload(data,length);
        if(length<19) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short index=Util.getShort(data,(short)16);
        short pages=(short)((short)((short)(uploadState[0]-1)/PHOTO_CHUNK)+1);
        if(index<0 || index>=pages || index>uploadState[1]) CardData.invalid();
        short expected=index==(short)(pages-1)?(short)(uploadState[0]-(short)(index*PHOTO_CHUNK)):PHOTO_CHUNK;
        if(length!=(short)(18+expected)) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short record=(short)(PHOTO_FIRST+index);
        if(index<uploadState[1]) {
            short old=readSide(record,(byte)(1-active[record]),work,(short)1280);
            if(old!=expected || Util.arrayCompare(data,(short)18,work,(short)1280,expected)!=0)
                ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
            return;
        }
        if(index==0) {
            if(upload[18]==1) {
                if(expected<3 || data[18]!=(byte)0xff || data[19]!=(byte)0xd8 || data[20]!=(byte)0xff) CardData.invalid();
            } else {
                if(expected<8 || data[18]!=(byte)0x89 || data[19]!='P' || data[20]!='N' || data[21]!='G'
                    || data[22]!=13 || data[23]!=10 || data[24]!=26 || data[25]!=10) CardData.invalid();
            }
        }
        stage(record,data,(short)18,expected,false);
        uploadState[1]++;
    }

    void photoCommit(byte[] data,short length) {
        requireUpload(data,length);
        if(length!=16) ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        short pages=(short)((short)((short)(uploadState[0]-1)/PHOTO_CHUNK)+1);
        if(uploadState[1]!=pages) ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
        photoSha.reset();
        for(short i=0;i<pages;i++) {
            short record=(short)(PHOTO_FIRST+i);
            short size=readSide(record,(byte)(1-active[record]),work,(short)0);
            photoSha.update(work,(short)0,size);
        }
        photoSha.doFinal(work,(short)0,(short)0,work,(short)1280);
        if(Util.arrayCompare(work,(short)1280,upload,(short)19,(short)32)!=0) CardData.invalid();
        read(PHOTO_META,state,(short)0);
        CardData.increment(state,(short)35,(short)4);
        Util.arrayCopyNonAtomic(upload,(short)16,state,(short)0,(short)35);
        stage(PHOTO_META,state,(short)0,(short)39,false);
        // PHOTO_BEFORE_COMMIT
        JCSystem.beginTransaction();
        active[PHOTO_META]=(byte)(1-active[PHOTO_META]);
        for(short i=0;i<pages;i++) active[(short)(PHOTO_FIRST+i)]=(byte)(1-active[(short)(PHOTO_FIRST+i)]);
        photoPages=pages;
        // PHOTO_BEFORE_TRANSACTION_COMMIT
        JCSystem.commitTransaction();
        // PHOTO_AFTER_COMMIT
        clearUpload(); cleanup();
    }

    void photoAbort() { clearUpload(); cleanup(); }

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
        Util.setShort(output, (short)23, (short)640);
        Util.setShort(output, (short)25, (short)1024);
        Util.arrayCopyNonAtomic(counter, (short)0, output, (short)27, (short)8);
        return 35;
    }
}
