package com.releasepass.demo;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.view.inputmethod.InputMethodManager;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.InputStream;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Small native demo application using Android views and the ReleasePass APIs. */
public final class MainActivity extends Activity {
    private final int ink = Color.rgb(26, 51, 42);
    private final int green = Color.rgb(34, 103, 74);
    private final int muted = Color.rgb(97, 116, 108);
    private final int background = Color.rgb(242, 246, 242);
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final ArrayList<Button> controls = new ArrayList<>();
    private DemoClient client;
    private LinearLayout root;
    private LinearLayout content;
    private int tab;
    private boolean busy;
    private String status = "Đang kiểm tra dịch vụ…";
    private boolean failed;

    interface Work { String run() throws Exception; }

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().setStatusBarColor(green);
        getWindow().setNavigationBarColor(background);
        try {
            client = DemoClient.load(this);
            render();
            perform("Kiểm tra Oracle và dịch vụ", () -> {
                client.health();
                return "Sẵn sàng. Oracle → PC/SC → bridge → Android.";
            });
        } catch (Exception error) {
            status = error.getMessage();
            failed = true;
            render();
        }
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    private GradientDrawable shape(int color) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(dp(14));
        return drawable;
    }

    private TextView text(LinearLayout parent, String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setTextIsSelectable(true);
        if (bold) view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(8);
        parent.addView(view, params);
        return view;
    }

    private LinearLayout panel(String title, String subtitle) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(17), dp(17), dp(17), dp(14));
        box.setBackground(shape(Color.WHITE));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(14);
        content.addView(box, params);
        text(box, title, 19, ink, true);
        if (!subtitle.isEmpty()) text(box, subtitle, 13, muted, false);
        return box;
    }

    private Button button(LinearLayout parent, String label, boolean enabled, Runnable action) {
        Button view = new Button(this);
        view.setText(label);
        view.setAllCaps(false);
        view.setTextSize(14);
        view.setTextColor(Color.WHITE);
        view.setBackground(shape(enabled && !busy ? green : Color.rgb(161, 178, 166)));
        view.setPadding(dp(12), dp(10), dp(12), dp(10));
        view.setMinHeight(dp(44));
        view.setEnabled(enabled && !busy);
        view.setContentDescription(label);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(7);
        parent.addView(view, params);
        controls.add(view);
        view.setOnClickListener(v -> action.run());
        return view;
    }

    private EditText field(LinearLayout parent, String label, String value, boolean secret) {
        text(parent, label, 12, muted, true);
        EditText input = new EditText(this);
        input.setText(value);
        input.setTextSize(15);
        input.setTextColor(ink);
        input.setSingleLine(true);
        input.setPadding(dp(10), dp(9), dp(10), dp(9));
        input.setBackground(shape(background));
        input.setHint(secret ? "6–12 chữ số" : label);
        input.setContentDescription(label);
        input.setSaveEnabled(false);
        if (secret) {
            input.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_VARIATION_PASSWORD);
            input.setAutofillHints(new String[0]);
            input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        }
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(47));
        params.bottomMargin = dp(10);
        parent.addView(input, params);
        return input;
    }

    private String takePin(EditText input) {
        String pin = input.getText().toString();
        input.setText("");
        ((InputMethodManager) getSystemService(INPUT_METHOD_SERVICE)).hideSoftInputFromWindow(input.getWindowToken(), 0);
        return pin;
    }

    private String date(long seconds) {
        if (seconds == 0) return "Chưa có";
        SimpleDateFormat format = new SimpleDateFormat("dd/MM/yyyy HH:mm", new Locale("vi", "VN"));
        format.setTimeZone(TimeZone.getTimeZone("Asia/Ho_Chi_Minh"));
        return format.format(new Date(seconds * 1000));
    }

    private String action(JSONObject request) {
        return request.optInt("action", 1) == 2 ? "ROLLBACK" : "RELEASE";
    }

    private boolean usableKey() {
        String key = client.registry.optString("key_status");
        return key.equals("VALID") || key.equals("EXPIRING");
    }

    private boolean issued() {
        return client.selectedApproval != null && client.selectedApproval.optBoolean("effective")
            && client.selectedApproval.optString("status").equals("ISSUED");
    }

    private void render() {
        controls.clear();
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(background);
        root.setPadding(dp(14), dp(14), dp(14), 0);
        setContentView(root);
        text(root, "ReleasePass", 28, ink, true);
        text(root, "ANDROID DEMO  ·  ORACLE JAVA CARD", 11, green, true);
        TextView notice = text(root, (busy ? "Đang xử lý · " : "") + status, 13, failed ? Color.rgb(161, 57, 35) : green, false);
        notice.setPadding(dp(11), dp(8), dp(11), dp(8));
        notice.setBackground(shape(failed ? Color.rgb(255, 235, 226) : Color.rgb(223, 239, 222)));
        if (client == null) {
            text(root, "Chạy trên laptop\nD:\\JavaCard\\.venv\\Scripts\\python.exe scripts/open_android.py", 15, muted, false);
            return;
        }
        LinearLayout tabs = new LinearLayout(this);
        String[] names = {"Trang chủ", "Thẻ/PIN", "Phát hành", "Lịch sử", "Admin"};
        for (int index = 0; index < names.length; index++) {
            final int selected = index;
            Button control = button(tabs, names[index], true, () -> { tab = selected; render(); });
            control.setTextColor(selected == tab ? Color.WHITE : green);
            control.setBackground(shape(selected == tab ? green : Color.WHITE));
            control.setTextSize(12);
            control.setPadding(dp(2), dp(5), dp(2), dp(5));
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, dp(48), 1);
            params.rightMargin = dp(3);
            control.setLayoutParams(params);
        }
        root.addView(tabs);
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(0, dp(14), 0, dp(22));
        scroll.addView(content);
        try {
            switch (tab) {
                case 0: overview(); break;
                case 1: cardScreen(); break;
                case 2: releases(); break;
                case 3: historyScreen(); break;
                default: adminScreen();
            }
        } catch (Exception error) {
            text(content, "Đọc lại dữ liệu để tiếp tục.", 15, muted, false);
        }
    }

    private void perform(String title, Work work) { perform(title, work, null); }

    private void perform(String title, Work work, Runnable after) {
        if (busy || client == null) return;
        busy = true;
        failed = false;
        status = title;
        for (Button control : controls) control.setEnabled(false);
        worker.submit(() -> {
            String result;
            boolean error = false;
            try { result = work.run(); }
            catch (Exception failure) { result = errorMessage(failure); error = true; }
            final String message = result;
            final boolean finalError = error;
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                busy = false;
                status = message;
                failed = finalError;
                render();
                if (!finalError && after != null) after.run();
            });
        });
    }

    private String errorMessage(Exception error) {
        if (error instanceof DemoClient.ApiError) {
            DemoClient.ApiError api = (DemoClient.ApiError) error;
            switch (api.code) {
                case "PIN_INVALID": return "PIN sai. Còn " + api.detail.optInt("retries") + " lượt thử.";
                case "PIN_REUSED": return "Chọn PIN khác PIN hiện tại và PIN của lần đổi gần nhất.";
                case "PIN_CHANGE_REQUIRED": return "PIN đã đến hạn đổi. Mở Thẻ & PIN để đổi PIN.";
                case "PIN_CHANGED_SYNC_REQUIRED": return "Thẻ đã đổi PIN. Kết nối lại và dùng PIN mới để đồng bộ.";
                case "CARD_BLOCKED": return "Thẻ đã khóa PIN. Cần Admin cấp lại.";
                case "CARD_KEY_EXPIRED": return "Khóa đến hạn. Xác thực PIN trong màn hình Thẻ & PIN để tự thay.";
                case "CARD_REVOKED": return "Thẻ đã bị thu hồi.";
                case "READER_BUSY": return "Đầu đọc đang được tab khác dùng. Ngắt thẻ ở tab đó trước.";
                case "CARD_AUTH_REQUIRED": return "Xác thực lại PIN trước khi đọc hoặc sửa dữ liệu.";
                case "AUTH_INVALID": return "Phiên demo hết hạn. Mở lại bằng scripts/open_android.py.";
                case "EMULATOR_BOOTING": return "Emulator đang khởi động. Đợi rồi chạy lại cùng job.";
                case "CARD_SIGNED_BACKEND_REJECTED": return "Thẻ đã ký. Backend từ chối hoặc mất phản hồi. Đọc và gửi lại biên nhận để đối soát.";
                case "VERSION_CONFLICT": return "Bản nền đã thay đổi. Đọc lại lịch sử và tạo yêu cầu mới.";
                case "STORAGE_FULL": return "Thẻ đầy 32 biên nhận. Cần cấp thẻ lab mới.";
                default: return api.code;
            }
        }
        if (error instanceof java.io.IOException) return "Mất kết nối. Kiểm tra backend/bridge và đường hầm ADB trên laptop. Đối soát cùng job nếu đã bắt đầu cài.";
        return error.getMessage() == null ? "Thao tác chưa thành công." : error.getMessage();
    }

    private void overview() throws Exception {
        LinearLayout card = panel("Thẻ người duyệt", client.connected ? "Đã kết nối Oracle qua PC/SC" : "Sẵn sàng kết nối đầu đọc Oracle");
        text(card, client.config.getString("reader"), 14, green, true);
        text(card, "Khóa v" + client.registry.optInt("key_version") + "  ·  " + client.registry.optString("key_status"), 16, ink, true);
        text(card, "Hạn khóa " + date(client.registry.optLong("key_expires_at")), 13, muted, false);
        text(card, "Hạn đổi PIN " + date(client.registry.optLong("pin_expires_at")), 13, muted, false);
        button(card, "Mở thẻ và xác thực PIN", true, () -> { tab = 1; render(); });
        LinearLayout release = panel("Một lượt duyệt, một lần cài", "Developer → Approver → Operator");
        text(release, "1. Chọn APK và gửi yêu cầu\n2. Xem bản mô tả, nhập PIN và ký\n3. Chuẩn bị rồi cài lên Emulator", 15, ink, false);
        button(release, "Bắt đầu phát hành", true, () -> { tab = 2; render(); });
        LinearLayout target = panel("Đích triển khai", client.config.getJSONObject("device").getString("serial"));
        text(target, client.config.getJSONObject("device").getString("name"), 15, ink, true);
        text(target, "Deployment hiện hành\n" + client.deviceHistory.optString("current_deployment_id", "Chưa có"), 12, muted, false);
        text(target, "App gọi bridge trên laptop. Applet Oracle thực hiện xác thực và ký.", 13, muted, false);
        button(target, "Kiểm tra dịch vụ và đọc lại", true, () -> perform("Kiểm tra kết nối", () -> { client.health(); return "Backend và bridge đang hoạt động."; }));
    }

    private void cardScreen() throws Exception {
        LinearLayout connection = panel("Kết nối thẻ Oracle", "Chủ thẻ Approver");
        text(connection, client.config.getString("card_id"), 12, muted, false);
        text(connection, client.connected ? (client.authenticated ? "Đã xác thực bằng thẻ" : "Đã kết nối, cần PIN") : "Chưa kết nối", 17, ink, true);
        if (client.connected) text(connection, "PIN còn " + client.info.optInt("retries", 3) + "/3 lượt · " + client.storage.optInt("receipt_count") + "/32 biên nhận", 14, muted, false);
        button(connection, client.connected ? "Ngắt thẻ" : "Kết nối thẻ Oracle", true, () -> perform("Kết nối đầu đọc", () -> {
            if (client.connected) { client.disconnect(); return "Đã ngắt thẻ."; }
            client.connect(); return "Đã SELECT applet ReleasePass qua Oracle PC/SC.";
        }));
        LinearLayout auth = panel("PIN và dữ liệu trên thẻ", client.registry.optBoolean("pin_change_required") ? "PIN đã đến hạn đổi" : "Dữ liệu được giải mã bên trong applet");
        EditText pin = field(auth, "PIN thẻ", "", true);
        button(auth, "Điền PIN demo", !client.demoPin.isEmpty(), () -> pin.setText(client.demoPin));
        button(auth, "Xác thực và đọc hồ sơ", client.connected, () -> {
            String entered = takePin(pin);
            perform("Xác thực trên thẻ Oracle", () -> { client.readProfile(entered); return "Đã xác thực, đọc hồ sơ và " + client.receipts.length() + " biên nhận từ thẻ."; });
        });
        LinearLayout profile = panel("Hồ sơ người duyệt", "Mã nhân viên " + client.profile.optString("employee_code", "Chưa đọc"));
        EditText name = field(profile, "Tên hiển thị", client.profile.optString("display_name"), false);
        EditText email = field(profile, "Email", client.profile.optString("email"), false);
        EditText department = field(profile, "Đơn vị", client.profile.optString("department"), false);
        button(profile, "Lưu hồ sơ và đồng bộ", client.authenticated, () -> {
            String n = name.getText().toString(), e = email.getText().toString(), d = department.getText().toString();
            perform("Cập nhật hồ sơ mã hóa", () -> { client.saveProfile(n, e, d); return "Đã lưu hồ sơ vào thẻ và đồng bộ backend."; });
        });
        LinearLayout change = panel("Đổi PIN", "Chu kỳ " + client.registry.optInt("pin_validity_days", 180) + " ngày · hạn " + date(client.registry.optLong("pin_expires_at")));
        EditText oldPin = field(change, "PIN cũ", "", true);
        EditText newPin = field(change, "PIN mới", "", true);
        EditText confirm = field(change, "Nhập lại PIN mới", "", true);
        button(change, "Đổi PIN và mã hóa lại dữ liệu", client.connected, () -> {
            String old = takePin(oldPin), next = takePin(newPin), repeated = takePin(confirm);
            if (!next.equals(repeated)) { status = "Hai ô PIN mới cần khớp nhau."; failed = true; render(); return; }
            perform("Đổi PIN trên thẻ", () -> { client.changePin(old, next); return "Đã đổi PIN. Kết nối lại và dùng PIN mới."; });
        });
        LinearLayout records = panel("Biên nhận trên thẻ", "Các quyết định đã ký được lưu mã hóa");
        for (int index = client.receipts.length() - 1; index >= 0; index--) {
            JSONObject receipt = client.receipts.getJSONObject(index);
            JSONObject descriptor = receipt.getJSONObject("descriptor");
            text(records, "#" + receipt.getString("sign_counter") + " · " + action(descriptor) + " · " + descriptor.getString("version_name"), 14, ink, true);
            text(records, descriptor.getString("apk_sha256"), 11, muted, false);
            final int position = receipt.getInt("index");
            button(records, "Gửi lại biên nhận " + position, client.authenticated, () -> perform("Khôi phục phản hồi ký", () -> { client.recoverReceipt(position); return "Backend đã nhận biên nhận đã ký."; }));
        }
    }

    private void releases() throws Exception {
        LinearLayout create = panel("1 · Tạo yêu cầu", "Developer");
        ArrayList<String> names = new ArrayList<>();
        for (int index = 0; index < client.artifacts.length(); index++) {
            JSONObject artifact = client.artifacts.getJSONObject(index);
            names.add("v" + artifact.getString("version_name") + " · " + artifact.getString("package_name"));
        }
        Spinner artifact = new Spinner(this);
        ArrayAdapter<String> options = new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, names);
        artifact.setAdapter(options);
        create.addView(artifact, new LinearLayout.LayoutParams(-1, dp(54)));
        EditText reason = field(create, "Lý do phát hành hoặc hủy", "Demo phát hành từ Android", false);
        button(create, "Tạo và gửi yêu cầu", !names.isEmpty(), () -> {
            String why = reason.getText().toString();
            int selected = artifact.getSelectedItemPosition();
            perform("Gửi yêu cầu bằng Developer", () -> { client.createRelease(client.artifacts.getJSONObject(selected).getString("id"), why); return "Yêu cầu đã PENDING_APPROVAL."; });
        });
        button(create, "Chọn APK để tải lên", true, () -> {
            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            intent.setType("application/vnd.android.package-archive");
            intent.addCategory(Intent.CATEGORY_OPENABLE);
            startActivityForResult(intent, 20);
        });
        button(create, "Chọn yêu cầu đã có", true, this::requestPicker);
        if (client.selectedRequest == null) return;
        JSONObject request = client.selectedRequest;
        LinearLayout selected = panel("Yêu cầu đang chọn", action(request) + " · " + request.getString("status"));
        text(selected, request.getString("id"), 12, muted, false);
        String requestStatus = request.getString("status");
        if (requestStatus.equals("DRAFT")) button(selected, "Gửi bản nháp", true, () -> transition("submit", reason));
        if (requestStatus.equals("PENDING_APPROVAL")) {
            button(selected, "Rút yêu cầu", true, () -> transition("withdraw", reason));
            button(selected, "Approver từ chối", true, () -> transition("reject", reason));
        }
        if (requestStatus.equals("APPROVED") && !issued()) button(selected, "Gửi lại để xin duyệt mới", true, () -> transition("resubmit", reason));
        boolean maySign = usableKey() && !client.registry.optBoolean("pin_change_required");
        LinearLayout sign = panel("2 · Ký bằng thẻ", "Approver");
        button(sign, "Lấy bản mô tả để ký", requestStatus.equals("PENDING_APPROVAL") && maySign,
            () -> perform("Lấy challenge từ backend", () -> { client.createChallenge(); return "Kiểm tra nội dung trước khi ký."; }, this::descriptorDialog));
        button(sign, "Tạo bản mô tả hủy duyệt", issued() && maySign, () -> {
            String why = reason.getText().toString();
            perform("Tạo quyết định hủy", () -> { client.createRevocation(why); return "Đã có bản mô tả hủy duyệt."; }, this::descriptorDialog);
        });
        if (client.challenge != null) {
            JSONObject descriptor = client.challenge.getJSONObject("descriptor");
            text(sign, (descriptor.optInt("action") == 3 ? "REVOKE_APPROVAL" : action(descriptor)) + " · v" + descriptor.getString("version_name"), 16, ink, true);
            text(sign, descriptor.getString("apk_sha256"), 11, muted, false);
            button(sign, "Xem lại bản mô tả", true, this::descriptorDialog);
        }
        EditText pin = field(sign, "PIN để ký quyết định", "", true);
        button(sign, "Điền PIN để ký", !client.demoPin.isEmpty(), () -> pin.setText(client.demoPin));
        button(sign, "Ký quyết định đang hiển thị", client.challenge != null && client.connected && maySign, () -> {
            String entered = takePin(pin);
            perform("Applet Oracle đang ký ECDSA", () -> { client.sign(entered); return "Thẻ đã ký, backend đã chấp nhận quyết định."; });
        });
        LinearLayout install = panel("3 · Cài trên Emulator", "Operator");
        if (client.selectedApproval != null) text(install, "Approval " + client.selectedApproval.optString("status") + " · counter " + client.selectedApproval.optString("sign_counter"), 14, ink, true);
        if (client.job != null) {
            text(install, "Job " + client.job.getString("status"), 17, green, true);
            text(install, client.job.getString("id"), 11, muted, false);
            text(install, client.job.optString("observed_hash", "Chưa có hash cài đặt"), 11, muted, false);
        }
        button(install, "Chuẩn bị cài", issued() && maySign, () -> perform("Operator chuẩn bị job", () -> { client.prepare(); return "Job PREPARED. Có thể chạy cài."; }));
        String jobStatus = client.job == null ? "" : client.job.optString("status");
        button(install, "Chạy cài hoặc đối soát job", jobStatus.equals("PREPARED") || jobStatus.equals("STARTED") || jobStatus.equals("UNKNOWN"),
            () -> perform("Runner đang kiểm tra và cài APK", () -> {
                String result = client.runJob().getString("status");
                return result.equals("SUCCEEDED") ? "Job SUCCEEDED. Hash APK đã cài khớp bản được ký." :
                    "Job " + result + ". Cần đối soát kết quả trước lần cài tiếp theo.";
            }));
    }

    private void transition(String action, EditText reason) {
        String why = reason.getText().toString();
        perform("Cập nhật yêu cầu", () -> { client.transition(action, why); return "Đã cập nhật trạng thái yêu cầu."; });
    }

    private void descriptorDialog() {
        if (client.challenge == null) return;
        try {
            ScrollView scroll = new ScrollView(this);
            TextView value = new TextView(this);
            value.setText(client.challenge.getJSONObject("descriptor").toString(2));
            value.setTextSize(12);
            value.setTextIsSelectable(true);
            value.setPadding(dp(18), dp(10), dp(18), dp(10));
            scroll.addView(value);
            new AlertDialog.Builder(this).setTitle("Bản mô tả sẽ được ký").setView(scroll).setPositiveButton("Đã xem", null).show();
        } catch (Exception error) { status = "Chưa đọc được descriptor."; render(); }
    }

    private void requestPicker() {
        JSONArray requests = client.history.optJSONArray("requests");
        if (requests == null || requests.length() == 0) { status = "Chưa có yêu cầu. Tạo một yêu cầu mới trước."; render(); return; }
        String[] labels = new String[requests.length()];
        for (int index = 0; index < requests.length(); index++) {
            JSONObject request = requests.optJSONObject(requests.length() - 1 - index);
            labels[index] = action(request) + " · " + request.optString("status") + " · " + request.optString("id").substring(0, 8);
        }
        new AlertDialog.Builder(this).setTitle("Chọn yêu cầu").setItems(labels, (dialog, position) -> perform("Đọc yêu cầu", () -> {
            client.selectRequest(requests.getJSONObject(requests.length() - 1 - position).getString("id"), true);
            return "Đã chọn yêu cầu.";
        })).show();
    }

    private void historyScreen() throws Exception {
        LinearLayout current = panel("Lịch sử triển khai", "Auditor · " + client.config.getJSONObject("device").getString("serial"));
        text(current, "Hiện hành\n" + client.deviceHistory.optString("current_deployment_id", "Chưa có"), 12, muted, false);
        button(current, "Đọc lại lịch sử", true, () -> perform("Đọc lịch sử từ backend", () -> { client.refresh(); return "Đã cập nhật lịch sử."; }));
        JSONArray jobs = client.deviceHistory.optJSONArray("deployments");
        if (jobs == null) return;
        for (int index = 0; index < Math.min(jobs.length(), 15); index++) {
            JSONObject job = jobs.getJSONObject(index);
            String id = job.getString("id");
            String currentId = client.deviceHistory.optString("current_deployment_id");
            JSONObject approval = approvalFor(job.getString("approval_id"));
            String version = approval == null ? job.optString("observed_version", "?") : approval.getJSONObject("descriptor").getString("version_name");
            LinearLayout row = panel("v" + version + " · " + job.getString("status") + (id.equals(currentId) ? " · hiện hành" : ""), id);
            text(row, job.optString("observed_hash", "Chưa có bằng chứng cài đặt"), 11, muted, false);
            if (job.getString("status").equals("SUCCEEDED") && !id.equals(currentId)) {
                button(row, "Tạo rollback về bản " + version, true, () -> perform("Developer tạo rollback", () -> { client.rollback(id, "Rollback từ Android demo"); tab = 2; return "Đã gửi yêu cầu rollback riêng. Cần chữ ký mới."; }));
            }
            if (job.getString("status").equals("PREPARED") || job.getString("status").equals("STARTED") || job.getString("status").equals("UNKNOWN")) {
                button(row, "Chọn job để đối soát", true, () -> perform("Chọn job", () -> { client.chooseJob(job); tab = 2; return "Đã chọn đúng deployment để xử lý tiếp."; }));
            }
        }
    }

    private JSONObject approvalFor(String id) {
        JSONArray approvals = client.history.optJSONArray("approvals");
        if (approvals == null) return null;
        for (int index = 0; index < approvals.length(); index++) if (approvals.optJSONObject(index).optString("id").equals(id)) return approvals.optJSONObject(index);
        return null;
    }

    private void adminScreen() throws Exception {
        LinearLayout policy = panel("Chu kỳ PIN và khóa ký", "Admin · cấu hình theo thẻ demo");
        EditText pinDays = field(policy, "Chu kỳ đổi PIN, ngày", String.valueOf(client.registry.optInt("pin_validity_days", 180)), false);
        pinDays.setInputType(InputType.TYPE_CLASS_NUMBER);
        button(policy, "Lưu chu kỳ đổi PIN", true, () -> {
            String value = pinDays.getText().toString();
            perform("Lưu chính sách PIN", () -> { client.savePolicy(true, Integer.parseInt(value)); return "Đã lưu chu kỳ đổi PIN."; });
        });
        EditText keyDays = field(policy, "Chu kỳ tự thay khóa, ngày", String.valueOf(client.registry.optInt("key_validity_days", 365)), false);
        keyDays.setInputType(InputType.TYPE_CLASS_NUMBER);
        button(policy, "Lưu chu kỳ thay khóa", true, () -> {
            String value = keyDays.getText().toString();
            perform("Lưu chính sách khóa", () -> { client.savePolicy(false, Integer.parseInt(value)); return "Đã lưu chu kỳ thay khóa."; });
        });
        text(policy, "Giảm chu kỳ có thể làm đến hạn sớm. Khóa được applet tự sinh sau PIN. Người dùng tự chọn PIN mới khi đến hạn.", 12, muted, false);
        LinearLayout audit = panel("Quản trị và bằng chứng", "Mỗi API kiểm tra quyền của vai trò tương ứng");
        button(audit, "Xem lịch sử public key", true, () -> perform("Đọc lịch sử khóa", () -> {
            JSONArray keys = (JSONArray) client.call("admin", "/cards/" + client.config.getString("card_id") + "/keys", "GET", null, false);
            return "Đã lưu " + keys.length() + " phiên bản public key trong lịch sử.";
        }));
        button(audit, "Hủy khẩn cấp approval đang chọn", issued(), () -> new AlertDialog.Builder(this)
            .setTitle("Hủy lượt duyệt đang chọn?").setMessage("Approval chưa dùng sẽ bị thu hồi và job PREPARED được hủy.")
            .setNegativeButton("Quay lại", null).setPositiveButton("Hủy approval", (dialog, which) -> perform("Admin hủy khẩn cấp", () -> { client.emergencyRevoke("Hủy khẩn cấp từ Android demo"); return "Approval đã bị hủy, audit đã ghi nhận."; })).show());
        button(audit, "Ngắt thẻ và đăng xuất demo", true, () -> perform("Đăng xuất các vai trò", () -> { client.logout(this); return "Đã đăng xuất. Mở lại scripts/open_android.py khi cần."; }, () -> { client = null; render(); }));
        text(audit, "Demo cấp sẵn năm tài khoản lab. Phiên hết hạn sau một giờ. PIN chỉ được giữ trong bộ nhớ app.", 12, muted, false);
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == 20 && resultCode == RESULT_OK && data != null && data.getData() != null) {
            Uri selected = data.getData();
            perform("Developer tải APK lên backend", () -> {
                try (InputStream input = getContentResolver().openInputStream(selected)) { client.upload(input); }
                return "Backend đã kiểm tra chữ ký APK, hash và chính sách gói.";
            });
        }
    }

    @Override protected void onDestroy() {
        if (isFinishing() && client != null && client.connected) {
            DemoClient closingClient = client;
            worker.submit(() -> {
                try { closingClient.disconnect(); } catch (Exception ignored) { }
            });
        }
        worker.shutdown();
        super.onDestroy();
    }
}
