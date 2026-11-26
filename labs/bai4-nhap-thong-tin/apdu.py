"""Nhap ho ten va ngay sinh, tao cac lenh APDU de dan vao JCIDE."""
import argparse


def write_command(instruction, text, maximum_length):
    data = text.encode("utf-8")
    if not 1 <= len(data) <= maximum_length:
        raise ValueError(f"Du lieu phai dai 1 den {maximum_length} byte UTF-8.")
    command = bytes([0x80, instruction, 0, 0, len(data)]) + data
    return command.hex(" ").upper()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name")
    parser.add_argument("--birth-date")
    args = parser.parse_args()
    name = args.name if args.name is not None else input("Nhap ho ten: ")
    birth_date = args.birth_date if args.birth_date is not None else input("Nhap ngay sinh: ")
    try:
        name_command = write_command(0x10, name, 64)
        date_command = write_command(0x11, birth_date, 32)
    except ValueError as error:
        parser.error(str(error))
    print("Chon applet:\n00 A4 04 00 06 F0 4C 41 42 04 01")
    print("Ghi ho ten:\n" + name_command)
    print("Ghi ngay sinh:\n" + date_command)
    print("Doc ho ten:\n80 01 00 00 00")
    print("Doc ngay sinh:\n80 02 00 00 00")
    print("Doc ca hai:\n80 03 00 00 00")


if __name__ == "__main__":
    main()
