package lab.studentrecord;

import javacard.framework.APDU;
import javacard.framework.Applet;
import javacard.framework.ISO7816;
import javacard.framework.ISOException;
import javacard.framework.JCSystem;
import javacard.framework.Util;

/** Bai 5: nhan chuoi MSV|Ho ten|Ngay sinh|Que quan va doc tung truong. */
public final class StudentRecordApplet extends Applet {
    private static final byte CLA_RECORD = (byte) 0x80;
    // INS 01: MSV, 02: ho ten, 03: ngay sinh, 04: que quan.
    private static final byte INS_READ_FIRST_FIELD = (byte) 0x01;
    private static final byte INS_READ_ALL = (byte) 0x05;
    private static final byte INS_WRITE_RECORD = (byte) 0x10;
    private static final byte SEPARATOR = (byte) '|';
    private static final short MAX_LENGTH = (short) 192;
    private static final short FIELD_COUNT = (short) 4;

    private final byte[] record = new byte[MAX_LENGTH];
    private final short[] fieldOffsets = new short[FIELD_COUNT];
    private final short[] fieldLengths = new short[FIELD_COUNT];
    private short recordLength;

    // Nhan va kiem tra tren RAM truoc khi cap nhat du lieu da luu.
    private final byte[] incoming = JCSystem.makeTransientByteArray(
            MAX_LENGTH, JCSystem.CLEAR_ON_DESELECT);
    private final short[] incomingOffsets = JCSystem.makeTransientShortArray(
            FIELD_COUNT, JCSystem.CLEAR_ON_DESELECT);
    private final short[] incomingLengths = JCSystem.makeTransientShortArray(
            FIELD_COUNT, JCSystem.CLEAR_ON_DESELECT);

    private StudentRecordApplet() {
        register();
    }

    public static void install(byte[] parameters, short offset, byte length) {
        new StudentRecordApplet();
    }

    private short receiveRecord(APDU apdu) {
        byte[] buffer = apdu.getBuffer();
        short count = apdu.setIncomingAndReceive();
        short length = apdu.getIncomingLength();
        if (length == 0 || length > MAX_LENGTH) {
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

    private void splitFields(short length) {
        short field = 0;
        short start = 0;
        for (short index = 0; index < length; index++) {
            if (incoming[index] == SEPARATOR) {
                if (field >= (short) (FIELD_COUNT - 1) || index == start) {
                    ISOException.throwIt(ISO7816.SW_WRONG_DATA);
                }
                incomingOffsets[field] = start;
                incomingLengths[field] = (short) (index - start);
                field++;
                start = (short) (index + 1);
            }
        }
        if (field != (short) (FIELD_COUNT - 1) || start == length) {
            ISOException.throwIt(ISO7816.SW_WRONG_DATA);
        }
        incomingOffsets[field] = start;
        incomingLengths[field] = (short) (length - start);
    }

    public void process(APDU apdu) {
        if (selectingApplet()) {
            return;
        }

        byte[] buffer = apdu.getBuffer();
        if (buffer[ISO7816.OFFSET_CLA] != CLA_RECORD) {
            ISOException.throwIt(ISO7816.SW_CLA_NOT_SUPPORTED);
        }
        if (buffer[ISO7816.OFFSET_P1] != 0 || buffer[ISO7816.OFFSET_P2] != 0) {
            ISOException.throwIt(ISO7816.SW_INCORRECT_P1P2);
        }

        byte instruction = buffer[ISO7816.OFFSET_INS];
        if (instruction == INS_WRITE_RECORD) {
            short length = receiveRecord(apdu);
            splitFields(length);

            // Luu ca chuoi, vi tri cac truong va do dai trong cung transaction.
            JCSystem.beginTransaction();
            Util.arrayCopy(incoming, (short) 0, record, (short) 0, length);
            for (short field = 0; field < FIELD_COUNT; field++) {
                fieldOffsets[field] = incomingOffsets[field];
                fieldLengths[field] = incomingLengths[field];
            }
            recordLength = length;
            JCSystem.commitTransaction();
            return;
        }

        if (instruction < INS_READ_FIRST_FIELD || instruction > INS_READ_ALL) {
            ISOException.throwIt(ISO7816.SW_INS_NOT_SUPPORTED);
        }
        if (recordLength == 0) {
            ISOException.throwIt(ISO7816.SW_RECORD_NOT_FOUND);
        }

        short offset = 0;
        short length = recordLength;
        if (instruction != INS_READ_ALL) {
            short field = (short) (instruction - INS_READ_FIRST_FIELD);
            offset = fieldOffsets[field];
            length = fieldLengths[field];
        }
        Util.arrayCopyNonAtomic(record, offset, buffer, (short) 0, length);
        apdu.setOutgoingAndSend((short) 0, length);
    }
}
