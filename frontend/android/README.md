# 智汇笔记安卓端（v1.6.1）

基于Capacitor 7封装的个人版安卓壳工程，应用ID为`cn.zhihui.notes.personal`，应用名“智汇笔记”，版本号versionName 1.6.1、versionCode 12。Web页面由`frontend`下的Vue工程构建，个人版构建产物输出到`frontend/dist-android`，再同步到`android/app/src/main/assets/public`。

## 环境要求

- 系统：Windows x64
- Node：20（`frontend/package.json`限定`>=20 <21`）
- Python：3.11（仅签名脚本使用，依赖标准库）
- JDK：21
- Android SDK：API 35（compileSdk 35、targetSdk 35、minSdk 23，build-tools 35.0.0）
- Gradle：8.11.1（wrapper已固定，Android Gradle Plugin 8.7.2）
- Capacitor：`@capacitor/android`7.6.9、`@capacitor/app`7.1.2、`@capacitor/keyboard`7.0.6

## 构建步骤

1. 安装前端依赖

```bash
cd frontend
npm install
```

2. 构建个人版页面并同步到安卓工程

```bash
npm run build:android
```

该命令等价于`vite build --mode personal && cap sync android`：前者把页面输出到`frontend/dist-android`，后者把资源与插件配置同步到安卓工程。注意`npm run build`默认输出`frontend/dist`，供Web版使用，不用于安卓。

3. 指定SDK路径

在`frontend/android/local.properties`中写入SDK路径（该文件不入库）：

```properties
sdk.dir=D:/CodexDependencies/android-sdk
```

或通过环境变量`ANDROID_HOME`指定。

4. 编译APK

```bash
cd frontend/android
./gradlew assembleRelease
```

Windows下使用`gradlew.bat`。未签名产物位于：

```
frontend/android/app/build/outputs/apk/release/app-release-unsigned.apk
```

本地调试可执行`./gradlew assembleDebug`，产物位于`frontend/android/app/build/outputs/apk/debug/app-debug.apk`。

也可以直接运行仓库根目录的一键脚本`scripts/build_android.ps1`，它会依次执行个人版页面构建、Capacitor同步、写入`local.properties`并调用Gradle编译。脚本支持`-SdkPath`、`-GradlePath`、`-JavaPath`、`-Offline`参数，默认使用`D:/CodexDependencies`下的Android SDK与Gradle 8.11.1，并要求Node为20。

5. 签名并输出安装包

```bash
python scripts/sign_android.py
```

脚本对未签名release APK执行zipalign与apksigner签名，输出`deliverables/智汇笔记-安卓个人版-1.6.1.apk`及同名`.apk.sha256`。签名密钥与口令保存在`D:/CodexDependencies/android-signing`（`zhihui-personal.keystore`、`signing.json`），由D盘单独保管，不随仓库分发；签名脚本默认读取`JAVA_HOME`（缺省`C:/Program Files/Java/jdk-21`）与`ANDROID_HOME`。

## 不入库内容

以下内容由`.gitignore`与`frontend/android/.gitignore`忽略，不要提交：

- APK/AAB等安装包与构建产物（`*.apk`、`*.aab`、`build/`、`deliverables/`）
- 签名密钥与口令文件（keystore、`signing.json`）
- `frontend/node_modules`、`frontend/dist`、`frontend/dist-android`
- `frontend/android/local.properties`
- Capacitor同步生成的`app/src/main/assets/public`及配置文件
