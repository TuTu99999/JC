package releasepass.card;

import javacard.framework.*;
import javacard.security.*;

/** Fresh one-operation online grant. Persistent denial cannot be undone by reset. */
final class CardAuthorization {
    private final byte[] nonce = JCSystem.makeTransientByteArray((short)32, JCSystem.CLEAR_ON_DESELECT);
    private final byte[] payloadHash = JCSystem.makeTransientByteArray((short)32, JCSystem.CLEAR_ON_DESELECT);
    private final byte[] control = JCSystem.makeTransientByteArray((short)4, JCSystem.CLEAR_ON_DESELECT);
    private final byte[] trustedTime = new byte[8];
    private final RandomData random = RandomData.getInstance(RandomData.ALG_SECURE_RANDOM);
    private boolean revoked;

    void clear() {
        Util.arrayFillNonAtomic(nonce,(short)0,(short)32,(byte)0);
        Util.arrayFillNonAtomic(payloadHash,(short)0,(short)32,(byte)0);
        Util.arrayFillNonAtomic(control,(short)0,(short)4,(byte)0);
    }
    void requireActive() {
        if(revoked) ISOException.throwIt((short)0x6984);
    }
    short challenge(byte[] out) {
        requireActive(); clear();
        random.generateData(nonce,(short)0,(short)32); control[0]=1;
        Util.arrayCopyNonAtomic(nonce,(short)0,out,(short)0,(short)32);
        return 32;
    }
    private short compare(byte[] data,short one,byte[] other,short two) {
        for(short i=0;i<8;i++) {
            short a=(short)(data[(short)(one+i)]&255), b=(short)(other[(short)(two+i)]&255);
            if(a<b)return -1; if(a>b)return 1;
        }
        return 0;
    }
    void accept(byte[] data,short total,byte[] identity,ECPublicKey key,Signature signature) {
        requireActive();
        boolean pending=control[0]==1;
        control[0]=0; control[1]=0;
        short length=(short)(Domains.CARD_GRANT.length+124);
        if(!pending || total<(short)(length+3) || Util.getShort(data,(short)0)!=length
                || Util.arrayCompare(data,(short)2,Domains.CARD_GRANT,(short)0,(short)Domains.CARD_GRANT.length)!=0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        short sigOffset=(short)(length+3), sigLength=(short)(data[(short)(length+2)]&255);
        if(sigLength<8 || sigLength>80 || (short)(sigOffset+sigLength)!=total)
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        signature.init(key,Signature.MODE_VERIFY);
        if(!signature.verify(data,(short)2,length,data,sigOffset,sigLength))
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        short start=(short)(2+Domains.CARD_GRANT.length);
        if(Util.arrayCompare(data,start,identity,(short)2,(short)16)!=0
                || Util.arrayCompare(data,(short)(start+16),identity,(short)18,(short)16)!=0
                || Util.arrayCompare(data,(short)(start+32),identity,(short)0,(short)2)!=0
                || Util.arrayCompare(data,(short)(start+34),nonce,(short)0,(short)32)!=0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        short issued=(short)(start+100);
        if(compare(data,issued,trustedTime,(short)0)<0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        byte flags=data[(short)(start+67)];
        JCSystem.beginTransaction();
        Util.arrayCopy(data,issued,trustedTime,(short)0,(short)8);
        if((flags&1)==0)revoked=true;
        JCSystem.commitTransaction();
        requireActive();
        if((flags&7)!=7 || compare(data,(short)(issued+8),data,issued)<=0
                || compare(data,(short)(issued+16),data,issued)<=0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
        control[1]=1; control[2]=data[(short)(start+66)];
        control[3]=flags;
        Util.arrayCopyNonAtomic(data,(short)(start+68),payloadHash,(short)0,(short)32);
    }
    void consume(byte ins,byte[] data,short length,MessageDigest sha,short hashOffset) {
        requireActive();
        boolean granted=control[1]==1 && control[2]==ins;
        control[1]=0;
        sha.doFinal(data,(short)0,length,data,hashOffset);
        if(!granted || Util.arrayCompare(data,hashOffset,payloadHash,(short)0,(short)32)!=0)
            ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
    }

    void requireRelease() {
        if((control[3]&8)==0) ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
    }

    void window(byte[] data,short issued,short expires) {
        if(compare(data,issued,trustedTime,(short)0)>0 || compare(data,expires,trustedTime,(short)0)<=0
            || compare(data,expires,data,issued)<=0) ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
    }
}
