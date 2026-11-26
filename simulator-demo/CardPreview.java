import com.licel.jcardsim.base.SimulatorRuntime;
import com.licel.jcardsim.smartcardio.CardSimulator;
import com.licel.jcardsim.utils.AIDUtil;
import javacard.framework.AID;
import javax.smartcardio.*;
import javax.swing.*;
import javax.swing.border.EmptyBorder;
import java.awt.*;
import java.nio.charset.StandardCharsets;
import java.time.LocalTime;
import java.time.format.DateTimeFormatter;
import java.util.Arrays;
import java.util.HexFormat;

/** Native viewer for an actual jCardSim runtime. No backend, AES or release signing yet. */
public class CardPreview extends JFrame {
    private static final String AID_HEX = "F052454C5041535301";
    private static final Color BG = new Color(14, 21, 34);
    private static final Color PANEL = new Color(23, 34, 51);
    private static final Color TEXT = new Color(230, 239, 249);
    private static final Color MUTED = new Color(158, 179, 202);
    private static final Color ACCENT = new Color(86, 226, 197);
    private CardSimulator simulator;
    private final AID aid = AIDUtil.create(AID_HEX);
    private final JLabel status = label("", 15, ACCENT);
    private final JLabel retries = label("", 14, MUTED);
    private final JPasswordField pin = new JPasswordField(12);
    private final JTextArea log = new JTextArea();
    private final JTextArea profile = new JTextArea("Hồ sơ được bảo vệ bằng PIN.\nXác thực rồi bấm Đọc hồ sơ.");
    private boolean verified;
    private final CardArt card = new CardArt();

    public CardPreview() {
        super("ReleasePass — Java Card Simulator Demo");
        setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
        setSize(1050, 790);
        setMinimumSize(new Dimension(980, 750));
        setLocationRelativeTo(null);
        JPanel root = new JPanel(new BorderLayout(20, 16));
        root.setBackground(BG);
        root.setBorder(new EmptyBorder(24, 28, 24, 28));
        setContentPane(root);

        JPanel header = column();
        header.add(label("RELEASEPASS  /  CARD LAB", 25, TEXT));
        header.add(Box.createVerticalStrut(7));
        header.add(label("Thẻ Java Card giả lập chạy ngay trên máy của bạn · jCardSim", 14, MUTED));
        root.add(header, BorderLayout.NORTH);

        JPanel main = new JPanel(new BorderLayout(20, 16));
        main.setOpaque(false);
        JPanel left = column();
        card.setPreferredSize(new Dimension(445, 250));
        card.setMaximumSize(new Dimension(1000, 250));
        left.add(card);
        left.add(Box.createVerticalStrut(14));
        left.add(status);
        left.add(Box.createVerticalStrut(6));
        left.add(retries);
        left.add(Box.createVerticalStrut(15));
        left.add(label("PIN demo công khai: 123456 · Tối đa 3 lần sai", 14, TEXT));
        left.add(Box.createVerticalStrut(8));
        JPanel entry = new JPanel(new FlowLayout(FlowLayout.LEFT, 0, 0));
        entry.setOpaque(false);
        pin.setFont(new Font("Segoe UI", Font.PLAIN, 20));
        pin.setPreferredSize(new Dimension(190, 38));
        entry.add(pin);
        entry.add(Box.createHorizontalStrut(10));
        entry.add(button("Xác thực PIN", this::verify));
        entry.setMaximumSize(new Dimension(1000, 44));
        left.add(entry);
        pin.addActionListener(e -> verify());
        left.add(Box.createVerticalStrut(12));
        JPanel actions = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        actions.setOpaque(false);
        actions.add(button("Đọc hồ sơ", this::readProfile));
        actions.add(button("Đăng xuất thẻ", () -> { send(0x21, null); clearProfile(); refresh(); }));
        actions.setMaximumSize(new Dimension(1000, 40));
        left.add(actions);
        left.add(Box.createVerticalStrut(10));
        JPanel controls = new JPanel(new FlowLayout(FlowLayout.LEFT, 8, 0));
        controls.setOpaque(false);
        controls.add(button("Reset thẻ", () -> {
            simulator.reset(); simulator.selectApplet(aid);
            append("RESET / SELECT — giữ số lần PIN còn lại"); clearProfile(); refresh();
        }));
        controls.add(button("Tạo thẻ demo mới", this::newCard));
        controls.setMaximumSize(new Dimension(1000, 40));
        left.add(controls);
        main.add(left, BorderLayout.CENTER);

        JPanel right = column();
        right.setPreferredSize(new Dimension(405, 470));
        right.add(label("HỒ SƠ TRÊN THẺ", 15, TEXT));
        right.add(Box.createVerticalStrut(10));
        styleArea(profile);
        profile.setLineWrap(true);
        profile.setWrapStyleWord(true);
        JScrollPane ps = new JScrollPane(profile);
        ps.setPreferredSize(new Dimension(405, 130));
        ps.setMaximumSize(new Dimension(1000, 140));
        right.add(ps);
        right.add(Box.createVerticalStrut(18));
        right.add(label("APDU ĐANG TRAO ĐỔI", 15, TEXT));
        right.add(Box.createVerticalStrut(10));
        styleArea(log);
        log.setFont(new Font("Consolas", Font.PLAIN, 12));
        right.add(new JScrollPane(log));
        main.add(right, BorderLayout.EAST);
        root.add(main, BorderLayout.CENTER);

        JTextArea note = new JTextArea("DEMO NHỎ: có applet + APDU + PIN thật trong jCardSim. Chưa có AES, đổi PIN, ký ECDSA, backend hoặc cài APK.\nDữ liệu chỉ sống trong phiên chạy; đóng cửa sổ sẽ mất. “Tạo thẻ demo mới” tạo thẻ khác, không mở khóa thẻ cũ.");
        note.setEditable(false);
        note.setBackground(BG); note.setForeground(MUTED);
        note.setFont(new Font("Segoe UI", Font.PLAIN, 13));
        note.setLineWrap(true); note.setWrapStyleWord(true);
        note.setBorder(new EmptyBorder(10, 0, 0, 0));
        root.add(note, BorderLayout.SOUTH);
        newCard();
    }

