param([string]$ToolRoot='D:/CodexDependencies',[string]$JavaPath='C:/Program Files/Java/jdk-21')
$ErrorActionPreference='Stop'
$taskProject=Split-Path -Parent $PSScriptRoot
$taskJarRoot=Join-Path $ToolRoot 'cache/gradle/caches/modules-2/files-2.1'
$taskJUnit=(Get-ChildItem -LiteralPath (Join-Path $taskJarRoot 'junit/junit/4.13.2') -Recurse -Filter '*.jar' | Select-Object -First 1).FullName
$taskHamcrest=(Get-ChildItem -LiteralPath (Join-Path $taskJarRoot 'org.hamcrest/hamcrest-core/1.3') -Recurse -Filter '*.jar' | Select-Object -First 1).FullName
if(-not $taskJUnit -or -not $taskHamcrest){throw '请先通过安卓 Gradle 解析项目的 JUnit 测试依赖。'}
$taskClasses=Join-Path $ToolRoot 'android-tests/zhihui-school-policy'
New-Item -ItemType Directory -Path $taskClasses -Force | Out-Null
$taskClasspath=$taskJUnit+';'+$taskHamcrest
& (Join-Path $JavaPath 'bin/javac.exe') -encoding UTF-8 -cp $taskClasspath -d $taskClasses (Join-Path $taskProject 'frontend/android/app/src/main/java/cn/zhihui/notes/personal/SchoolTimetablePolicy.java') (Join-Path $taskProject 'frontend/android/app/src/test/java/cn/zhihui/notes/personal/SchoolTimetablePolicyTest.java')
if($LASTEXITCODE -ne 0){throw '教务来源策略测试编译失败'}
# The ASCII output path avoids Gradle's Windows test-worker class-loading failure
# observed when compiled test classes live under this project's Chinese path.
& (Join-Path $JavaPath 'bin/java.exe') -cp ($taskClasses+';'+$taskClasspath) org.junit.runner.JUnitCore cn.zhihui.notes.personal.SchoolTimetablePolicyTest
if($LASTEXITCODE -ne 0){throw '教务来源策略测试失败'}
