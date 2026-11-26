"""Build Bai 1 using the installed JCIDE toolchain and check APDUs with jCardSim."""
from pathlib import Path
import subprocess


LAB = Path(__file__).resolve().parent
WORKSPACE = LAB.parents[1]
TOOLS = WORKSPACE / "tools/JCIDE/SDK/Tools"
KIT = TOOLS / "ChipPack/JAVACOS/lib/java_card_kit/305u3"
JAVA = TOOLS / "JDK/bin/java.exe"
ECJ = TOOLS / "JCIDE/builder/ECJ/ecj.jar"
OUTPUT = LAB / "bin/Debug"


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        str(JAVA), "-jar", str(ECJ), "-1.5", "-encoding", "UTF-8", "-g",
        "-bootclasspath", str(KIT / "lib/api_classic.jar"),
        "-d", str(OUTPUT), str(LAB / "src/lab/hello/HelloApplet.java"),
    ], check=True)
    result = subprocess.run([
        str(JAVA), "-cp", str(TOOLS / "JCIDE/builder/converter/ft305/jc_tool_3.0.5.jar"),
        "com.sun.javacard.converter.Main",
        "-exportpath", str(KIT / "export_files/api_export_files"),
        "-classdir", str(OUTPUT), "-d", str(OUTPUT), "-out", "CAP", "EXP", "JCA",
        "-debug", "-applet", "0xF0:0x4C:0x41:0x42:0x01:0x01", "lab.hello.HelloApplet",
        "lab.hello", "0xF0:0x4C:0x41:0x42:0x01", "1.0",
    ], capture_output=True, text=True, check=True)
    print(result.stdout + result.stderr)
    cap = OUTPUT / "lab/hello/javacard/hello.cap"
    if not cap.is_file() or "with 0 errors" not in result.stdout + result.stderr:
        raise RuntimeError("CAP conversion did not complete successfully.")

    simulator = WORKSPACE / "simulator-demo/lib/jcardsim-3.0.5.9.jar"
    test_output = LAB / "bin/Test"
    test_output.mkdir(parents=True, exist_ok=True)
    classpath = str(OUTPUT) + ";" + str(simulator)
    host_java = Path("D:/DevTools/Corretto25/bin/java.exe")
    subprocess.run([
        str(host_java.with_name("javac.exe")), "-encoding", "UTF-8",
        "-classpath", classpath, "-d", str(test_output),
        str(LAB / "test/HelloAppletTest.java"),
    ], check=True)
    checked = subprocess.run([
        str(host_java), "-cp", str(test_output) + ";" + classpath, "HelloAppletTest",
    ], capture_output=True, text=True, check=True)
    print(checked.stdout)
    (LAB / "test-results.txt").write_text(checked.stdout, encoding="utf-8")
    print("CAP: " + str(cap))


if __name__ == "__main__":
    main()