    private static JPanel column() {
        JPanel p = new JPanel(); p.setOpaque(false);
        p.setLayout(new BoxLayout(p, BoxLayout.Y_AXIS)); return p;
    }
    private static JLabel label(String text, int size, Color color) {
        JLabel l = new JLabel(text); l.setFont(new Font("Segoe UI", Font.PLAIN, size));
        l.setForeground(color); l.setAlignmentX(Component.LEFT_ALIGNMENT); return l;
    }
    private JButton button(String title, Runnable action) {
        JButton b = new JButton(title); b.setFont(new Font("Segoe UI", Font.PLAIN, 13));
        b.setFocusPainted(false); b.addActionListener(e -> {
            try { action.run(); }
            catch (Exception ex) { append("ERROR: " + ex); status.setText("Có lỗi — xem log APDU"); }
        }); return b;
    }
    private void styleArea(JTextArea area) {
        area.setEditable(false); area.setBackground(PANEL); area.setForeground(TEXT);
        area.setFont(new Font("Segoe UI", Font.PLAIN, 14));
        area.setBorder(new EmptyBorder(12, 12, 12, 12));
    }
    private void append(String text) {
        log.append(LocalTime.now().format(DateTimeFormatter.ofPattern("HH:mm:ss")) + "  " + text + "\n");
        log.setCaretPosition(log.getDocument().getLength());
    }
    private void clearProfile() { profile.setText("Hồ sơ được bảo vệ bằng PIN.\nXác thực rồi bấm Đọc hồ sơ."); }
    private void newCard() {
        simulator = new CardSimulator(new SimulatorRuntime());
        simulator.installApplet(aid, DemoApplet.class);
        boolean selected = simulator.selectApplet(aid);
        if (!selected) throw new IllegalStateException("SELECT applet thất bại");
        pin.setText(""); clearProfile();
        append("TẠO THẺ DEMO MỚI / jCardSim runtime");
        append("SELECT " + AID_HEX + " → 9000");
        refresh();
    }
    private ResponseAPDU send(int ins, byte[] data) {
        CommandAPDU command = data == null ? new CommandAPDU(0x80, ins, 0, 0)
                : new CommandAPDU(0x80, ins, 0, 0, data);
        ResponseAPDU response = simulator.transmitCommand(command);
        append(String.format("80 %02X 00 00%s → SW=%04X", ins,
                ins == 0x20 ? " [PIN đã che]" : "", response.getSW()));
        return response;
    }
    private void refresh() {
        ResponseAPDU info = send(0x10, null);
        if (info.getSW() != 0x9000 || info.getData().length != 2) throw new IllegalStateException("GET_INFO lỗi");
        int count = info.getData()[0] & 0xff;
        verified = info.getData()[1] == 1;
        status.setText(count == 0 ? "● THẺ BỊ KHÓA PIN" : verified ? "● ĐÃ XÁC THỰC" : "● ĐÃ KẾT NỐI · CHƯA XÁC THỰC");
        status.setForeground(count == 0 ? new Color(255, 136, 136) : ACCENT);
        retries.setText("Số lần PIN còn lại: " + count + " / 3   ·   AID: " + AID_HEX);
        card.repaint();
    }
    private void verify() {
        char[] chars = pin.getPassword();
        byte[] bytes = new byte[chars.length];
        boolean valid = chars.length >= 6 && chars.length <= 12;
        for (int i = 0; i < chars.length; i++) { valid &= chars[i] >= '0' && chars[i] <= '9'; bytes[i] = (byte)chars[i]; }
        Arrays.fill(chars, '\0'); pin.setText("");
        try {
            if (!valid) { append("PIN phải có 6–12 chữ số; chưa gửi lên thẻ."); return; }
            send(0x20, bytes); clearProfile(); refresh();
        } finally { Arrays.fill(bytes, (byte)0); }
    }
    private void readProfile() {
        ResponseAPDU r = send(0x30, null);
        if (r.getSW() == 0x9000) profile.setText(new String(r.getData(), StandardCharsets.US_ASCII));
        else profile.setText("Thẻ từ chối đọc hồ sơ.\nHãy xác thực PIN trước.\nSW=" + String.format("%04X", r.getSW()));
        refresh();
    }
    private class CardArt extends JPanel {
        CardArt() { setOpaque(false); setAlignmentX(Component.LEFT_ALIGNMENT); }
        protected void paintComponent(Graphics graphics) {
            super.paintComponent(graphics);
            Graphics2D g = (Graphics2D)graphics.create();
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            int w = getWidth() - 6, h = getHeight() - 6;
            g.setPaint(new GradientPaint(0, 0, new Color(29, 72, 86), w, h, new Color(24, 35, 67)));
            g.fillRoundRect(0, 0, w, h, 30, 30);
            g.setColor(new Color(81, 146, 154)); g.drawRoundRect(0, 0, w, h, 30, 30);
            g.setFont(new Font("Segoe UI", Font.BOLD, 25)); g.setColor(TEXT); g.drawString("ReleasePass", 28, 46);
            g.setFont(new Font("Segoe UI", Font.PLAIN, 12)); g.setColor(ACCENT); g.drawString("VIRTUAL JAVA CARD / DEMO", 28, 70);
            g.setColor(new Color(209, 183, 119)); g.fillRoundRect(29, 95, 60, 46, 9, 9);
            g.setColor(new Color(120, 105, 64));
            for (int i = 1; i < 3; i++) g.drawLine(29, 95 + i * 15, 89, 95 + i * 15);
            g.drawLine(49, 95, 49, 141); g.drawLine(69, 95, 69, 141);
            g.setFont(new Font("Consolas", Font.PLAIN, 20)); g.setColor(TEXT); g.drawString("RP · DEMO · 001", 28, 181);
            g.setFont(new Font("Segoe UI", Font.PLAIN, 13)); g.setColor(MUTED); g.drawString("DEMO APPROVER", 28, 215);
            g.setColor(ACCENT); g.drawString(verified ? "VERIFIED" : "PIN REQUIRED", Math.max(245, w - 125), 215);
            g.dispose();
        }
    }

