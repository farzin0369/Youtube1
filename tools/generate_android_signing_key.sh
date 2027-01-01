#!/usr/bin/env bash
set -euo pipefail

KEYSTORE="ghebleh-release.jks"
ALIAS="ghebleh-release"
OUT="ghebleh-release.base64"

command -v keytool >/dev/null 2>&1 || {
  echo "ERROR: keytool not found. Install OpenJDK 17 first."
  exit 1
}

if [[ -e "$KEYSTORE" || -e "$OUT" ]]; then
  echo "ERROR: $KEYSTORE or $OUT already exists. Move it safely before generating a new key."
  exit 1
fi

read -r -s -p "Choose a NEW keystore password (at least 12 characters): " STORE_PASS
echo
read -r -s -p "Repeat keystore password: " STORE_PASS2
echo
[[ "$STORE_PASS" == "$STORE_PASS2" && ${#STORE_PASS} -ge 12 ]] || {
  echo "ERROR: passwords do not match or are shorter than 12 characters."
  exit 1
}

read -r -s -p "Choose a NEW key password (at least 12 characters; may match): " KEY_PASS
echo
read -r -s -p "Repeat key password: " KEY_PASS2
echo
[[ "$KEY_PASS" == "$KEY_PASS2" && ${#KEY_PASS} -ge 12 ]] || {
  echo "ERROR: passwords do not match or are shorter than 12 characters."
  exit 1
}

keytool -genkeypair -v \
  -keystore "$KEYSTORE" \
  -storetype JKS \
  -storepass "$STORE_PASS" \
  -alias "$ALIAS" \
  -keypass "$KEY_PASS" \
  -keyalg RSA -keysize 4096 -validity 10000 \
  -dname "CN=Ghebleh Nemaye Makkeh Iran, OU=Android, O=Azarm, C=IR"

keytool -list -v -keystore "$KEYSTORE" -storepass "$STORE_PASS" -alias "$ALIAS" | grep -E "Alias name:|Valid from:|SHA256:"
if command -v base64 >/dev/null 2>&1; then
  base64 < "$KEYSTORE" | tr -d '\n' > "$OUT"
else
  echo "ERROR: base64 utility not found; keystore created but encoding failed."
  exit 1
fi

echo
echo "Created: $KEYSTORE"
echo "Created: $OUT"
echo "Keep both files private. Do NOT commit or send them in chat."
echo "Add the base64 contents and passwords as GitHub Actions secrets; see docs/ANDROID_RELEASE_SIGNING_FA.md."
