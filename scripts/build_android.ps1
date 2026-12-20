param([string]$SdkPath='D:/CodexDependencies/android-sdk',[string]$GradlePath='D:/CodexDependencies/gradle-8.11.1/bin/gradle.bat',[string]$JavaPath,[switch]$Offline)
$ErrorActionPreference='Stop'
$taskRoot=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $taskRoot
$taskToolRoot='D:/CodexDependencies'
$env:TEMP=Join-Path $taskToolRoot 'temp'
$env:TMP=$env:TEMP
$env:npm_config_cache=Join-Path $taskToolRoot 'cache/npm'
$env:ANDROID_HOME=$SdkPath
$env:ANDROID_USER_HOME=Join-Path $taskToolRoot 'android-user-home'
$env:ANDROID_AVD_HOME=Join-Path $taskToolRoot 'android-avd'
$env:ANDROID_EMULATOR_HOME=$env:ANDROID_USER_HOME
$env:GRADLE_USER_HOME=Join-Path $taskToolRoot 'cache/gradle'
if($JavaPath) { $env:JAVA_HOME=$JavaPath }
elseif(-not $env:JAVA_HOME) { $env:JAVA_HOME=Split-Path -Parent (Split-Path -Parent (Get-Command java).Source) }
$env:JAVA_TOOL_OPTIONS='-Djava.io.tmpdir=D:/CodexDependencies/temp -Duser.home=D:/CodexDependencies/android-user-home'
$taskNode=Join-Path $taskRoot '.tools/node-v20.19.5-win-x64/node.exe'
if(-not (Test-Path -LiteralPath $taskNode)) { $taskNode=(Get-Command node).Source }
$env:PATH=(Split-Path -Parent $taskNode)+';'+$env:PATH
if((& $taskNode --version) -notmatch '^v20\.') { throw '需要Node20' }
Push-Location -LiteralPath 'frontend'
try {
    & $taskNode node_modules/vite/bin/vite.js build --mode personal
    if($LASTEXITCODE -ne 0) {throw '安卓页面构建失败'}
    & $taskNode node_modules/@capacitor/cli/bin/capacitor sync android
    if($LASTEXITCODE -ne 0) {throw '安卓资源同步失败'}
    ('sdk.dir='+($SdkPath -replace '\\','/')) | Set-Content -LiteralPath 'android/local.properties' -Encoding ascii
    Push-Location -LiteralPath 'android'
    try {
        $taskGradleArgs=@('--no-daemon','assembleRelease')
        if($Offline) { $taskGradleArgs=@('--offline')+$taskGradleArgs }
        $taskProxy=Get-ItemProperty -LiteralPath 'HKCU:/Software/Microsoft/Windows/CurrentVersion/Internet Settings' -ErrorAction SilentlyContinue
        if($taskProxy.ProxyEnable -eq 1 -and $taskProxy.ProxyServer -match '^(?:http=)?([^:;]+):(\d+)') {
            $taskProxyHost=$Matches[1];$taskProxyPort=$Matches[2]
            $taskGradleArgs+=@("-Dhttp.proxyHost=$taskProxyHost","-Dhttps.proxyHost=$taskProxyHost","-Dhttp.proxyPort=$taskProxyPort","-Dhttps.proxyPort=$taskProxyPort")
        }
        if(Test-Path -LiteralPath $GradlePath) {& $GradlePath @taskGradleArgs}
        else {& ./gradlew.bat @taskGradleArgs}
        if($LASTEXITCODE -ne 0) {throw 'APK构建失败'}
    } finally {Pop-Location}
} finally {Pop-Location}
Write-Host '未签名APK位于frontend/android/app/build/outputs/apk/release。运行scripts/sign_android.py生成个人安装包。'
