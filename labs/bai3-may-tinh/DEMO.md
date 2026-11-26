# Bài 3 — Máy tính bỏ túi

Applet nhận hai số qua APDU, thực hiện cộng, trừ, nhân hoặc chia và trả kết quả.

Quy ước của bài này dùng hai số nguyên có dấu, mỗi số từ -32768 đến 32767. Mỗi số đầu vào chiếm 2 byte, byte cao trước. Kết quả là số nguyên có dấu 4 byte, byte cao trước, đủ chứa mọi kết quả cộng, trừ và nhân trong miền đầu vào này. Phép chia lấy phần nguyên, bỏ phần lẻ về phía 0. Ví dụ `7 / 2 = 3`, `-7 / 2 = -3`.

## Chạy từ đầu trong JCIDE

1. Đóng cửa sổ APDU của bài trước.
2. Trong JCIDE, nhấn **Ctrl + O**, mở `D:\JavaCard\labs\bai3-may-tinh\Calculator.jcsln`.
3. Nhấn **F7**, đợi dòng `conversion completed with 0 errors and 1 warnings`.
4. Nhấn **Ctrl + F8** để Run. Cửa sổ có tên **solution:Calculator**.
5. Đợi nạp applet xong và hiện `Connect successful`. Chọn **Apdu**, chọn ô tròn **Binary**.

Project có sẵn cấu hình nạp package `lab.calculator` và `CalculatorApplet`, đã bật hỗ trợ `int` của converter.

Cảnh báo `This package requires int support` thông báo applet sử dụng số nguyên 32 bit để chứa kết quả phép nhân. Project đã bật tùy chọn này. Khi chọn môi trường thẻ để chạy, dùng môi trường có hỗ trợ `int`.

Nếu hiện thông báo chưa thêm package, chọn **OK**, bấm **Add package** và nhấp đúp **Calculator:[lab.calculator]**. Bấm **Install applet**, nhấp đúp **CalculatorApplet**, sau đó bấm **Run**.

## Chọn applet

Nhập lệnh này vào ô Binary rồi bấm **Send**.

```text
00 A4 04 00 06 F0 4C 41 42 03 01
```

Kết quả mong đợi là `90 00`. AID của applet là `F0 4C 41 42 03 01`.

## Demo bốn phép tính

Lần lượt thay nội dung ô Binary bằng từng lệnh, rồi bấm **Send**.

| Phép tính | Lệnh APDU | Phản hồi mong đợi | Kết quả thập phân |
| --- | --- | --- | --- |
| 12 + 5 | `80 01 00 00 04 00 0C 00 05 04` | `00 00 00 11 90 00` | 17 |
| 12 - 5 | `80 02 00 00 04 00 0C 00 05 04` | `00 00 00 07 90 00` | 7 |
| 12 × 5 | `80 03 00 00 04 00 0C 00 05 04` | `00 00 00 3C 90 00` | 60 |
| 12 ÷ 5 | `80 04 00 00 04 00 0C 00 05 04` | `00 00 00 02 90 00` | 2 |

JCIDE hiển thị các byte dưới dạng hex. Bốn byte đầu biểu diễn kết quả số nguyên, hai byte cuối `90 00` báo thành công.

## Giải thích một lệnh

```text
80  01  00  00  04  00 0C  00 05  04
CLA INS P1  P2  Lc  So A   So B   Le
```

- CLA `80` là nhóm lệnh của applet này.
- INS `01` là cộng, `02` là trừ, `03` là nhân, `04` là chia.
- P1 và P2 bằng `00`.
- Lc `04` báo gửi 4 byte dữ liệu, gồm hai số, mỗi số 2 byte.
- `00 0C` là số 12, `00 05` là số 5.
- Le `04` yêu cầu nhận 4 byte kết quả.
- Lc và Le cùng bằng `04` trong các ví dụ này. Lc mô tả dữ liệu gửi vào, Le mô tả dữ liệu mong nhận về.

Đổi hai số bằng cách thay bốn byte Data. Ví dụ `20 + 3` dùng Data `00 14 00 03`.

```text
80 01 00 00 04 00 14 00 03 04
```

Phản hồi mong đợi là `00 00 00 17 90 00`, tương ứng kết quả 23.

## Số âm và chia cho 0

Các số âm dùng biểu diễn bù hai. Ví dụ `FF FD` là -3 ở dạng số nguyên có dấu 2 byte.

```text
80 03 00 00 04 FF FD 00 04 04
```

Lệnh trên tính `-3 × 4 = -12`, trả `FF FF FF F4 90 00`. Kết quả được giải mã dưới dạng số nguyên có dấu 4 byte.

Chia cho 0.

```text
80 04 00 00 04 00 0C 00 00 04
```

Applet trả `6A 80`, báo dữ liệu đầu vào không hợp lệ. Lệnh tính tiếp theo vẫn có thể chạy.

| Trường hợp | Mã trạng thái |
| --- | --- |
| Thành công | `90 00` |
| Sai CLA | `6E 00` |
| Sai INS | `6D 00` |
| Sai P1 hoặc P2 | `6A 86` |
| Data có độ dài khác 4 byte | `67 00` |
| Chia cho 0 | `6A 80` |

## Code và kiểm tra tự động

Code applet nằm trong `src\lab\calculator\CalculatorApplet.java`. `process()` nhận lệnh, kiểm tra đầu vào, đọc hai số bằng `Util.getShort()`, tính bằng `switch`, rồi gửi kết quả qua APDU.

Chạy lệnh PowerShell để build và kiểm tra tự động bằng jCardSim.

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\labs\bai3-may-tinh\build.py'
```

Kết quả kiểm tra được lưu tại `test-results.txt`. CAP nằm tại `bin\Debug\lab\calculator\javacard\calculator.cap`.

Bộ kiểm tra bằng jCardSim đã đạt 35/35 trường hợp, gồm bốn phép tính, số âm, số 0, giá trị biên, chia cho 0, header sai, độ dài dữ liệu sai và tính lại sau reset/chọn lại applet. Phần chạy trực tiếp trong cửa sổ JCIDE được thực hiện theo các bước ở đầu tài liệu.
