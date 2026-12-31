#!/bin/bash
# Standard OpenHarmony SDK test distribution certificate for local development only.
set -euo pipefail
umask 077
hap=$(cd "$(dirname "${1:?unsigned HAP}")" && pwd)/$(basename "$1")
python3 "$(dirname "$0")/check.py" "$hap"
studio=${STUDIO:-/Applications/DevEco-Studio.app/Contents}
export PATH="$studio/jbr/Contents/Home/bin:$PATH"
sdk="${OHOS_BASE_SDK_HOME:-$HOME/Library/OpenHarmony/Sdk}/23/toolchains/lib"
work=$(mktemp -d /private/tmp/devprobe-sdk.XXXXXXXX)
cd "$work"
for cert in ca 'root ca'; do
  keytool -exportcert -rfc -keystore "$sdk/OpenHarmony.p12" -storepass 123456 \
    -alias "openharmony application $cert" -file "$cert.cer"
done
python3 - "$sdk" <<'PY'
import json, sys, time, uuid
from pathlib import Path
p = json.loads((Path(sys.argv[1])/'UnsgnedReleasedProfileTemplate.json').read_text())
if p['bundle-info']['apl'] != 'normal':
    raise SystemExit('Expected standard application profile')
p['bundle-info']['bundle-name'] = 'org.panther.devprobe'
Path('chain.cer').write_text(p['bundle-info']['distribution-certificate'].strip()+chr(10)+Path('ca.cer').read_text()+Path('root ca.cer').read_text())
p['uuid'] = str(uuid.uuid4())
now = int(time.time())
p['validity'] = {'not-before': now-300, 'not-after': now+30*86400}
p['acls']['allowed-acls'] = []
p['permissions']['restricted-permissions'] = []
Path('profile.json').write_text(json.dumps(p))
PY
sign() { java -jar "$sdk/hap-sign-tool.jar" "$@"; }
opts=(-mode localSign -keyPwd 123456 -keystorePwd 123456 -keystoreFile "$sdk/OpenHarmony.p12" -signAlg SHA256withECDSA)
sign sign-profile "${opts[@]}" -keyAlias 'openharmony application profile release' \
  -profileCertFile "$sdk/OpenHarmonyProfileRelease.pem" -inFile profile.json -outFile profile.p7b
sign sign-app "${opts[@]}" -keyAlias 'openharmony application release' -appCertFile chain.cer \
  -profileFile profile.p7b -inFile "$hap" -outFile devprobe.hap
sign verify-app -inFile devprobe.hap -outCertChain verified.cer -outProfile verified.p7b
echo "$work/devprobe.hap"
