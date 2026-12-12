BEST PA - ANDROID APP (APK) - build steps
=========================================
This folder is the full phone app. GitHub builds the APK for you (free). Nothing runs on your computer.

1. github.com -> Sign up (use the new Gmail) -> New repository -> name: bestpa -> Create.
2. "uploading an existing file": drag EVERYTHING from this folder (www, .github, package.json,
   capacitor.config.json, prepare.sh, patch_android.py, README.txt) into the page -> Commit changes.
   If the ".github" folder did not upload: Add file -> Create new file -> name it
   .github/workflows/build-apk.yml and paste the text of that file, then Commit.
3. Open the "Actions" tab -> "Build Best PA APK" -> Run workflow. Wait 5-10 minutes for a green tick.
4. Click that run -> "Artifacts" -> BestPA-apk -> download -> extract -> app-debug.apk.
5. Send app-debug.apk to the phone (WhatsApp / Drive / cable) -> open it -> allow "install unknown apps" -> Install.

Notes
- Works offline. Data stays on that phone, locked with that person's passphrase. Each phone is separate.
- Backup: Settings -> Backup -> the phone's share sheet opens: keep it in Files / Drive / WhatsApp.
- Mic dictation (speech to text) is not available in the app version; typing and read-aloud work.
  Photos and audio recording ask permission the first time.
- Online (Gemini) stays OFF unless you turn it on in Settings.
- This is a personal-use APK (debug signed). Play Protect may show a warning: choose "Install anyway".
  A Play Store release needs a signing key and a Play developer account.

-------------------------------------------------------------

-------------------------------------------------------------
* New globe button (top bar) = Translate.
  - Offline: phrase book (built-in common phrases + phrases you save).
  - Online ON + Gemini key: any sentence, via Gemini.
  - Live conversation: "Avanga pesuraanga" / "Naan pesuren" buttons (native Android speech recognizer).
* The chat mic button now also works in the APK.
* bestpa.jks = fixed signing key. After this update, newer APKs install OVER the old app and keep the data.
  THIS ONE UPDATE needs uninstall of the old app first (it was signed with a different key): export a Backup first!
  Make the GitHub repository PRIVATE (Settings > Danger zone > Change visibility) because the key file is inside it.

UPDATE 3: native text-to-speech (Read / read aloud now works in the APK); Gemini errors show Google's message.

UPDATE 4: 14 more languages in Translate (Hindi, Kannada, Malayalam, Bengali, Marathi, Gujarati, Punjabi, Urdu, Arabic, French, German, Spanish, Chinese, Japanese) - online (Gemini) only.
