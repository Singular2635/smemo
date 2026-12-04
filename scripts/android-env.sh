#!/usr/bin/env bash
# Source this file before using the installed Android toolchain.
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Android/Sdk}"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export JAVA_HOME="${SMEMO_JAVA_HOME:-$HOME/Android/jdk-21}"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH"

# Host-specific audio selection stays out of the repository. Only read the
# supported key; do not evaluate local configuration as shell code.
smemo_android_local_env="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/.env.android"
if [[ -z "${SMEMO_EMULATOR_MIC_SOURCE:-}" && -f "$smemo_android_local_env" ]]; then
  while IFS='=' read -r smemo_android_env_key smemo_android_env_value; do
    if [[ "$smemo_android_env_key" == SMEMO_EMULATOR_MIC_SOURCE ]]; then
      export SMEMO_EMULATOR_MIC_SOURCE="$smemo_android_env_value"
    fi
  done < "$smemo_android_local_env"
fi
