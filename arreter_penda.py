#!/usr/bin/env python3
import subprocess
subprocess.run(["screen", "-X", "-S", "penda", "quit"], capture_output=True)
subprocess.run(["pkill", "-f", "python3 main.py"], capture_output=True)
print("🛑 Penda arrêté.")
input("Appuie sur Entrée pour quitter...")
