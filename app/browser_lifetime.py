"""Keep the local server alive only while a browser tab is using it."""
import time


class BrowserLifetime:
    def __init__(self, grace=8, startup_timeout=120, lease_seconds=30, clock=time.monotonic):
        self.clock = clock
        self.grace = grace
        self.lease_seconds = lease_seconds
        self.clients = {}
        self.deadline = clock() + startup_timeout

    def heartbeat(self, client_id):
        # None denotes a live WebSocket, including in a background tab.
        if client_id not in self.clients or self.clients[client_id] is not None:
            self.clients[client_id] = self.clock() + self.lease_seconds
        self.deadline = None

    def connect(self, client_id):
        self.clients[client_id] = None
        self.deadline = None

    def disconnect(self, client_id):
        self.clients.pop(client_id, None)
        if not self.clients and self.deadline is None:
            self.deadline = self.clock() + self.grace

    def should_stop(self):
        now = self.clock()
        for client_id, expiry in list(self.clients.items()):
            if expiry is not None and expiry <= now:
                self.disconnect(client_id)
        return not self.clients and self.deadline is not None and now >= self.deadline
