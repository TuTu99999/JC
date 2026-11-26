# Bài 1 — Hello

Tạo applet trả về chuỗi `Hello` khi nhận lệnh APDU.

## Chạy trên JCIDE

1. Mở `D:\JavaCard\labs\bai1-hello\Hello.jcsln` trong JCIDE.
2. Chọn **Build → Build All Packages** hoặc nhấn **F7**.
3. Chọn **Debug → Run** hoặc nhấn **Ctrl+F8**.
4. Trong cửa sổ APDU, chọn chế độ **Binary** và gửi lần lượt hai lệnh dưới đây. Chỉ nhập chuỗi hex vào ô Binary.

Chọn applet có AID `F0 4C 41 42 01 01`.

```text
00 A4 04 00 06 F0 4C 41 42 01 01
```

Kết quả mong đợi là `90 00`.

Gọi chức năng Hello.

```text
80 00 00 00 05
```

Kết quả mong đợi là `48 65 6C 6C 6F 90 00`.

`48 65 6C 6C 6F` là chuỗi ASCII `Hello`. Hai byte cuối `90 00` báo xử lý thành công.

Nếu nhập theo các ô riêng, dùng CLA = `80`, INS = `00`, P1 = `00`, P2 = `00`, LE = `05`. Để trống LC và Data.

## Giải thích khi demo

- `install()` tạo và đăng ký applet lên thẻ giả lập.
- `process()` nhận lệnh APDU. Lệnh SELECT được xử lý trước.
- CLA `80` và INS `00` xác định lệnh Hello của bài này.
- P1 và P2 bằng `00`. Le bằng `05` yêu cầu nhận 5 byte.
- Applet chép 5 byte của `Hello` vào bộ đệm và gửi về máy tính.
- Thẻ trao đổi dữ liệu qua APDU. Nội dung Hello xuất hiện trong phần phản hồi của công cụ gửi lệnh.

## Nếu hiện Not connect yet hoặc thiếu package trong cấu hình

Nếu cả Launch và Connect trong SCP đều mờ, quay lại cửa sổ JCIDE chính để kiểm tra hộp thoại cấu hình đang chờ phía sau.

Khi hiện `You haven't added any package in Configurations`, chọn **OK**. Trong cửa sổ **Run or Debug Configuration**, bấm **Add package**, nhấp đúp **Hello:[lab.hello]**, rồi bấm **Install applet** và nhấp đúp **HelloApplet**. Danh sách phải có package và applet bên dưới. Bấm **Run** và chờ nạp xong, sau đó gửi lại hai APDU ở trên.

Đã kiểm tra trực tiếp trên JCIDE ngày 17/11/2026. Lệnh SELECT trả `90 00`, lệnh Hello trả `48 65 6C 6C 6F 90 00`.

## Kiểm tra lỗi

| APDU | Kết quả |
| --- | --- |
| `00 00 00 00 05` | `6E 00`, sai CLA |
| `80 01 00 00 05` | `6D 00`, sai INS |
| `80 00 01 00 05` | `6A 86`, sai P1 |
| `80 00 00 01 05` | `6A 86`, sai P2 |

## Build và kiểm tra tự động

Chạy trong PowerShell.

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\labs\bai1-hello\build.py'
```

Script dùng bộ biên dịch và converter của JCIDE để tạo CAP, sau đó kiểm tra 9 trường hợp APDU bằng jCardSim. Kết quả được lưu tại `test-results.txt`. CAP nằm tại `bin\Debug\lab\hello\javacard\hello.cap`.
