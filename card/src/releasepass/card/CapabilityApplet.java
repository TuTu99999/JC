package releasepass.card;
import javacard.framework.*;
import javacard.security.*;
import javacardx.crypto.Cipher;
import javacardx.apdu.ExtendedLength;

/** Diagnostic-only applet: uses caller-provided test keys; never handles ReleasePass identity keys. */
public final class CapabilityApplet extends Applet implements ExtendedLength {
    private final byte[] temp=JCSystem.makeTransientByteArray((short)1024,JCSystem.CLEAR_ON_DESELECT);
    private final MessageDigest sha=MessageDigest.getInstance(MessageDigest.ALG_SHA_256,false);
    private final CardHmac cardHmac=new CardHmac(sha);
    private KeyPair pair;
    private RandomData random;
    private short counter;
    private CapabilityApplet(){register();}
    public static void install(byte[] b,short o,byte n){new CapabilityApplet();}
    public void process(APDU a){
        if(selectingApplet())return;
        byte[] b=a.getBuffer();
        if(b[0]!=(byte)0x80)ISOException.throwIt(ISO7816.SW_CLA_NOT_SUPPORTED);
        byte ins=b[1]; short copied=0,n,total=0;
        try {
            if(ins==0x60){
                b[0]=JCSystem.getVersion()>(short)0x0300?(byte)3:(byte)2;
                Util.setShort(b,(short)1,JCSystem.getVersion());
                Util.setShort(b,(short)3,JCSystem.getMaxCommitCapacity());
                Util.setShort(b,(short)5,JCSystem.getAvailableMemory(JCSystem.MEMORY_TYPE_TRANSIENT_DESELECT));
                Util.setShort(b,(short)7,JCSystem.getAvailableMemory(JCSystem.MEMORY_TYPE_PERSISTENT));
                a.setOutgoingAndSend((short)0,(short)9);return;
            }
            if(ins==0x69){counter++;Util.setShort(b,(short)0,counter);a.setOutgoingAndSend((short)0,(short)2);return;}
            if(ins==0x67){if(random==null)random=RandomData.getInstance(RandomData.ALG_SECURE_RANDOM);random.generateData(b,(short)0,(short)32);a.setOutgoingAndSend((short)0,(short)32);return;}
            if(ins==0x65){
                if(pair==null){pair=new KeyPair(KeyPair.ALG_EC_FP,KeyBuilder.LENGTH_EC_FP_256);Curve.configure((ECKey)pair.getPrivate());Curve.configure((ECKey)pair.getPublic());}
                pair.genKeyPair();n=((ECPublicKey)pair.getPublic()).getW(b,(short)0);a.setOutgoingAndSend((short)0,n);return;
            }
            n=a.setIncomingAndReceive(); total=a.getIncomingLength(); short offset=a.getOffsetCdata();
            if(total>4096)ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
            if(ins==0x61)sha.reset();
            while(n>0){
                if((short)(copied+n)>total)ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                if(ins==0x61)sha.update(b,offset,n);
                else {if((short)(copied+n)>temp.length)ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);Util.arrayCopyNonAtomic(b,offset,temp,copied,n);}
                copied+=n;if(copied==total)break;offset=ISO7816.OFFSET_CDATA;n=a.receiveBytes(offset);
            }
            if(copied!=total)ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
            if(ins==0x61)n=sha.doFinal(temp,(short)0,(short)0,b,(short)0);
            else if(ins==0x62 || ins==0x63){
                if(total<(ins==0x62?48:16))ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                AESKey k=(AESKey)KeyBuilder.buildKey(KeyBuilder.TYPE_AES,KeyBuilder.LENGTH_AES_128,false);k.setKey(temp,(short)0);
                if(ins==0x62){Cipher cipher=Cipher.getInstance(Cipher.ALG_AES_BLOCK_128_CBC_NOPAD,false);cipher.init(k,Cipher.MODE_ENCRYPT,temp,(short)16,(short)16);n=cipher.doFinal(temp,(short)32,(short)(total-32),b,(short)0);}
                else {Signature s=Signature.getInstance(Signature.ALG_AES_CMAC_128,false);s.init(k,Signature.MODE_SIGN);n=s.sign(temp,(short)16,(short)(total-16),b,(short)0);}
                k.clearKey();
            }else if(ins==0x64){
                if(total<33)ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                HMACKey k=(HMACKey)KeyBuilder.buildKey(KeyBuilder.TYPE_HMAC,(short)256,false);k.setKey(temp,(short)0,(short)32);
                Signature s=Signature.getInstance(Signature.ALG_HMAC_SHA_256,false);s.init(k,Signature.MODE_SIGN);n=s.sign(temp,(short)32,(short)(total-32),b,(short)0);k.clearKey();
            }else if(ins==0x6a){
                if(total<2)ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                short keyLength=Util.getShort(temp,(short)0);
                if(keyLength<0 || keyLength>(short)(total-2))ISOException.throwIt(ISO7816.SW_WRONG_DATA);
                cardHmac.init(temp,(short)2,keyLength);
                try {n=cardHmac.sign(temp,(short)(2+keyLength),(short)(total-2-keyLength),b,(short)0);}
                finally {cardHmac.clear();}
            }else if(ins==0x68){
                if(total<6)ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                short rounds=Util.getShort(temp,(short)0), pw=(short)(temp[2]&255),salt=(short)(temp[3]&255);
                if(rounds<1 || rounds>10000 || pw<1 || pw>64 || salt<1 || salt>32 || total!=(short)(4+pw+salt))ISOException.throwIt(ISO7816.SW_WRONG_DATA);
                cardHmac.init(temp,(short)4,pw);
                try {
                Util.arrayCopyNonAtomic(temp,(short)(4+pw),temp,(short)64,salt);
                Util.arrayFillNonAtomic(temp,(short)(64+salt),(short)4,(byte)0);temp[(short)(67+salt)]=1;
                cardHmac.sign(temp,(short)64,(short)(salt+4),temp,(short)128);
                Util.arrayCopyNonAtomic(temp,(short)128,temp,(short)160,(short)32);
                for(short round=1;round<rounds;round++){
                    cardHmac.sign(temp,(short)128,(short)32,temp,(short)224);
                    for(short i=0;i<32;i++)temp[(short)(160+i)]^=temp[(short)(224+i)];
                    Util.arrayCopyNonAtomic(temp,(short)224,temp,(short)128,(short)32);
                }
                Util.arrayCopyNonAtomic(temp,(short)160,b,(short)0,(short)32);n=32;
                }finally {cardHmac.clear();}
            }else if(ins==0x66){
                if(pair==null)ISOException.throwIt(ISO7816.SW_CONDITIONS_NOT_SATISFIED);
                Signature s=Signature.getInstance(Signature.ALG_ECDSA_SHA_256,false);s.init(pair.getPrivate(),Signature.MODE_SIGN);n=s.sign(temp,(short)0,total,b,(short)0);
            }else ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
            Util.arrayFillNonAtomic(temp,(short)0,(short)temp.length,(byte)0);
            a.setOutgoingAndSend((short)0,n);
        }catch(CryptoException e){ISOException.throwIt((short)(0x6F00|e.getReason()));}
    }
}
