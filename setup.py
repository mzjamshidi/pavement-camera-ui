import subprocess
import sys
import os


REQUIRED_PACKAGES = [
    "requests",
    "paramiko",
    "pillow"
]


def install_package(package):
    print(f"\nInstalling {package}...")
    subprocess.check_call([
        sys.executable,
        "-m",
        "pip",
        "install",
        "--upgrade",
        package
    ])


def check_tkinter():
    print("\nChecking tkinter...")

    try:
        import tkinter
        print("tkinter is installed.")
        return True
    except ImportError:
        print("tkinter is NOT installed.")
        print("On Windows, reinstall Python and make sure Tcl/Tk is selected.")
        print("On Raspberry Pi/Linux, run:")
        print("sudo apt update")
        print("sudo apt install python3-tk")
        return False


def main():
    print("=" * 60)
    print("Laptop Interface Dependency Installer")
    print("=" * 60)

    print(f"Python executable: {sys.executable}")
    print(f"Python version: {sys.version}")

    for package in REQUIRED_PACKAGES:
        try:
            install_package(package)
        except subprocess.CalledProcessError as e:
            print(f"\nERROR installing {package}")
            print(e)
            return

    check_tkinter()

    print("\n" + "=" * 60)
    print("Setup completed.")
    print("Installed packages:")
    for package in REQUIRED_PACKAGES:
        print(f" - {package}")
    print("=" * 60)

    input("\nPress Enter to close...")


if __name__ == "__main__":
    main()