"""Run after `npx cap add android`: permissions, no cloud backup, app icon."""
import re, pathlib, shutil
from PIL import Image

root = pathlib.Path("android/app/src/main")
mf = root / "AndroidManifest.xml"
s = mf.read_text(encoding="utf-8")
s = s.replace('android:allowBackup="true"', 'android:allowBackup="false"')
if "RECORD_AUDIO" not in s:
    s = s.replace("</manifest>", """    <uses-permission android:name="android.permission.RECORD_AUDIO" />
    <uses-permission android:name="android.permission.MODIFY_AUDIO_SETTINGS" />
    <uses-permission android:name="android.permission.CAMERA" />
    <uses-feature android:name="android.hardware.camera" android:required="false" />
    <uses-feature android:name="android.hardware.microphone" android:required="false" />
</manifest>""")
if "<queries>" not in s:
    s = s.replace("</manifest>", """    <queries>
        <intent><action android:name="android.speech.RecognitionService" /></intent>
        <intent><action android:name="android.intent.action.TTS_SERVICE" /></intent>
    </queries>
</manifest>""")
mf.write_text(s, encoding="utf-8")

src = Image.open("www/icons/icon-512.png").convert("RGBA")
for folder, size in {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}.items():
    d = root / "res" / f"mipmap-{folder}"
    d.mkdir(parents=True, exist_ok=True)
    img = src.resize((size, size), Image.LANCZOS)
    for name in ("ic_launcher.png", "ic_launcher_round.png", "ic_launcher_foreground.png"):
        img.save(d / name)
shutil.rmtree(root / "res" / "mipmap-anydpi-v26", ignore_errors=True)   # use our PNG icon everywhere
print("patched")

# Fixed signing key so a new APK installs over the old one and keeps its data.
g = pathlib.Path("android/app/build.gradle")
gs = g.read_text(encoding="utf-8")
if "bestpa.jks" not in gs:
    block = """android {
    signingConfigs {
        debug {
            storeFile file('../../bestpa.jks')
            storePassword 'bestpa123'
            keyAlias 'bestpa'
            keyPassword 'bestpa123'
        }
    }
"""
    gs = gs.replace("android {\n", block, 1)
    g.write_text(gs, encoding="utf-8")
print("signing configured")
