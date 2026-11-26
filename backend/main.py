
from datetime import datetime


class MILO:
    def __init__(self):
        self.name = "MILO"
        self.version = "1.0.0"
        self.running = False

    def start(self):
        self.running = True

        print("\n" + "=" * 45)
        print(f"       {self.name} AI ASSISTANT")
        print(f"       Version {self.version}")
        print("=" * 45)

        print("\nMILO: Hello! I'm ready to assist you.")
        print("Type 'help' to see available commands.\n")

        self.command_loop()

    def command_loop(self):
        while self.running:
            command = input("You > ").strip().lower()

            if command == "help":
                self.show_help()

            elif command == "time":
                self.show_time()

            elif command == "status":
                self.show_status()

            elif command == "hello":
                print("MILO > Hello! How can I help you?")

            elif command in ("exit", "quit"):
                self.stop()

            elif not command:
                continue

            else:
                print(f"MILO > I don't understand '{command}'.")
                print("MILO > Type 'help' to see available commands.")

    def show_help(self):
        print("""
MILO COMMANDS
-------------------------
help    - Show commands
time    - Show current time
status  - Show system status
hello   - Say hello
exit    - Shutdown MILO
-------------------------
""")

    def show_time(self):
        now = datetime.now()
        print(f"MILO > Current time: {now:%I:%M:%S %p}")

    def show_status(self):
        print(f"""
MILO SYSTEM STATUS
-------------------------
Name: {self.name}
Version: {self.version}
Running: {self.running}
-------------------------
""")

    def stop(self):
        print("\nMILO > Shutting down. Goodbye!")
        self.running = False


if __name__ == "__main__":
    milo = MILO()
    milo.start()
