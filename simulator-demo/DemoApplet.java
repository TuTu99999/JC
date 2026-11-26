import javacard.framework.*;

/** Small Java Card applet for a local preview, not the production ReleasePass applet. */
public class DemoApplet extends Applet {
    private final OwnerPIN pin;
    private final byte[] profile = {
        'R','e','l','e','a','s','e','P','a','s','s',' ','D','e','m','o','\n',
        'C','a','r','d',':',' ','R','P','-','D','E','M','O','-','0','0','1','\n',
        'O','w','n','e','r',':',' ','D','e','m','o',' ','A','p','p','r','o','v','e','r'
    };

    private DemoApplet() {
        pin = new OwnerPIN((byte)3, (byte)12);
        byte[] initial = {'1','2','3','4','5','6'};
        pin.update(initial, (short)0, (byte)initial.length);
        Util.arrayFillNonAtomic(initial, (short)0, (short)initial.length, (byte)0);
        register();
    }

    public static void install(byte[] data, short offset, byte length) { new DemoApplet(); }
    public void deselect() { pin.reset(); }

    public void process(APDU apdu) {
        if (selectingApplet()) return;
        byte[] b = apdu.getBuffer();
        if (b[ISO7816.OFFSET_CLA] != (byte)0x80) ISOException.throwIt(ISO7816.SW_CLA_NOT_SUPPORTED);
        switch (b[ISO7816.OFFSET_INS]) {
            case 0x10:
                b[0] = pin.getTriesRemaining();
                b[1] = pin.isValidated() ? (byte)1 : (byte)0;
                apdu.setOutgoingAndSend((short)0, (short)2);
                return;
            case 0x20:
                if (pin.getTriesRemaining() == 0) ISOException.throwIt((short)0x6983);
                short length = apdu.setIncomingAndReceive();
                if (length != apdu.getIncomingLength() || length < 6 || length > 12)
                    ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
                if (!pin.check(b, apdu.getOffsetCdata(), (byte)length))
                    ISOException.throwIt((short)(0x63C0 | pin.getTriesRemaining()));
                return;
            case 0x21:
                pin.reset();
                return;
            case 0x30:
                if (!pin.isValidated()) ISOException.throwIt(ISO7816.SW_SECURITY_STATUS_NOT_SATISFIED);
                apdu.setOutgoing();
                apdu.setOutgoingLength((short)profile.length);
                apdu.sendBytesLong(profile, (short)0, (short)profile.length);
                return;
            default: ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
        }
    }
}
