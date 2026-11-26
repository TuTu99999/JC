import com.licel.jcardsim.smartcardio.CardSimulator;
import com.licel.jcardsim.utils.AIDUtil;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import javax.smartcardio.CommandAPDU;
import javax.smartcardio.ResponseAPDU;

public final class StudentRecordAppletTest {
    private static int passed;
    private static final String DEMO = "CT070159|Pham Khac Tu|01/04/2004|Hai Phong";

    private static String hex(byte[] bytes) {
        StringBuilder result = new StringBuilder();
        for (byte value : bytes) {
            result.append(String.format("%02X", value & 0xFF));
        }
        return result.toString();
    }

    private static void check(CardSimulator card, CommandAPDU command,
            int expectedStatus, String expectedText) {
        ResponseAPDU response = card.transmitCommand(command);
        if (response.getSW() != expectedStatus || !Arrays.equals(response.getData(),
                expectedText.getBytes(StandardCharsets.UTF_8))) {
            throw new AssertionError(hex(command.getBytes()) + " returned "
                    + hex(response.getBytes()) + ", expected " + expectedStatus + " / " + expectedText);
        }
        passed++;
        System.out.println("PASS " + hex(command.getBytes()) + " -> " + hex(response.getBytes()));
    }

    private static void select(CardSimulator card) {
        check(card, new CommandAPDU(0x00, 0xA4, 0x04, 0x00,
                new byte[] {(byte) 0xF0, 0x4C, 0x41, 0x42, 0x05, 0x01}), 0x9000, "");
    }

    private static void write(CardSimulator card, String text, int expectedStatus) {
        check(card, new CommandAPDU(0x80, 0x10, 0, 0,
                text.getBytes(StandardCharsets.UTF_8)), expectedStatus, "");
    }

    private static void read(CardSimulator card, int instruction,
            int expectedStatus, String expectedText) {
        check(card, new CommandAPDU(0x80, instruction, 0, 0, 256), expectedStatus, expectedText);
    }

    private static void checkRecord(CardSimulator card, String text) {
        String[] fields = text.split("\\|", -1);
        for (int field = 0; field < fields.length; field++) {
            read(card, field + 1, 0x9000, fields[field]);
        }
        read(card, 5, 0x9000, text);
    }

    public static void main(String[] args) {
        CardSimulator card = new CardSimulator();
        card.installApplet(AIDUtil.create("F04C41420501"), lab.studentrecord.StudentRecordApplet.class);
        select(card);
        for (int instruction = 1; instruction <= 5; instruction++) {
            read(card, instruction, 0x6A83, "");
        }
        write(card, DEMO, 0x9000);
        checkRecord(card, DEMO);

        String shorter = "CT070159|Tu|01/04/2004|HP";
        write(card, shorter, 0x9000);
        checkRecord(card, shorter);
        String vietnamese = "CT070159|Phạm Khắc Tú|01/04/2004|Hải Phòng";
        write(card, vietnamese, 0x9000);
        checkRecord(card, vietnamese);

        String[] invalidRecords = {
            "CT070159|Pham Khac Tu|01/04/2004",
            DEMO + "|Extra",
            "|Pham Khac Tu|01/04/2004|Hai Phong",
            "CT070159||01/04/2004|Hai Phong",
            "CT070159|Pham Khac Tu||Hai Phong",
            "CT070159|Pham Khac Tu|01/04/2004|",
            "CT070159/Pham Khac Tu/01/04/2004/Hai Phong"
        };
        for (String text : invalidRecords) {
            write(card, text, 0x6A80);
            read(card, 5, 0x9000, vietnamese);
        }
        write(card, "", 0x6700);
        write(card, "A".repeat(193), 0x6700);
        read(card, 5, 0x9000, vietnamese);

        check(card, new CommandAPDU(0x00, 0x10, 0, 0,
                DEMO.getBytes(StandardCharsets.UTF_8)), 0x6E00, "");
        check(card, new CommandAPDU(0x80, 0x10, 1, 0,
                DEMO.getBytes(StandardCharsets.UTF_8)), 0x6A86, "");
        check(card, new CommandAPDU(0x80, 0x10, 0, 1,
                DEMO.getBytes(StandardCharsets.UTF_8)), 0x6A86, "");
        read(card, 0, 0x6D00, "");
        read(card, 6, 0x6D00, "");
        read(card, 0x80, 0x6D00, "");
        checkRecord(card, vietnamese);

        // Tong do dai 192 byte, sau do thay bang chuoi ngan hon.
        String largest = "CT070159|" + "A".repeat(64) + "|01/04/2004|" + "H".repeat(107);
        write(card, largest, 0x9000);
        checkRecord(card, largest);
        write(card, DEMO, 0x9000);
        checkRecord(card, DEMO);

        card.reset();
        select(card);
        checkRecord(card, DEMO);
        check(card, new CommandAPDU(0x80, 1, 0, 0, 8), 0x9000, "CT070159");
        check(card, new CommandAPDU(0x80, 2, 0, 0, 12), 0x9000, "Pham Khac Tu");
        check(card, new CommandAPDU(0x80, 3, 0, 0, 10), 0x9000, "01/04/2004");
        check(card, new CommandAPDU(0x80, 4, 0, 0, 9), 0x9000, "Hai Phong");
        check(card, new CommandAPDU(0x80, 5, 0, 0, 42), 0x9000, DEMO);
        System.out.println("Passed " + passed + " APDU checks.");
    }
}
