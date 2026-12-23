#!/bin/bash
# client.sh "COMMAND": on x0, a customer's machine outside the cluster, with src/ and the house key at hand
cd "$(dirname "$0")"; COPYFILE_DISABLE=1 tar czf - -C ../src try.py load100.py bench100.py demo.py report.py day.tsv sizes.tsv | ssh -F ssh.conf c0 'cat > ~/cl.tgz; ssh 10.10.0.30 "tar xzf - --warning=no-unknown-keyword" < ~/cl.tgz; ssh 10.10.0.30 "umask 077; cat > house.env" < ~/house.env'; ssh -F ssh.conf c0 "ssh 10.10.0.30 'set -a; . ./house.env; $1'"
