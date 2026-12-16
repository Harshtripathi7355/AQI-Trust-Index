"""PySpark worker entry point with an explicit final flush (spark.python.worker.module).

PySpark 3.5's worker (`python -m pyspark.worker`) writes its last bytes (results, accumulator
updates, END_OF_STREAM) into a buffered socket file and returns without flushing it, relying on
garbage collection at interpreter shutdown. On Python 3.12 / Windows the socket is torn down
first, the late flush fails with WinError 10038, and the JVM reports "Python worker exited
unexpectedly (crashed)". Diagnosed in docs/adr/0001-local-spark-on-windows.md.

This module runs the unchanged `pyspark.worker.main` and flushes before exiting.
"""

from __future__ import annotations

import os

from pyspark.java_gateway import local_connect_and_auth
from pyspark.serializers import write_int
from pyspark.worker import main

if __name__ == "__main__":
    java_port = int(os.environ["PYTHON_WORKER_FACTORY_PORT"])
    auth_secret = os.environ["PYTHON_WORKER_FACTORY_SECRET"]
    sock_file, sock = local_connect_and_auth(java_port, auth_secret)
    write_int(os.getpid(), sock_file)
    sock_file.flush()
    try:
        main(sock_file, sock_file)
    finally:
        sock_file.flush()
        sock.close()
