package lab.calculator;

import javacard.framework.APDU;
import javacard.framework.Applet;
import javacard.framework.ISO7816;
import javacard.framework.ISOException;
import javacard.framework.Util;

/** Bai 3: cong, tru, nhan, chia hai so nguyen gui qua APDU. */
public final class CalculatorApplet extends Applet {
    private static final byte CLA_CALCULATOR = (byte) 0x80;
    private static final byte INS_ADD = (byte) 0x01;
    private static final byte INS_SUBTRACT = (byte) 0x02;
    private static final byte INS_MULTIPLY = (byte) 0x03;
    private static final byte INS_DIVIDE = (byte) 0x04;
    private static final short INPUT_LENGTH = (short) 4;
    private static final short RESULT_LENGTH = (short) 4;

    private CalculatorApplet() {
        register();
    }

    public static void install(byte[] parameters, short offset, byte length) {
        new CalculatorApplet();
    }

    public void process(APDU apdu) {
        if (selectingApplet()) {
            return;
        }

        byte[] buffer = apdu.getBuffer();
        if (buffer[ISO7816.OFFSET_CLA] != CLA_CALCULATOR) {
            ISOException.throwIt(ISO7816.SW_CLA_NOT_SUPPORTED);
        }
        byte instruction = buffer[ISO7816.OFFSET_INS];
        if (instruction < INS_ADD || instruction > INS_DIVIDE) {
            ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
        }
        if (buffer[ISO7816.OFFSET_P1] != 0 || buffer[ISO7816.OFFSET_P2] != 0) {
            ISOException.throwIt(ISO7816.SW_INCORRECT_P1P2);
        }

        // Data gom hai so short co dau, moi so 2 byte, byte cao truoc.
        short received = apdu.setIncomingAndReceive();
        if (apdu.getIncomingLength() != INPUT_LENGTH) {
            ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
        }
        while (received < INPUT_LENGTH) {
            short count = apdu.receiveBytes((short) (ISO7816.OFFSET_CDATA + received));
            if (count == 0) {
                ISOException.throwIt(ISO7816.SW_WRONG_LENGTH);
            }
            received += count;
        }

        // Dung int cho ket qua de phep nhan hai short giu du gia tri.
        int left = Util.getShort(buffer, ISO7816.OFFSET_CDATA);
        int right = Util.getShort(buffer, (short) (ISO7816.OFFSET_CDATA + 2));
        int result;
        switch (instruction) {
            case INS_ADD:
                result = left + right;
                break;
            case INS_SUBTRACT:
                result = left - right;
                break;
            case INS_MULTIPLY:
                result = left * right;
                break;
            case INS_DIVIDE:
                if (right == 0) {
                    ISOException.throwIt(ISO7816.SW_WRONG_DATA);
                }
                // Chia nguyen, bo phan le ve phia 0, vi du -7 / 2 = -3.
                result = left / right;
                break;
            default:
                ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
                return;
        }

        // Gui ket qua int co dau 4 byte, byte cao truoc.
        buffer[0] = (byte) (result >> 24);
        buffer[1] = (byte) (result >> 16);
        buffer[2] = (byte) (result >> 8);
        buffer[3] = (byte) result;
        apdu.setOutgoingAndSend((short) 0, RESULT_LENGTH);
    }
}
