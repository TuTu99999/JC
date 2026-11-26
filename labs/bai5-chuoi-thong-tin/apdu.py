"""Nhap 4 truong thong tin sinh vien va tao APDU de dan vao JCIDE."""
import argparse


def write_command(student_id, name, birth_date, home_town):
    fields = (student_id, name, birth_date, home_town)
    if any(not field or "|" in field for field in fields):
        raise ValueError("Nhap du 4 truong, moi truong phai co noi dung va khong chua dau |.")
    data = "|".join(fields).encode("utf-8")
    if len(data) > 192:
        raise ValueError("Tong chuoi thong tin toi da 192 byte UTF-8.")
    command = bytes([0x80, 0x10, 0, 0, len(data)]) + data
    return command.hex(" ").upper()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--student-id")
    parser.add_argument("--name")
    parser.add_argument("--birth-date")
    parser.add_argument("--home-town")
    args = parser.parse_args()
    student_id = args.student_id if args.student_id is not None else input("Ma sinh vien: ")
    name = args.name if args.name is not None else input("Ho ten: ")
    birth_date = args.birth_date if args.birth_date is not None else input("Ngay sinh: ")
    home_town = args.home_town if args.home_town is not None else input("Que quan: ")
    try:
        command = write_command(student_id, name, birth_date, home_town)
    except ValueError as error:
        parser.error(str(error))
    print("Chon applet:\n00 A4 04 00 06 F0 4C 41 42 05 01")
    print("Ghi ca chuoi:\n" + command)
    print("Doc ma sinh vien:\n80 01 00 00 00")
    print("Doc ho ten:\n80 02 00 00 00")
    print("Doc ngay sinh:\n80 03 00 00 00")
    print("Doc que quan:\n80 04 00 00 00")
    print("Doc ca chuoi:\n80 05 00 00 00")


if __name__ == "__main__":
    main()
