# Bài 4 — Nhập họ tên và ngày sinh qua APDU

Người dùng nhập họ tên và ngày sinh trên máy tính, gửi từng trường vào thẻ qua APDU, sau đó đọc lại họ tên, ngày sinh hoặc cả hai. Applet mới được cài có hai trường rỗng. Dữ liệu chỉ xuất hiện sau khi người dùng gửi lệnh ghi.

Họ tên tối đa 64 byte, ngày sinh tối đa 32 byte. Các trường lưu văn bản UTF-8 do máy tính gửi, ngày sinh được nhập như một chuỗi, ví dụ `01/04/2004`. Mỗi trường được cập nhật riêng bằng transaction, dữ liệu và độ dài được lưu cùng nhau.

## Mở và chạy trong JCIDE

1. Đóng cửa sổ APDU của bài trước.
2. Trong JCIDE, nhấn **Ctrl + O**, mở `D:\JavaCard\labs\bai4-nhap-thong-tin\InputInfo.jcsln`.
3. Nhấn **F7**, chờ `conversion completed with 0 errors and 0 warnings`.
4. Nhấn **Ctrl + F8** để Run, đợi nạp applet và kết nối thành công.
5. Trong **solution:InputInfo**, chọn **Apdu**, chọn ô tròn **Binary**. Dán từng lệnh dưới đây rồi bấm **Send**.

Đã có sẵn cấu hình nạp package `lab.inputinfo` và `InputInfoApplet`. Nếu JCIDE hỏi thêm package, chọn **OK**, bấm **Add package**, nhấp đúp **InputInfo:[lab.inputinfo]**, bấm **Install applet**, nhấp đúp **InputInfoApplet** rồi bấm **Run**.

## Bước 1 — Chọn applet

```text
00 A4 04 00 06 F0 4C 41 42 04 01
```

Phản hồi mong đợi là `90 00`.

## Bước 2 — Nhập họ tên

Ví dụ nhập `Pham Khac Tu` bằng lệnh sau.

```text
80 10 00 00 0C 50 68 61 6D 20 4B 68 61 63 20 54 75
```

Phản hồi mong đợi là `90 00`. Dữ liệu đã được lưu trên thẻ.

```text
80  10  00  00  0C  50 68 61 6D 20 4B 68 61 63 20 54 75
CLA INS P1  P2  Lc  Data cua chuoi Pham Khac Tu
```

INS `10` là ghi họ tên, Lc `0C` báo gửi 12 byte. Lệnh ghi kết thúc sau Data, trả về hai byte trạng thái.

## Bước 3 — Nhập ngày sinh

Ví dụ nhập `01/04/2004`.

```text
80 11 00 00 0A 30 31 2F 30 34 2F 32 30 30 34
```

Phản hồi mong đợi là `90 00`. INS `11` là ghi ngày sinh, Lc `0A` báo gửi 10 byte.

## Bước 4 — Đọc lại thông tin

| Chức năng | APDU | Nội dung mong đợi |
| --- | --- | --- |
| Case 1, đọc họ tên | `80 01 00 00 00` | `Pham Khac Tu` |
| Case 2, đọc ngày sinh | `80 02 00 00 00` | `01/04/2004` |
| Case 3, đọc cả hai | `80 03 00 00 00` | `Pham Khac Tu \| 01/04/2004` |

`00` cuối các lệnh đọc là Le, biểu thị tối đa 256 byte trong APDU ngắn. Dùng giá trị này để đọc được cả khi bạn đổi độ dài thông tin. Với dữ liệu ví dụ ở trên, cũng có thể dùng Le cụ thể lần lượt là `0C`, `0A`, `19`.

JCIDE hiển thị kết quả dưới dạng hex.

Họ tên.

```text
50 68 61 6D 20 4B 68 61 63 20 54 75 90 00
```

Ngày sinh.

```text
30 31 2F 30 34 2F 32 30 30 34 90 00
```

Cả hai.

```text
50 68 61 6D 20 4B 68 61 63 20 54 75 20 7C 20 30 31 2F 30 34 2F 32 30 30 34 90 00
```

Nếu đọc trường chưa được nhập, thẻ trả `6A 83`. Lệnh đọc cả hai yêu cầu đã nhập đủ cả hai trường.

## Nhập nội dung khác từ bàn phím

Mở PowerShell, chạy lệnh sau rồi nhập họ tên và ngày sinh khi được hỏi.

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\labs\bai4-nhap-thong-tin\apdu.py'
```

Script chuyển văn bản thành các lệnh APDU để bạn dán vào ô Binary trong JCIDE và bấm Send. Bạn có thể nhập tiếng Việt có dấu, Lc được tính theo số byte UTF-8.

Cũng có thể truyền thông tin ngay trong lệnh PowerShell.

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\labs\bai4-nhap-thong-tin\apdu.py' --name 'Pham Khac Tu' --birth-date '01/04/2004'
```

Để thay thông tin trong phiên đang chạy, gửi lại lệnh ghi với nội dung mới rồi gửi lệnh đọc. Applet cập nhật trường được ghi và giữ giá trị trường còn lại.

## Mã trạng thái

| Trường hợp | Phản hồi |
| --- | --- |
| Ghi hoặc đọc thành công | `90 00` |
| Trường cần đọc đang rỗng | `6A 83` |
| Dữ liệu ghi rỗng hoặc quá giới hạn | `67 00` |
| Sai CLA | `6E 00` |
| Sai INS | `6D 00` |
| Sai P1 hoặc P2 | `6A 86` |

Dữ liệu lưu trong mảng persistent, tồn tại qua reset/chọn lại trong cùng thẻ giả lập. Khi JCIDE tạo lại thẻ hoặc cài lại applet, các trường bắt đầu rỗng và cần nhập lại.

## Build và kiểm tra tự động

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\labs\bai4-nhap-thong-tin\build.py'
```

Script dùng bộ công cụ JCIDE tạo CAP và kiểm tra APDU bằng jCardSim. Kết quả nằm trong `test-results.txt`. CAP nằm tại `bin\Debug\lab\inputinfo\javacard\inputinfo.cap`.

Đã đạt 39/39 kiểm tra APDU bằng jCardSim, gồm đọc khi trống, ghi từng trường, đọc từng phần và cả hai, cập nhật chuỗi ngắn/dài, UTF-8, giới hạn độ dài, lệnh sai và đọc lại sau reset/chọn lại. Script chuyển văn bản sang APDU cũng đã được đối chiếu với các lệnh demo, độ dài UTF-8 và trường hợp rỗng/quá giới hạn. Bước chạy trực tiếp trong JCIDE thực hiện theo hướng dẫn ở đầu tài liệu.
