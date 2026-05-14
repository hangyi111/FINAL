#! /usr/bin/env python3
import subprocess

def speak(text):
    subprocess.call(["espeak", "-v", "zh", text])
