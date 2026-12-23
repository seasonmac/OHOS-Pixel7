#!/bin/sh
# Run in the test executable directory. Each process checks the actual
# returned buffer before validating raw storage and the EGLImage view.
set -eu
test -z "${LD_LIBRARY_PATH:-}"
for layout in RGBA RGBX BGRA BGRX; do
    echo "format=$layout"
    PANTHER_TEST_FORMAT=$layout sh ./test_windows.sh
done
