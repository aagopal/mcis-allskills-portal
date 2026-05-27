"""
MCIS AllSkills Portal — persistent threaded HTTP server with auto-restart.
Runs on 0.0.0.0:808, serving the marketplace directory.
Registered as a Windows Scheduled Task for startup persistence.
"""

import http.server
import socketserver
import os
import sys
import time
import logging
import threading

PORT = 808
DIRECTORY = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(DIRECTORY, "server.log")

# Setup logging
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Serves files from DIRECTORY, handles errors gracefully."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

    def log_message(self, format, *args):
        logging.info(format % args)

    def do_GET(self):
        try:
            super().do_GET()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass  # client disconnected, ignore
        except Exception as e:
            logging.error(f"Error handling GET {self.path}: {e}")

    def do_HEAD(self):
        try:
            super().do_HEAD()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass
        except Exception as e:
            logging.error(f"Error handling HEAD {self.path}: {e}")


class ThreadedHTTPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    """Handle each request in a new thread so concurrent requests don't block."""
    allow_reuse_address = True
    daemon_threads = True


def run_server():
    while True:
        try:
            with ThreadedHTTPServer(("0.0.0.0", PORT), QuietHandler) as httpd:
                logging.info(f"Portal started on 0.0.0.0:{PORT} serving {DIRECTORY} (threaded)")
                print(f"MCIS AllSkills Portal running on http://0.0.0.0:{PORT}")
                httpd.serve_forever()
        except OSError as e:
            if "Address already in use" in str(e) or "10048" in str(e):
                logging.warning(f"Port {PORT} in use, retrying in 5s...")
                time.sleep(5)
            else:
                logging.error(f"OS error: {e}, restarting in 3s...")
                time.sleep(3)
        except KeyboardInterrupt:
            logging.info("Server stopped by user.")
            print("\nServer stopped.")
            sys.exit(0)
        except Exception as e:
            logging.error(f"Unexpected error: {e}, restarting in 3s...")
            time.sleep(3)


if __name__ == "__main__":
    run_server()
