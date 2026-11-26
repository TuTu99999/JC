package lab.inputinfo;

import javacard.framework.APDU;
import javacard.framework.Applet;
import javacard.framework.ISO7816;
import javacard.framework.ISOException;
import javacard.framework.JCSystem;
import javacard.framework.Util;

/** Bai 4: nhap rieng ho ten, ngay sinh qua APDU va doc lai thong tin. */
public final class InputInfoApplet extends Applet {
    private static final byte CLA_INFO = (byte) 0x80;
    private static final byte INS_READ_NAME = (byte) 0x01;
    private static final byte INS_READ_BIRTH_DATE = (byte) 0x02;
    private static final byte INS_READ_ALL = (byte) 0x03;
    private static final byte INS_WRITE_NAME = (byte) 0x10;
    private static final byte INS_WRITE_BIRTH_DATE = (byte) 0x11;

    private final byte[] fullName = new byte[64];
    private final byte[] birthDate = new byte[32];
    private final byte[] incoming = JCSystem.makeTransientByteArray(
            (short) 64, JCSystem.CLEAR_ON_DESELECT);
    private short nameLength;
    private short birthDateLength;

    private InputInfoApplet() {
        // Cac truong ban dau rong, cho nguoi dung gui du lieu vao.
        register();
    }

    public static void install(byte[] parameters, short offset, byte length) {
        new InputInfoApplet();
    }

    private short receiveData(APDU apdu, short maximumLength) {
        byte[] buffer = apdu.getBuffer();
        short count = apdu.setIncomingAndReceive();
        short length = apdu.getIncomingLength();
        if (length == 0 || length > maximumLength) {
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        }

        short received = 0;
        while (received < length) {
            if (count == 0) {
                ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
            }
            Util.arrayCopyNonAtomic(buffer, ISO7816.OFFSET_CDATA,
                    incoming, received, count);
            received += count;
            if (received < length) {
                count = apdu.receiveBytes(ISO7816.OFFSET_CDATA);
            }
        }
        return length;
    }

    public void process(APDU apdu) {
        if (selectingApplet()) {
            return;
        }

        byte[] buffer = apdu.getBuffer();
        if (buffer[ISO7816.OFFSET_CLA] != CLA_INFO) {
            ISOException.throwIt(ISO7816.SW_CLA_NOT_SUPPORTED);
        }
        if (buffer[ISO7816.OFFSET_P1] != 0 || buffer[ISO7816.OFFSET_P2] != 0) {
            ISOException.throwIt(ISO7816.SW_INCORRECT_P1P2);
        }

        short length;
        switch (buffer[ISO7816.OFFSET_INS]) {
            case INS_WRITE_NAME:
                length = receiveData(apdu, (short) fullName.length);
                // Ghi du lieu va do dai trong cung mot transaction.
                JCSystem.beginTransaction();
                Util.arrayCopy(incoming, (short) 0, fullName, (short) 0, length);
                nameLength = length;
                JCSystem.commitTransaction();
                return;

            case INS_WRITE_BIRTH_DATE:
                length = receiveData(apdu, (short) birthDate.length);
                JCSystem.beginTransaction();
                Util.arrayCopy(incoming, (short) 0, birthDate, (short) 0, length);
                birthDateLength = length;
                JCSystem.commitTransaction();
                return;

            case INS_READ_NAME:
                if (nameLength == 0) {
                    ISOException.throwIt(ISO7816.SW_RECORD_NOT_FOUND);
                }
                length = nameLength;
                Util.arrayCopyNonAtomic(fullName, (short) 0, buffer, (short) 0, length);
                break;

            case INS_READ_BIRTH_DATE:
                if (birthDateLength == 0) {
                    ISOException.throwIt(ISO7816.SW_RECORD_NOT_FOUND);
                }
                length = birthDateLength;
                Util.arrayCopyNonAtomic(birthDate, (short) 0, buffer, (short) 0, length);
                break;

            case INS_READ_ALL:
                if (nameLength == 0 || birthDateLength == 0) {
                    ISOException.throwIt(ISO7816.SW_RECORD_NOT_FOUND);
                }
                short offset = Util.arrayCopyNonAtomic(fullName, (short) 0,
                        buffer, (short) 0, nameLength);
                buffer[offset++] = (byte) ' ';
                buffer[offset++] = (byte) '|';
                buffer[offset++] = (byte) ' ';
                length = Util.arrayCopyNonAtomic(birthDate, (short) 0,
                        buffer, offset, birthDateLength);
                break;

            default:
                ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
                return;
        }
        apdu.setOutgoingAndSend((short) 0, length);
    }
}
