@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

rem ===========================================================================
rem  一键构建：数据包 -> 校验 -> 语义检查 -> GUI 模组
rem
rem  前提：
rem    1) 本目录（mcbuild）与 mwui 同级，versions.properties 在上层
rem    2) 本机有 JDK 17；若 java 不在 PATH，改下面的 JAVA_HOME
rem    3) mwui/libs-superbwarfare.jar 存在（或用环境变量 SBW_JAR 指定）
rem
rem  为什么不用 Gradle 串这些步骤：
rem    build_mod.py 会重建并同步 mwui/src/main/resources，
rem    verify_mod.py 要读刚构建出来的 jar。
rem    这两步都必须在 gradlew 之前完成，塞进 Gradle 反而要处理顺序与路径。
rem ===========================================================================

cd /d "%~dp0"

if "%JAVA_HOME%"=="" (
    if exist "%APPDATA%\.minecraft\runtime\java-runtime-beta\bin\java.exe" (
        set "JAVA_HOME=%APPDATA%\.minecraft\runtime\java-runtime-beta"
    )
)
if not "%JAVA_HOME%"=="" set "PATH=%JAVA_HOME%\bin;%PATH%"

if "%GRADLE_USER_HOME%"=="" set "GRADLE_USER_HOME=%~dp0..\.gradle-home"

echo.
echo === [1/4] 生成数据包 ===
python build_mod.py
if errorlevel 1 goto :fail

echo.
echo === [2/4] 校验数据包 ===
python verify_mod.py
if errorlevel 1 goto :fail

echo.
echo === [3/4] 语义检查（能否被 1.20.1 解析）===
python verify_sem.py
if errorlevel 1 goto :fail

echo.
echo === [4/4] 构建 GUI 模组 ===
pushd "%~dp0..\mwui"
call gradlew.bat build --offline --console=plain
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" goto :fail

echo.
echo ============================================
echo  构建完成，产物：
echo.
for %%f in ("%~dp0..\mwui\build\libs\*.jar") do echo    %%~nxf  %%~zf 字节
echo ============================================
exit /b 0

:fail
echo.
echo [失败] 上一步出错，已中止。
exit /b 1
