"""Sign the personal APK with a persistent key stored only on D, outside sources."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import hashlib

ROOT=Path(__file__).resolve().parents[1]
SDK=Path(os.getenv('ANDROID_HOME','D:/CodexDependencies/android-sdk'))
JAVA=Path(os.getenv('JAVA_HOME','C:/Program Files/Java/jdk-21'))
PRIVATE=Path('D:/CodexDependencies/android-signing')
PRIVATE.mkdir(parents=True,exist_ok=True)
os.environ['TEMP']=os.environ['TMP']='D:/CodexDependencies/temp'
config=PRIVATE/'signing.json'
if config.exists():
    settings=json.loads(config.read_text(encoding='utf-8'))
else:
    settings={'alias':'zhihui-personal','password':secrets.token_urlsafe(32)}
    config.write_text(json.dumps(settings),encoding='utf-8')
os.environ['ZH_APK_SIGN_PASS']=settings['password']
store=PRIVATE/'zhihui-personal.keystore'
def run(args):
    subprocess.run([str(a) for a in args],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
if not store.exists():
    run([JAVA/'bin/keytool.exe','-genkeypair','-keystore',store,'-alias',settings['alias'],'-storepass:env','ZH_APK_SIGN_PASS','-keypass:env','ZH_APK_SIGN_PASS','-keyalg','RSA','-keysize','3072','-validity','10000','-dname','CN=Zhihui Personal, O=Personal App, C=CN'])
unsigned=ROOT/'frontend/android/app/build/outputs/apk/release/app-release-unsigned.apk'
aligned=ROOT/'.tools/android-aligned.apk'
build=SDK/'build-tools/35.0.0'
run([build/'zipalign.exe','-f','-p','4',unsigned,aligned])
version=json.loads((ROOT/'frontend/package.json').read_text(encoding='utf-8'))['version']
target=ROOT/f'deliverables/智汇笔记-安卓个人版-{version}.apk'
run([JAVA/'bin/java.exe','-jar',build/'lib/apksigner.jar','sign','--ks',store,'--ks-key-alias',settings['alias'],'--ks-pass','env:ZH_APK_SIGN_PASS','--key-pass','env:ZH_APK_SIGN_PASS','--out',target,aligned])
run([JAVA/'bin/java.exe','-jar',build/'lib/apksigner.jar','verify',target])
digest=hashlib.sha256(target.read_bytes()).hexdigest()
target.with_suffix('.apk.sha256').write_text(digest+'  '+target.name+'\n',encoding='utf-8')
print(json.dumps({'apk':str(target),'bytes':target.stat().st_size,'sha256':digest,'signature':'verified'},ensure_ascii=False))
