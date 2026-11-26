import com.licel.jcardsim.smartcardio.CardSimulator;
import com.licel.jcardsim.utils.AIDUtil;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import javax.smartcardio.CommandAPDU;
import javax.smartcardio.ResponseAPDU;

public final class InputInfoAppletTest {
    private static int passed;

    private static String hex(byte[] bytes) {
        StringBuilder value = new StringBuilder();
        for (byte item : bytes) {
            value.append(String.format("%02X", item & 0xFF));
        }
        return value.toString();
    }

    private static void check(CardSimulator card, CommandAPDU command,
            int status, String expectedText) {
        ResponseAPDU response = card.transmitCommand(command);
        if (response.getSW() != status || !Arrays.equals(response.getData(),
                expectedText.getBytes(StandardCharsets.UTF_8))) {
            throw new AssertionError(hex(command.getBytes()) + " returned "
                    + hex(response.getBytes()) + ", expected " + status + " / " + expectedText);
        }
        passed++;
        System.out.println("PASS " + hex(command.getBytes()) + " -> " + hex(response.getBytes()));
    }

    private static void select(CardSimulator card) {
        check(card, new CommandAPDU(0x00, 0xA4, 0x04, 0x00,
                new byte[] {(byte) 0xF0, 0x4C, 0x41, 0x42, 0x04, 0x01}), 0x9000, "");
    }

    private static void write(CardSimulator card, int instruction, String text, int status) {
        check(card, new CommandAPDU(0x80, instruction, 0, 0,
                text.getBytes(StandardCharsets.UTF_8)), status, "");
    }

    private static void read(CardSimulator card, int instruction, int status, String text) {
        check(card, new CommandAPDU(0x80, instruction, 0, 0, 256), status, text);
    }

    public static void main(String[] args) {
        CardSimulator card = new CardSimulator();
        card.installApplet(AIDUtil.create("F04C41420401"), lab.inputinfo.InputInfoApplet.class);
        select(card);
        read(card, 1, 0x6A83, "");
        read(card, 2, 0x6A83, "");
        read(card, 3, 0x6A83, "");

        write(card, 0x10, "Pham Khac Tu", 0x9000);
        read(card, 1, 0x9000, "Pham Khac Tu");
        read(card, 2, 0x6A83, "");
        read(card, 3, 0x6A83, "");
        write(card, 0x11, "01/04/2004", 0x9000);
        read(card, 2, 0x9000, "01/04/2004");
        read(card, 3, 0x9000, "Pham Khac Tu | 01/04/2004");

        // Ghi ten ngan hon, dai hon va UTF-8, ngay sinh van duoc giu lai.
        write(card, 0x10, "Tu", 0x9000);
        read(card, 1, 0x9000, "Tu");
        read(card, 3, 0x9000, "Tu | 01/04/2004");
        write(card, 0x10, "Phạm Khắc Tú", 0x9000);
        read(card, 1, 0x9000, "Phạm Khắc Tú");
        read(card, 3, 0x9000, "Phạm Khắc Tú | 01/04/2004");

        // Ghi loi khong thay doi gia tri da luu.
        write(card, 0x10, "", 0x6700);
        write(card, 0x10, "A".repeat(65), 0x6700);
        write(card, 0x11, "", 0x6700);
        write(card, 0x11, "1".repeat(33), 0x6700);
        read(card, 3, 0x9000, "Phạm Khắc Tú | 01/04/2004");

        check(card, new CommandAPDU(0x00, 0x10, 0, 0, new byte[] {65}), 0x6E00, "");
        check(card, new CommandAPDU(0x80, 0x10, 1, 0, new byte[] {65}), 0x6A86, "");
        check(card, new CommandAPDU(0x80, 0x11, 0, 1, new byte[] {65}), 0x6A86, "");
        read(card, 0x7F, 0x6D00, "");
        read(card, 3, 0x9000, "Phạm Khắc Tú | 01/04/2004");

        // Do dai toi da va cap nhat ve chuoi ngan.
        write(card, 0x10, "A".repeat(64), 0x9000);
        write(card, 0x11, "1".repeat(32), 0x9000);
        read(card, 3, 0x9000, "A".repeat(64) + " | " + "1".repeat(32));
        write(card, 0x10, "Pham Khac Tu", 0x9000);
        write(card, 0x11, "01/04/2004", 0x9000);

        card.reset();
        select(card);
        read(card, 1, 0x9000, "Pham Khac Tu");
        read(card, 2, 0x9000, "01/04/2004");
        read(card, 3, 0x9000, "Pham Khac Tu | 01/04/2004");
        check(card, new CommandAPDU(0x80, 1, 0, 0, 12), 0x9000, "Pham Khac Tu");
        check(card, new CommandAPDU(0x80, 2, 0, 0, 10), 0x9000, "01/04/2004");
        check(card, new CommandAPDU(0x80, 3, 0, 0, 25), 0x9000, "Pham Khac Tu | 01/04/2004");
        System.out.println("Passed " + passed + " APDU checks.");
    }
}
