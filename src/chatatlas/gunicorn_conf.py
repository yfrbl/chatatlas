import os

bind = "0.0.0.0:" + str(int(os.getenv("CHATATLAS_PORT", "8080")))
workers = 1
worker_class = "gthread"
threads = 6
timeout = 120
graceful_timeout = 60
accesslog = None
forwarded_allow_ips = ""


# Never include private URLs, exception payloads or archive CLI output in container logs.
def post_fork(server, worker):
    with open(os.devnull, "w") as sink:
        for fd in (1, 2):
            os.dup2(sink.fileno(), fd)
