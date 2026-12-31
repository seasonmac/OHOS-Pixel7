#!/bin/sh
# Run on the device in the directory of the test executables, with the
# system dispatcher and no LD_LIBRARY_PATH override.
set -eu
test -z "${LD_LIBRARY_PATH:-}"
for mode in regular resize late; do
  program=$mode
  if [ "$mode" = regular ]; then program=window; fi
  for api in "" es2; do
    echo "test=$mode full${api:+ $api}"
    result=0
    timeout 25 "./$program" full $api || result=$?
    echo "rc=$result"
    test "$result" = 0
  done
done
