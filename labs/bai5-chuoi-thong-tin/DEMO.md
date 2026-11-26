# Bài 5 — Nhập một chuỗi thông tin sinh viên

Applet nhận một chuỗi gồm mã sinh viên, họ tên, ngày sinh và quê quán. Sau khi lưu chuỗi, người dùng có thể đọc riêng từng trường hoặc đọc lại toàn bộ chuỗi đã nhập.

## Quy ước chuỗi nhập

Bốn trường có thứ tự sau, ngăn cách bằng dấu `|`.

```text
Ma sinh vien|Ho ten|Ngay sinh|Que quan
```

Dữ liệu demo theo thông tin bạn cung cấp.

```text
CT070159|Pham Khac Tu|01/04/2004|Hai Phong
```

Chuỗi trên dài 42 byte ASCII, tương ứng `2A` ở hệ hex. Applet lưu tối đa 192 byte cho cả chuỗi, hỗ trợ văn bản UTF-8. Chuỗi phải có đúng bốn trường có nội dung và ba dấu `|`. Dấu `|` được dùng để phân cách, mỗi trường giữ nguyên nội dung gửi vào. Ngày sinh được lưu như một trường văn bản.

Applet mới cài có dữ liệu rỗng. Người dùng gửi chuỗi qua APDU để lưu. Lệnh ghi tiếp theo thay toàn bộ thông tin sinh viên bằng chuỗi mới. Việc lưu nội dung, độ dài và vị trí các trường nằm trong cùng transaction.

## Chạy trong JCIDE

1. Đóng cửa sổ APDU của bài trước.
2. Trong JCIDE, nhấn **Ctrl + O**, mở `D:\JavaCard\labs\bai5-chuoi-thong-tin\StudentRecord.jcsln`.
3. Nhấn **F7**, chờ `conversion completed with 0 errors and 0 warnings`.
4. Nhấn **Ctrl + F8** để Run, đợi nạp và kết nối thành công.
5. Trong **solution:StudentRecord**, chọn **Apdu**, chọn ô tròn **Binary**.

Đã có sẵn cấu hình nạp package `lab.studentrecord` và `StudentRecordApplet`. Nếu JCIDE hỏi thêm package, chọn **OK**, bấm **Add package**, nhấp đúp **StudentRecord:[lab.studentrecord]**, bấm **Install applet**, nhấp đúp **StudentRecordApplet**, sau đó bấm **Run**.

## Bước 1 — Chọn applet

Dán lệnh sau vào ô Binary rồi bấm **Send**.

```text
00 A4 04 00 06 F0 4C 41 42 05 01
```

Phản hồi mong đợi là `90 00`.

## Bước 2 — Gửi cả chuỗi thông tin

```text
80 10 00 00 2A 43 54 30 37 30 31 35 39 7C 50 68 61 6D 20 4B 68 61 63 20 54 75 7C 30 31 2F 30 34 2F 32 30 30 34 7C 48 61 69 20 50 68 6F 6E 67
```

Phản hồi mong đợi là `90 00`.

- CLA `80` là nhóm lệnh của applet.
- INS `10` là ghi toàn bộ chuỗi.
- P1 và P2 bằng `00`.
- Lc `2A` báo gửi 42 byte Data.
- Data là các byte UTF-8 của cả chuỗi. `7C` là dấu `|`.
- Lệnh ghi kết thúc sau Data và trả về hai byte trạng thái.

## Bước 3 — Đọc lại từng trường hoặc cả chuỗi

| Chức năng | APDU | Nội dung mong đợi |
| --- | --- | --- |
| Đọc mã sinh viên | `80 01 00 00 00` | `CT070159` |
| Đọc họ tên | `80 02 00 00 00` | `Pham Khac Tu` |
| Đọc ngày sinh | `80 03 00 00 00` | `01/04/2004` |
| Đọc quê quán | `80 04 00 00 00` | `Hai Phong` |
| Đọc cả chuỗi | `80 05 00 00 00` | `CT070159\|Pham Khac Tu\|01/04/2004\|Hai Phong` |

