#!/bin/sh
# Wrapper for RTK — invokes the pre-installed RTK module directly.
exec node /usr/local/lib/node_modules/rtk/bin/rtk.js "$@"
