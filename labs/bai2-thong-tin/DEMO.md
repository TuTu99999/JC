# Bài 2 — Applet có 3 chức năng với dữ liệu cố định

Applet lưu sẵn họ tên và ngày sinh. Ba lệnh APDU cho phép đọc họ tên, đọc ngày sinh và đọc cả hai.

Dữ liệu mẫu là họ tên `Pham Khac Tu`, ngày sinh `01/04/2004`. Họ tên dùng ASCII không dấu để dễ đối chiếu từng byte hex trong JCIDE. Có thể thay hai mảng `FULL_NAME` và `BIRTH_DATE` trong `src\lab\studentinfo\StudentInfoApplet.java`, sau đó build và chạy lại. Nếu thay nội dung, cần cập nhật Le theo số byte của dữ liệu, hoặc dùng Le `00` cho tối đa 256 byte.

## Mở và chạy trong JCIDE

1. Đóng cửa sổ APDU của bài trước nếu đang mở.
2. Trong JCIDE, nhấn **Ctrl + O**, mở `D:\JavaCard\labs\bai2-thong-tin\StudentInfo.jcsln`. Nếu hỏi lưu bài trước, chọn theo thay đổi bạn đang làm.
3. Nhấn **F7**, đợi `conversion completed with 0 errors and 0 warnings`.
4. Nhấn **Ctrl + F8** để Run. Cửa sổ APDU có tên **solution:StudentInfo**.
5. Đợi nạp applet xong và hiện `Connect successful`. Chọn tab **Apdu**, chọn ô tròn **Binary**.

Project có sẵn cấu hình nạp package `lab.studentinfo` và `StudentInfoApplet`.

Nếu JCIDE báo chưa thêm package, chọn **OK**, bấm **Add package** và nhấp đúp **StudentInfo:[lab.studentinfo]**. Tiếp theo bấm **Install applet**, nhấp đúp **StudentInfoApplet**, rồi bấm **Run**.

## Gửi lệnh để demo

Nhập từng lệnh vào ô Binary rồi bấm **Send**. Thay nội dung ô này cho mỗi lệnh tiếp theo.

### Chọn applet

```text
00 A4 04 00 06 F0 4C 41 42 02 01
```

Kết quả mong đợi là `90 00`. AID của applet là `F0 4C 41 42 02 01`.

### Chức năng 1 — Đọc họ tên

```text
80 01 00 00 0C
```

Kết quả mong đợi là chuỗi `Pham Khac Tu`, gồm 12 byte. `0C` là số 12 ở hệ hex.

```text
50 68 61 6D 20 4B 68 61 63 20 54 75 90 00
```

### Chức năng 2 — Đọc ngày sinh

```text
80 02 00 00 0A
```

Kết quả mong đợi là chuỗi `01/04/2004`, gồm 10 byte. `0A` là số 10 ở hệ hex.

```text
30 31 2F 30 34 2F 32 30 30 34 90 00
```

### Chức năng 3 — Đọc họ tên và ngày sinh

```text
80 03 00 00 19
```

Kết quả mong đợi là chuỗi `Pham Khac Tu | 01/04/2004`, gồm 25 byte. `19` là số 25 ở hệ hex.

```text
50 68 61 6D 20 4B 68 61 63 20 54 75 20 7C 20 30 31 2F 30 34 2F 32 30 30 34 90 00
```

JCIDE hiển thị byte ở dạng hex. `20` là dấu cách, `2F` là dấu `/`, `7C` là dấu `|`. Hai byte trạng thái `90 00` báo thành công.

## Cách giải thích code

- `install()` tạo applet, constructor gán dữ liệu sẵn và gọi `register()`.
- `selectingApplet()` xử lý trường hợp applet đang được chọn.
- CLA `80` xác định nhóm lệnh của bài này.
- INS `01`, `02`, `03` chọn một trong ba chức năng bằng `switch`.
- P1 và P2 bằng `00`.
- `Util.arrayCopyNonAtomic()` chép dữ liệu vào bộ đệm APDU.
- `setOutgoingAndSend()` gửi dữ liệu từ thẻ về máy tính.
- Các lệnh đọc giữ nguyên dữ liệu mẫu trên thẻ.

## Kiểm tra tự động

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\labs\bai2-thong-tin\build.py'
```

Script tạo CAP bằng bộ công cụ JCIDE và kiểm tra APDU bằng jCardSim. Kết quả nằm trong `test-results.txt`, gồm ba chức năng, Le `00`, sai CLA/INS/P1/P2, đọc lại sau lỗi và sau reset/chọn lại applet.

CAP nằm tại `bin\Debug\lab\studentinfo\javacard\studentinfo.cap`.
