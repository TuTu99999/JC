package lab.hello;

import javacard.framework.APDU;
import javacard.framework.Applet;
import javacard.framework.ISO7816;
import javacard.framework.ISOException;
import javacard.framework.Util;

/** Bai 1: tra ve chuoi ASCII "Hello" qua APDU. */
public final class HelloApplet extends Applet {
    private static final byte CLA_HELLO = (byte) 0x80;
    private static final byte INS_HELLO = (byte) 0x00;
    private static final byte[] MESSAGE = {
        (byte) 'H', (byte) 'e', (byte) 'l', (byte) 'l', (byte) 'o'
    };

    private HelloApplet() {
        register();
    }

    public static void install(byte[] parameters, short offset, byte length) {
        new HelloApplet();
    }

    public void process(APDU apdu) {
        // SELECT do Java Card Runtime xu ly, khong tra "Hello" o buoc nay.
        if (selectingApplet()) {
            return;
        }

        byte[] buffer = apdu.getBuffer();
        if (buffer[ISO7816.OFFSET_CLA] != CLA_HELLO) {
            ISOException.throwIt(ISO7816.SW_CLA_NOT_SUPPORTED);
        }
        if (buffer[ISO7816.OFFSET_INS] != INS_HELLO) {
            ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
        }
        if (buffer[ISO7816.OFFSET_P1] != 0 || buffer[ISO7816.OFFSET_P2] != 0) {
            ISOException.throwIt(ISO7816.SW_INCORRECT_P1P2);
        }

        Util.arrayCopyNonAtomic(MESSAGE, (short) 0, buffer, (short) 0,
                (short) MESSAGE.length);
        apdu.setOutgoingAndSend((short) 0, (short) MESSAGE.length);
    }
}
