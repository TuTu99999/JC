package releasepass.sample;

import android.app.Activity;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

/** Small real application used as the release artifact, not the ReleasePass client. */
public final class MainActivity extends Activity {
    private int accent;
    private boolean second;
    private SharedPreferences saved;
    private TextView counter;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        String version = "";
        try {
            PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0);
            version = info.versionName;
            second = info.versionCode == 2;
        } catch (Exception exception) { throw new IllegalStateException(exception); }
        accent = Color.parseColor(second ? "#17674B" : "#2456A6");
        saved = getSharedPreferences("sample-data", MODE_PRIVATE);
        getWindow().setStatusBarColor(Color.parseColor("#F3F5F7"));
        getWindow().setNavigationBarColor(Color.WHITE);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(Color.parseColor("#F3F5F7"));
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(24), dp(28), dp(24), dp(28));
        scroll.addView(page);
        setContentView(scroll);
        TextView eyebrow = text("RELEASEPASS  /  SAMPLE APP", 12, accent, true);
        page.addView(eyebrow);
        TextView title = text("Ứng dụng mẫu", 30, Color.parseColor("#15212E"), true);
        title.setPadding(0, dp(12), 0, dp(8));
        page.addView(title);
        page.addView(text("Mở ứng dụng để nhận biết phiên bản vừa được triển khai.", 15, Color.DKGRAY, false));

        LinearLayout hero = panel(page, accent);
        hero.addView(text(second ? "BẢN NÂNG CẤP" : "BẢN KHỞI ĐẦU", 12, Color.WHITE, true));
        TextView number = text(second ? "V2" : "V1", 56, Color.WHITE, true);
        hero.addView(number);
        hero.addView(text("Phiên bản " + version, 19, Color.WHITE, true));
        hero.addView(text(second ? "Giao diện xanh lá · thêm cộng nhanh +5" : "Giao diện xanh dương · bộ đếm và ghi chú", 14, Color.WHITE, false));
        if (getPackageName().endsWith(".preview"))
            hero.addView(text("BẢN XEM THỬ · dùng để kiểm tra giao diện", 12, Color.WHITE, true));

        LinearLayout counting = panel(page, Color.WHITE);
        counting.addView(text("Bộ đếm của bạn", 19, Color.parseColor("#15212E"), true));
        counter = text("", 40, accent, true);
        counter.setContentDescription("Giá trị bộ đếm");
        counting.addView(counter);
        refreshCounter();
        Button plus = button("Cộng 1", accent);
        plus.setOnClickListener(view -> add(1));
        counting.addView(plus);
        if (second) {
            Button fast = button("Cộng nhanh +5", accent);
            fast.setOnClickListener(view -> add(5));
            counting.addView(fast);
        }

        LinearLayout note = panel(page, Color.WHITE);
        note.addView(text("Ghi chú", 19, Color.parseColor("#15212E"), true));
        EditText input = new EditText(this);
        input.setSingleLine(false);
        input.setMinLines(2);
        input.setHint("Nhập một ghi chú để kiểm tra dữ liệu còn sau nâng cấp");
        input.setTextSize(16);
        input.setText(saved.getString("note", ""));
        input.setContentDescription("Nội dung ghi chú");
        note.addView(input);
        Button save = button("Lưu ghi chú", accent);
        save.setOnClickListener(view -> {
            saved.edit().putString("note", input.getText().toString()).apply();
            input.clearFocus();
            Toast.makeText(this, "Đã lưu ghi chú", Toast.LENGTH_SHORT).show();
        });
        note.addView(save);
        note.addView(text("Ghi chú và bộ đếm được giữ khi cập nhật hoặc quay lại phiên bản cũ. Gỡ cài đặt sẽ xóa dữ liệu ứng dụng.", 13, Color.DKGRAY, false));
        TextView footer = text("V1 xanh dương → V2 xanh lá → rollback về V1", 13, accent, true);
        footer.setPadding(0, dp(20), 0, 0);
        page.addView(footer);
    }

    private void add(long amount) {
        long value = saved.getLong("count", 0);
        saved.edit().putLong("count", value + amount).apply();
        refreshCounter();
    }
    private void refreshCounter() { counter.setText(Long.toString(saved.getLong("count", 0))); }
    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
    private TextView text(String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setLineSpacing(dp(3), 1);
        if (bold) view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return view;
    }
    private LinearLayout panel(LinearLayout page, int color) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(20), dp(20), dp(20));
        GradientDrawable background = new GradientDrawable();
        background.setColor(color);
        background.setCornerRadius(dp(20));
        box.setBackground(background);
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-1, -2);
        layout.topMargin = dp(20);
        page.addView(box, layout);
        return box;
    }
    private Button button(String label, int color) {
        Button button = new Button(this);
        button.setText(label);
        button.setTextSize(15);
        button.setTextColor(color);
        button.setAllCaps(false);
        button.setMinHeight(dp(48));
        return button;
    }
}
