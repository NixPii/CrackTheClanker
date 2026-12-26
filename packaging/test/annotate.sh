#!/bin/sh
# Run a command, keep its output in build/evidence, and publish the end of it as an annotation.
#   packaging/test/annotate.sh NAME COMMAND...
name=$1
shift
mkdir -p build/evidence
"$@" > "build/evidence/$name.txt" 2>&1
code=$?
cat "build/evidence/$name.txt"
kind=notice
[ $code = 0 ] || kind=error
text=$(tail -c 3000 "build/evidence/$name.txt" | sed 's/%/%25/g' | awk '{printf "%s%%0A", $0}')
echo "::$kind title=$name - exit code $code::$text"
exit $code
