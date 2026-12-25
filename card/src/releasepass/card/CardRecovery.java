package releasepass.card;

import javacard.framework.*;
import javacard.security.*;
import javacardx.crypto.Cipher;

/** Independent RSA-OAEP-SHA256 transport key; no data key is ever exported. */
final class CardRecovery {
    private final KeyPair transport = new KeyPair(KeyPair.ALG_RSA_CRT, KeyBuilder.LENGTH_RSA_2048);
    private final Cipher oaep = Cipher.getInstance(Cipher.CIPHER_RSA, Cipher.PAD_PKCS1_OAEP_SHA256, false);
    final byte[] plain = JCSystem.makeTransientByteArray((short)128, JCSystem.CLEAR_ON_DESELECT);
    short version;
    CardRecovery() { transport.genKeyPair(); }
    short publicKey(byte[] output, short offset) {
        RSAPublicKey pub = (RSAPublicKey)transport.getPublic();
        if (pub.getModulus(output,offset)!=256 || pub.getExponent(output,(short)(offset+256))!=3)
            ISOException.throwIt(ISO7816.SW_DATA_INVALID);
        return 259;
    }
    void decrypt(byte[] input, short offset, short expected) {
        clear();
        oaep.init(transport.getPrivate(), Cipher.MODE_DECRYPT);
        if (oaep.doFinal(input,offset,(short)256,plain,(short)0)!=expected)
            ISOException.throwIt(ISO7816.SW_DATA_INVALID);
    }
    short integer(short offset) {
        if (plain[offset]!=0 || plain[(short)(offset+1)]!=0) ISOException.throwIt(ISO7816.SW_DATA_INVALID);
        short value=Util.getShort(plain,(short)(offset+2));
        if (value<0) ISOException.throwIt(ISO7816.SW_DATA_INVALID);
        return value;
    }
    void clear() { Util.arrayFillNonAtomic(plain,(short)0,(short)plain.length,(byte)0); }
}
