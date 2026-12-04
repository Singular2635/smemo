#!/usr/bin/env bash
# Start the installed Smemo development build in its local Android emulator.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
project="$PWD"
source scripts/android-env.sh
export SMEMO_DEV_HTTP=1
serial=emulator-5554
apk="$project/app/android/app/build/outputs/apk/debug/app-debug.apk"

for executable in "$JAVA_HOME/bin/javac" "$ANDROID_HOME/platform-tools/adb" "$ANDROID_HOME/emulator/emulator"; do
  [[ -x "$executable" ]] || { echo "Android-Werkzeug fehlt: $executable" >&2; exit 1; }
done
./scripts/podman.sh start
adb start-server >/dev/null
audio_environment=()
if [[ -n "${SMEMO_EMULATOR_MIC_SOURCE:-}" ]]; then
  audio_environment+=("--setenv=PULSE_SOURCE=$SMEMO_EMULATOR_MIC_SOURCE")
fi
if ! systemctl --user is-active --quiet smemo-android-emulator; then
  systemd-run --user --unit=smemo-android-emulator --collect \
    --property="WorkingDirectory=$project" \
    --setenv="ANDROID_HOME=$ANDROID_HOME" --setenv="ANDROID_SDK_ROOT=$ANDROID_HOME" \
    --setenv=QT_QPA_PLATFORM=xcb \
    "${audio_environment[@]}" \
    /usr/bin/setarch x86_64 -R "$ANDROID_HOME/emulator/emulator" -avd small_phone -port 5554 \
    -memory 2048 -cores 4 -gpu swangle -feature -Vulkan \
    -audio pa -allow-host-audio -camera-back none -camera-front none \
    -no-boot-anim -netdelay none -netspeed full
fi
if ! systemctl --user is-active --quiet smemo-mobile-dev; then
  systemd-run --user --unit=smemo-mobile-dev --collect \
    --property="WorkingDirectory=$project/app" --setenv=EXPO_NO_TELEMETRY=1 \
    --setenv=SMEMO_DEV_HTTP=1 \
    /usr/bin/node "$project/app/node_modules/expo/bin/cli" start --localhost --port 8081 --max-workers 4
fi

timeout 180 adb -s "$serial" wait-for-device
for attempt in {1..90}; do
  [[ "$(adb -s "$serial" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" == 1 ]] && break
  sleep 2
done
[[ "$(adb -s "$serial" shell getprop sys.boot_completed | tr -d '\r')" == 1 ]] || { echo 'Android startet nicht vollständig.' >&2; exit 1; }
adb -s "$serial" reverse tcp:8081 tcp:8081
adb -s "$serial" reverse tcp:8080 tcp:8080
adb -s "$serial" emu avd hostmicon

if [[ "${1:-}" == --build || ! -f "$apk" ]]; then
  (
    cd app
    npx expo prebuild --no-install --platform android
    cd android
    ./gradlew :app:assembleDebug -x lint -x test -PreactNativeArchitectures=x86_64 \
      -PreactNativeDevServerPort=8081 --max-workers=2 --no-parallel \
      -Pkotlin.compiler.execution.strategy=in-process \
      --init-script "$project/scripts/android-build.gradle" --console=plain
  )
fi
adb -s "$serial" install -r "$apk"
adb -s "$serial" shell am start -W -a android.intent.action.VIEW \
  -d 'exp+smemo-mobile://expo-development-client/?url=http%3A%2F%2F127.0.0.1%3A8081' \
  com.singular2635.smemo
echo 'Smemo läuft im Android-Emulator. Backend: http://127.0.0.1:8080 (ADB-Portweiterleitung)'
