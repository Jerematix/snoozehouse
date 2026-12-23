#!/bin/bash
# the driver runs on w0, since machines are reached from a worker
cd "$(dirname "$0")"; COPYFILE_DISABLE=1 tar czf - -C .. src | ssh -F ssh.conf ctl 'ssh 10.10.0.20 "mkdir -p ~/fd && tar xzf - -C ~/fd --strip-components=1 --warning=no-unknown-keyword"'
