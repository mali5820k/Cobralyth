# Running a serial client as a child process

The v1.1.0 Linux SDK supplies `DuplexChild`. The supervisor owns the terminal. Its child opens the input and output endpoints through `/proc/self/fd/3` and `/proc/self/fd/4`. It never takes ownership of the terminal. This requires Linux pidfds and a mounted procfs. No compiler patch or system install is needed.

From the clyth-serial repository with the extracted SDK on PATH, run

```sh
clyth build tests/duplex/serial-session.clyth -o serial-session
clyth build tests/duplex/client.clyth -o client
python3 -B tests/duplex/check-supervisor.py --session ./serial-session --client ./client --out supervisor-results
```

The test creates private pseudo-terminals and checks byte order, partial traffic, child status, signal handling and terminal restoration. It does not select a physical device. Read `supervisor-results/qualification.json` for the individual outcomes.
