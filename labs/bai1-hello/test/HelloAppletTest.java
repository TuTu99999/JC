import com.licel.jcardsim.smartcardio.CardSimulator;
import com.licel.jcardsim.utils.AIDUtil;
import javax.smartcardio.CommandAPDU;
import javax.smartcardio.ResponseAPDU;

public final class HelloAppletTest {
    private static int passed;

    private static void expect(CardSimulator card, String command, String expected) {
        byte[] bytes = new byte[command.length() / 2];
        for (int index = 0; index < bytes.length; index++) {
            bytes[index] = (byte) Integer.parseInt(command.substring(index * 2, index * 2 + 2), 16);
        }
        ResponseAPDU response = card.transmitCommand(new CommandAPDU(bytes));
        StringBuilder actual = new StringBuilder();
        for (byte value : response.getBytes()) {
            actual.append(String.format("%02X", value & 0xFF));
        }
        if (!expected.equals(actual.toString())) {
            throw new AssertionError(command + " expected " + expected + " received " + actual);
        }
        passed++;
        System.out.println("PASS " + command + " -> " + actual);
    }

    public static void main(String[] args) {
        CardSimulator card = new CardSimulator();
        card.installApplet(AIDUtil.create("F04C41420101"), lab.hello.HelloApplet.class);
        expect(card, "00A4040006F04C41420101", "9000");
        expect(card, "8000000005", "48656C6C6F9000");
        expect(card, "8000000000", "48656C6C6F9000");
        expect(card, "0000000005", "6E00");
        expect(card, "8001000005", "6D00");
        expect(card, "8000010005", "6A86");
        expect(card, "8000000105", "6A86");
        card.reset();
        expect(card, "00A4040006F04C41420101", "9000");
        expect(card, "8000000005", "48656C6C6F9000");
        System.out.println("Passed " + passed + "/9 APDU checks.");
    }
}
