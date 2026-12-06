#!/usr/bin/env bash
# ===========================================================================
#  一键构建（Linux / macOS / MSYS bash 版）：数据包 -> 校验 -> GUI 模组
#
#  与同目录的 build_all.bat 等价。为什么不用 Gradle 串这些步骤：
#  build_mod.py 会重建并同步 mwui/src/main/resources，
#  verify_mod.py 要读刚构建出来的 jar，两步都必须在 gradlew 之前完成。
# ===========================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

if [ -z "${JAVA_HOME:-}" ]; then
    for c in "$HOME/AppData/Roaming/.minecraft/runtime/java-runtime-beta" \
             "/usr/lib/jvm/java-17-openjdk-amd64"; do
        if [ -x "$c/bin/java" ]; then
            export JAVA_HOME="$c"
            break
        fi
    done
fi
if [ -n "${JAVA_HOME:-}" ]; then
    export PATH="$JAVA_HOME/bin:$PATH"
fi

export GRADLE_USER_HOME="${GRADLE_USER_HOME:-$HERE/../.gradle-home}"

echo
echo "=== [1/4] 生成数据包 ==="
python build_mod.py

echo
echo "=== [2/4] 校验数据包 ==="
python verify_mod.py

echo
echo "=== [3/4] 语义检查（能否被 1.20.1 解析）==="
python verify_sem.py

echo
echo "=== [4/4] 构建 GUI 模组 ==="
cd "$HERE/../mwui"
if [ -x ./gradlew ]; then
    ./gradlew build --offline --console=plain
else
    ./gradlew.bat build --offline --console=plain
fi

echo
echo "============================================"
echo " 构建完成，产物："
ls -l "$HERE/../mwui/build/libs/"*.jar
echo "============================================"
