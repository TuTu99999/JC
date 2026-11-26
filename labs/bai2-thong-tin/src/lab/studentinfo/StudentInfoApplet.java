package lab.studentinfo;

import javacard.framework.APDU;
import javacard.framework.Applet;
import javacard.framework.ISO7816;
import javacard.framework.ISOException;
import javacard.framework.Util;

/** Bai 2: doc ho ten, ngay sinh va ca hai tu du lieu co dinh. */
public final class StudentInfoApplet extends Applet {
    private static final byte CLA_STUDENT = (byte) 0x80;
    private static final byte INS_GET_NAME = (byte) 0x01;
    private static final byte INS_GET_BIRTH_DATE = (byte) 0x02;
    private static final byte INS_GET_ALL = (byte) 0x03;

    // Du lieu mau ASCII, duoc gan san khi tao applet.
    private static final byte[] FULL_NAME = {
        'P', 'h', 'a', 'm', ' ', 'K', 'h', 'a', 'c', ' ', 'T', 'u'
    };
    private static final byte[] BIRTH_DATE = {
        '0', '1', '/', '0', '4', '/', '2', '0', '0', '4'
    };
    private final byte[] allInformation;

    private StudentInfoApplet() {
        // Noi ho ten va ngay sinh, ngan cach bang " | ".
        allInformation = new byte[FULL_NAME.length + 3 + BIRTH_DATE.length];
        short offset = Util.arrayCopyNonAtomic(FULL_NAME, (short) 0,
                allInformation, (short) 0, (short) FULL_NAME.length);
        allInformation[offset++] = (byte) ' ';
        allInformation[offset++] = (byte) '|';
        allInformation[offset++] = (byte) ' ';
        Util.arrayCopyNonAtomic(BIRTH_DATE, (short) 0, allInformation, offset,
                (short) BIRTH_DATE.length);
        register();
    }

    public static void install(byte[] parameters, short offset, byte length) {
        new StudentInfoApplet();
    }

    public void process(APDU apdu) {
        if (selectingApplet()) {
            return;
        }

        byte[] buffer = apdu.getBuffer();
        if (buffer[ISO7816.OFFSET_CLA] != CLA_STUDENT) {
            ISOException.throwIt(ISO7816.SW_CLA_NOT_SUPPORTED);
        }
        if (buffer[ISO7816.OFFSET_P1] != 0 || buffer[ISO7816.OFFSET_P2] != 0) {
            ISOException.throwIt(ISO7816.SW_INCORRECT_P1P2);
        }

        byte[] response;
        switch (buffer[ISO7816.OFFSET_INS]) {
            case INS_GET_NAME:
                response = FULL_NAME;
                break;
            case INS_GET_BIRTH_DATE:
                response = BIRTH_DATE;
                break;
            case INS_GET_ALL:
                response = allInformation;
                break;
            default:
                ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
                return;
        }

        Util.arrayCopyNonAtomic(response, (short) 0, buffer, (short) 0,
                (short) response.length);
        apdu.setOutgoingAndSend((short) 0, (short) response.length);
    }
}
