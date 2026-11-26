import com.licel.jcardsim.smartcardio.CardSimulator;
import com.licel.jcardsim.utils.AIDUtil;
import javax.smartcardio.CommandAPDU;
import javax.smartcardio.ResponseAPDU;

public final class CalculatorAppletTest {
    private static int passed;

    private static void expect(CardSimulator card, String command, String expected) {
        byte[] bytes = new byte[command.length() / 2];
        for (int index = 0; index < bytes.length; index++) {
            bytes[index] = (byte) Integer.parseInt(
                    command.substring(index * 2, index * 2 + 2), 16);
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
        card.installApplet(AIDUtil.create("F04C41420301"), lab.calculator.CalculatorApplet.class);
        expect(card, "00A4040006F04C41420301", "9000");
        String[][] cases = {
            // 12 + 5, 12 - 5, 12 * 5, 12 / 5.
            {"8001000004000C000504", "000000119000"},
            {"8002000004000C000504", "000000079000"},
            {"8003000004000C000504", "0000003C9000"},
            {"8004000004000C000504", "000000029000"},
            // Ket qua am va phep tinh voi so am.
            {"80020000040005000C04", "FFFFFFF99000"},
            {"8001000004FFFD000504", "000000029000"},
            {"8003000004FFFD000404", "FFFFFFF49000"},
            {"8003000004FFFDFFFC04", "0000000C9000"},
            {"8004000004FFF9000204", "FFFFFFFD9000"},
            {"80040000040007FFFE04", "FFFFFFFD9000"},
            {"8004000004FFF9FFFE04", "000000039000"},
            // So 0 va Le = 00.
            {"80010000040000000004", "000000009000"},
            {"800300000400007FFF04", "000000009000"},
            {"80040000040000000504", "000000009000"},
            {"8001000004000C000500", "000000119000"},
            // Gia tri bien short, ket qua duoc giu bang int.
            {"80010000047FFF7FFF04", "0000FFFE9000"},
            {"80010000048000800004", "FFFF00009000"},
            {"80020000047FFF800004", "0000FFFF9000"},
            {"800200000480007FFF04", "FFFF00019000"},
            {"80030000047FFF7FFF04", "3FFF00019000"},
            {"80030000048000800004", "400000009000"},
            {"80040000048000FFFF04", "000080009000"},
            // Chia cho 0, sai header va sai do dai Data.
            {"8004000004000C000004", "6A80"},
            {"0001000004000C000504", "6E00"},
            {"8005000004000C000504", "6D00"},
            {"8080000004000C000504", "6D00"},
            {"8001010004000C000504", "6A86"},
            {"8001000104000C000504", "6A86"},
            {"8001000003000C0004", "6700"},
            {"8001000005000C00050004", "6700"},
            {"8001000004", "6700"},
            // Van tinh duoc sau cac lenh loi.
            {"8001000004000C000504", "000000119000"}
        };
        for (String[] testCase : cases) {
            expect(card, testCase[0], testCase[1]);
        }
        card.reset();
        expect(card, "00A4040006F04C41420301", "9000");
        expect(card, "8003000004000C000504", "0000003C9000");
        System.out.println("Passed " + passed + "/" + (cases.length + 3) + " APDU checks.");
    }
}