`00` cuối các lệnh đọc là Le, biểu thị tối đa 256 byte trong APDU ngắn. Giá trị này cho phép đọc ngay cả khi bạn thay đổi độ dài chuỗi.

JCIDE hiển thị phản hồi ở dạng hex. Hai byte cuối `90 00` báo thành công.

Mã sinh viên.

```text
43 54 30 37 30 31 35 39 90 00
```

Họ tên.

```text
50 68 61 6D 20 4B 68 61 63 20 54 75 90 00
```

Ngày sinh.

```text
30 31 2F 30 34 2F 32 30 30 34 90 00
```

Quê quán.

```text
48 61 69 20 50 68 6F 6E 67 90 00
```

Cả chuỗi.

```text
43 54 30 37 30 31 35 39 7C 50 68 61 6D 20 4B 68 61 63 20 54 75 7C 30 31 2F 30 34 2F 32 30 30 34 7C 48 61 69 20 50 68 6F 6E 67 90 00
```

## Nhập chuỗi khác từ bàn phím

Chạy lệnh PowerShell sau và nhập bốn trường khi được hỏi.

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\labs\bai5-chuoi-thong-tin\apdu.py'
```

Script ghép bốn trường thành một chuỗi, chuyển sang UTF-8 và tính Lc để tạo lệnh ghi. Dán lệnh tạo ra vào Binary trong JCIDE rồi bấm Send.

Bạn cũng có thể cung cấp bốn trường ngay trong lệnh.

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\labs\bai5-chuoi-thong-tin\apdu.py' --student-id 'CT070159' --name 'Pham Khac Tu' --birth-date '01/04/2004' --home-town 'Hai Phong'
```

Khi dùng tên hoặc quê quán có dấu tiếng Việt, Lc được tính theo số byte UTF-8.

## Cách applet xử lý

- `receiveRecord()` nhận đủ dữ liệu APDU vào bộ đệm tạm.
- `splitFields()` tìm ba dấu `|`, xác định vị trí và độ dài bốn trường, kiểm tra đủ trường và có nội dung.
- Applet lưu chuỗi và thông tin vị trí các trường sau khi kiểm tra thành công.
- INS `01` đến `04` lấy phần dữ liệu tương ứng. INS `05` trả lại nguyên chuỗi.
- Chuỗi nhập sai định dạng bị từ chối, thông tin đã lưu được giữ lại.

## Mã trạng thái

| Trường hợp | Phản hồi |
| --- | --- |
| Ghi hoặc đọc thành công | `90 00` |
| Chưa có chuỗi thông tin | `6A 83` |
| Chuỗi rỗng hoặc dài quá 192 byte | `67 00` |
| Chuỗi thiếu/thừa trường hoặc có trường rỗng | `6A 80` |
| Sai CLA | `6E 00` |
| Sai INS | `6D 00` |
| Sai P1 hoặc P2 | `6A 86` |

Dữ liệu nằm trong mảng persistent, tồn tại qua reset/chọn lại trên cùng thẻ giả lập. Khi JCIDE tạo lại thẻ hoặc cài lại applet, cần gửi lại chuỗi.

## Build và kiểm tra tự động

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\labs\bai5-chuoi-thong-tin\build.py'
```

Script tạo CAP bằng bộ công cụ JCIDE và kiểm tra APDU bằng jCardSim. Kết quả nằm tại `test-results.txt`. CAP nằm tại `bin\Debug\lab\studentrecord\javacard\studentrecord.cap`.

Đã đạt 75/75 kiểm tra APDU bằng jCardSim, gồm đọc khi chưa nhập, ghi cả chuỗi, đọc năm chức năng, cập nhật chuỗi ngắn/dài, UTF-8, thiếu/thừa trường, trường rỗng, giới hạn 192 byte, lệnh sai và đọc lại sau reset/chọn lại. Script tạo APDU cũng đã được đối chiếu với chuỗi demo 42 byte, độ dài UTF-8 và dữ liệu đầu vào sai. Bước chạy trực tiếp trong JCIDE thực hiện theo hướng dẫn ở đầu tài liệu.
