#!/usr/bin/env python3
import subprocess
import os

os.chdir("/home/dr-ssa/penda ai")
subprocess.run(["pkill", "-f", "python3 main.py"], capture_output=True)
subprocess.run(["screen", "-X", "-S", "penda", "quit"], capture_output=True)
import time; time.sleep(1)
subprocess.Popen(["screen", "-dmS", "penda", "python3", "main.py"])
time.sleep(2)
subprocess.Popen(["xdg-open", "http://localhost:8000/test"])
print("✅ Penda lancé ! Navigateur ouvert.")
input("Appuie sur Entrée pour quitter...")
