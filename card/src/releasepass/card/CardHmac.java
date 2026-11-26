package releasepass.card;

import javacard.framework.JCSystem;
import javacard.framework.Util;
import javacard.security.CryptoException;
import javacard.security.MessageDigest;

/** RFC 2104 HMAC-SHA256 using the card SHA-256 engine. No host-side KDF. */
final class CardHmac {
    private final MessageDigest digest=MessageDigest.getInstance(MessageDigest.ALG_SHA_256,false);
    // ipad[64] || opad[64] || inner digest[32] || initialized flag[1].
    private final byte[] work=JCSystem.makeTransientByteArray((short)161,JCSystem.CLEAR_ON_DESELECT);

    void clear(){
        Util.arrayFillNonAtomic(work,(short)0,(short)work.length,(byte)0);
        digest.reset();
    }

    void init(byte[] key,short offset,short length){
        clear();
        if(length<0)CryptoException.throwIt(CryptoException.ILLEGAL_VALUE);
        if(length>64){
            digest.doFinal(key,offset,length,work,(short)128);
            key=work;offset=128;length=32;
        }
        Util.arrayFillNonAtomic(work,(short)0,(short)64,(byte)0x36);
        Util.arrayFillNonAtomic(work,(short)64,(short)64,(byte)0x5c);
        for(short i=0;i<length;i++){
            work[i]^=key[(short)(offset+i)];
            work[(short)(64+i)]^=key[(short)(offset+i)];
        }
        Util.arrayFillNonAtomic(work,(short)128,(short)32,(byte)0);
        work[160]=1;
    }

    short sign(byte[] input,short offset,short length,byte[] output,short outputOffset){
        if(work[160]!=1)CryptoException.throwIt(CryptoException.UNINITIALIZED_KEY);
        try {
            digest.reset();digest.update(work,(short)0,(short)64);
            digest.doFinal(input,offset,length,work,(short)128);
            digest.update(work,(short)64,(short)64);
            return digest.doFinal(work,(short)128,(short)32,output,outputOffset);
        } finally {
            Util.arrayFillNonAtomic(work,(short)128,(short)32,(byte)0);
        }
    }
}