    private static void selfTest() {
        CardSimulator s = new CardSimulator(new SimulatorRuntime());
        AID a = AIDUtil.create(AID_HEX); s.installApplet(a, DemoApplet.class);
        if (!s.selectApplet(a)) throw new AssertionError("select");
        expect(s, new CommandAPDU(0x80, 0x30, 0, 0), 0x6982);
        expect(s, new CommandAPDU(0x80, 0x20, 0, 0, "123456".getBytes(StandardCharsets.US_ASCII)), 0x9000);
        expect(s, new CommandAPDU(0x80, 0x30, 0, 0), 0x9000);
        s.reset(); s.selectApplet(a);
        expect(s, new CommandAPDU(0x80, 0x30, 0, 0), 0x6982);
        for (int remaining = 2; remaining >= 0; remaining--)
            expect(s, new CommandAPDU(0x80, 0x20, 0, 0, "000000".getBytes(StandardCharsets.US_ASCII)), 0x63C0 | remaining);
        s.reset(); s.selectApplet(a);
        expect(s, new CommandAPDU(0x80, 0x20, 0, 0, "123456".getBytes(StandardCharsets.US_ASCII)), 0x6983);
        System.out.println("PASS: SELECT, PIN protection, successful verify/read, reset logout, retry counter, blocked PIN after reset.");
    }
    private static void expect(CardSimulator s, CommandAPDU c, int sw) {
        ResponseAPDU r = s.transmitCommand(c);
        if (r.getSW() != sw) throw new AssertionError(String.format("Expected %04X, got %04X", sw, r.getSW()));
    }
    public static void main(String[] args) throws Exception {
        if (args.length == 1 && args[0].equals("--self-test")) { selfTest(); return; }
        UIManager.setLookAndFeel(UIManager.getSystemLookAndFeelClassName());
        SwingUtilities.invokeLater(() -> { new CardPreview().setVisible(true); });
    }
}
