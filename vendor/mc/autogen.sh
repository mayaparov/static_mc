#! /bin/sh
# Run this to generate all the initial makefiles, etc.

aclocal -I ./m4 && autoconf && autoheader && automake