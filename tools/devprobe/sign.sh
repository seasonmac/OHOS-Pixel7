#!/bin/bash
# Use the OpenHarmony SDK sample CA only for the local debug application.
set -euo pipefail
umask 077
serial=${1:?Pixel 7 HDC serial}
hap=$(cd "$(dirname "${2:?unsigned HAP}")" && pwd)/$(basename "$2")
python3 "$(dirname "$0")/check.py" "$hap"
hardware=$(hdc -t "$serial" shell 'param get ohos.boot.hardware')
[[ "$hardware" =~ ^panther[[:space:]]*$ ]] || { echo "Expected connected panther" >&2; exit 1; }
studio=${STUDIO:-/Applications/DevEco-Studio.app/Contents}
export PATH="$studio/jbr/Contents/Home/bin:$PATH"
sdk="${OHOS_BASE_SDK_HOME:-$HOME/Library/OpenHarmony/Sdk}/23/toolchains/lib"
demo=123456
work=$(mktemp -d /private/tmp/devprobe-sign.XXXXXXXX)
cd "$work"
sign(){ java -jar "$sdk/hap-sign-tool.jar" "$@"; }
if ! test -e debug.cer;then
 for n in "root ca" ca;do
 keytool -exportcert -rfc -keystore "$sdk/OpenHarmony.p12" -storepass "$demo" -alias "openharmony application $n" -file "$n.cer"
 done
 subject='C=CN,O=OpenHarmony,OU=OpenHarmony Team,CN=Panther DevProbe Debug'
 test -f debug.jks || keytool -genkeypair -alias debugKey -keyalg EC -keysize 256 -sigalg SHA256withECDSA -storetype JKS -keystore debug.jks -storepass "$demo" -keypass "$demo" -validity 365 -dname "$subject"
 sign generate-app-cert -keyAlias debugKey -keyPwd "$demo" -keystoreFile debug.jks -keystorePwd "$demo" -issuer "C=CN,O=OpenHarmony,OU=OpenHarmony Team,CN=OpenHarmony Application CA" -issuerKeyAlias "openharmony application ca" -issuerKeyPwd "$demo" -issuerKeystorePwd "$demo" -issuerKeystoreFile "$sdk/OpenHarmony.p12" -subject "$subject" -signAlg SHA256withECDSA -validity 365 -outForm certChain -rootCaCertFile 'root ca.cer' -subCaCertFile ca.cer -outFile debug.cer
fi
python3 - "$sdk" "$serial" <<'PY'
import json,re,sys,subprocess,pathlib,time,uuid
p=json.load(open(sys.argv[1]+'/UnsgnedDebugProfileTemplate.json'))
uid=re.findall('[a-fA-F0-9]{64}',subprocess.check_output(['hdc','-t',sys.argv[2],'shell','bm get -u'],text=True))
if len(uid)!=1: raise SystemExit('Expected one device ID')
now=int(time.time())
p['validity']={'not-before':now-300,'not-after':now+30*86400}
p['uuid']=str(uuid.uuid4())
p['debug-info']['device-ids']=uid
p['bundle-info']['bundle-name']='org.panther.devprobe'
p['bundle-info']['development-certificate']=re.search('-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----',open('debug.cer').read(),re.S)[0]+'\n'
if p['bundle-info']['apl']!='normal': raise SystemExit('Expected normal profile')
pathlib.Path('profile.json').write_text(json.dumps(p))
PY
sign sign-profile -mode localSign -keyAlias "openharmony application profile debug" -keyPwd "$demo" -keystoreFile "$sdk/OpenHarmony.p12" -keystorePwd "$demo" -inFile profile.json -outFile debug.p7b -profileCertFile "$sdk/OpenHarmonyProfileDebug.pem" -signAlg SHA256withECDSA
sign sign-app -mode localSign -keyAlias debugKey -keyPwd "$demo" -keystoreFile debug.jks -keystorePwd "$demo" -appCertFile debug.cer -profileFile debug.p7b -inFile "$hap" -outFile devprobe.hap -signAlg SHA256withECDSA

sign verify-app -inFile devprobe.hap -outCertChain verified.cer -outProfile verified.p7b
echo "$work/devprobe.hap"
