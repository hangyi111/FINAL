#!/usr/bin/env python3
import rospy
import subprocess
import pyaudio
import json
from vosk import Model, KaldiRecognizer
from openai import OpenAI
import datetime

# ===================== 配置 =====================
API_KEY = "sk-aG2dTgj2pBbrwKqF5gc8IBrgXlp03GeBnBN4Ue4FXPpVuJWT"
BASE_URL = "https://api.moonshot.cn/v1"

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
model = Model("./vosk-model-small-cn-0.22")
recognizer = KaldiRecognizer(model, 16000)

# 说话时不识别，防止自循环
is_speaking = False
current_speak_process = None

# ===================== 语音播放 =====================
def speak(text):
    global is_speaking, current_speak_process
    is_speaking = True
    print(f"💬 AI回答：{text}")

    current_speak_process = subprocess.Popen(
        ["espeak", "-v", "zh", text],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    current_speak_process.wait()
    is_speaking = False

# ===================== 主循环 =====================
def main():
    rospy.init_node("robot_voice_auto")
    print("✅ 机器人已启动（自动监听）")

    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True, frames_per_buffer=4096)
    stream.start_stream()

    while not rospy.is_shutdown():
        # 机器人说话时不监听
        if is_speaking:
            continue

        data = stream.read(4096)
        if recognizer.AcceptWaveform(data):
            res = json.loads(recognizer.Result())
            text = res.get("text", "").strip()

            if text:
                print(f"\n👂 你说：{text}")

                try:
                    # 自动把当前时间塞给 AI
                    now = datetime.datetime.now().strftime("%Y年%m月%d日 %H时%M分")
                    system_msg = f"你是一个简洁的机器人助手。当前时间：{now}。用户问时间就直接回答。"

                    response = client.chat.completions.create(
                        model="moonshot-v1-8k",
                        messages=[
                            {"role": "system", "content": system_msg},
                            {"role": "user", "content": text}
                        ],
                        temperature=0.3
                    )
                    answer = response.choices[0].message.content.strip()
                    speak(answer)

                except Exception as e:
                    print(f"❌ 出错：{e}")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n退出")
