import com.licel.jcardsim.smartcardio.CardSimulator;
import com.licel.jcardsim.utils.AIDUtil;
import java.nio.charset.StandardCharsets;
import javax.smartcardio.CommandAPDU;
import javax.smartcardio.ResponseAPDU;

public final class StudentInfoAppletTest {
    private static int passed;

    private static void expect(CardSimulator card, String command,
            int expectedStatus, String expectedText) {
        byte[] bytes = new byte[command.length() / 2];
        for (int index = 0; index < bytes.length; index++) {
            bytes[index] = (byte) Integer.parseInt(
                    command.substring(index * 2, index * 2 + 2), 16);
        }
        ResponseAPDU response = card.transmitCommand(new CommandAPDU(bytes));
        String actualText = new String(response.getData(), StandardCharsets.US_ASCII);
        if (response.getSW() != expectedStatus || !actualText.equals(expectedText)) {
            throw new AssertionError(command + " returned status "
                    + Integer.toHexString(response.getSW()) + " and text " + actualText);
        }
        StringBuilder hex = new StringBuilder();
        for (byte value : response.getBytes()) {
            hex.append(String.format("%02X ", value & 0xFF));
        }
        passed++;
        System.out.println("PASS " + command + " -> " + hex.toString().trim()
                + " [" + actualText + "]");
    }

    private static void checkThreeFunctions(CardSimulator card) {
        expect(card, "800100000C", 0x9000, "Pham Khac Tu");
        expect(card, "800200000A", 0x9000, "01/04/2004");
        expect(card, "8003000019", 0x9000, "Pham Khac Tu | 01/04/2004");
    }

    public static void main(String[] args) {
        CardSimulator card = new CardSimulator();
        card.installApplet(AIDUtil.create("F04C41420201"), lab.studentinfo.StudentInfoApplet.class);
        expect(card, "00A4040006F04C41420201", 0x9000, "");
        checkThreeFunctions(card);
        expect(card, "8001000000", 0x9000, "Pham Khac Tu");
        expect(card, "8002000000", 0x9000, "01/04/2004");
        expect(card, "8003000000", 0x9000, "Pham Khac Tu | 01/04/2004");
        expect(card, "000100000C", 0x6E00, "");
        expect(card, "8004000000", 0x6D00, "");
        expect(card, "800101000C", 0x6A86, "");
        expect(card, "800100010C", 0x6A86, "");
        checkThreeFunctions(card);
        card.reset();
        expect(card, "00A4040006F04C41420201", 0x9000, "");
        checkThreeFunctions(card);
        System.out.println("Passed " + passed + "/18 APDU checks.");
    }
}
