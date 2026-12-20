"""Two queue back ends behind one small interface.

QUEUE_BACKEND=servicebus (Azure): no password, the pod signs in with its workload identity.
    QUEUE_SUFFIX (for example -dev) is added to every queue name, so dev and prod never share a queue.
QUEUE_BACKEND=postgres   (your PC): a table stands in for the queue.
A message that keeps failing is moved aside (dead letter) after MAX_ATTEMPTS.
"""
import json
import logging
import os
import threading

MAX_ATTEMPTS = 5


class PostgresQueue:
    def __init__(self, pool):
        self.pool = pool

    def send(self, queue: str, message: dict, conn=None) -> None:
        """Pass conn to send inside your transaction. Never take a second pool connection while holding one."""
        sql = "INSERT INTO local_queue (queue, body) VALUES (%s, %s)"
        if conn is not None:
            conn.execute(sql, (queue, json.dumps(message)))
            return
        with self.pool.connection() as c:
            c.execute(sql, (queue, json.dumps(message)))

    def receive_one(self, queue: str, handler) -> bool:
        """Run handler on one message. Returns False if the queue was empty."""
        with self.pool.connection() as c:
            row = c.execute(
                "UPDATE local_queue SET attempts = attempts + 1, visible_at = now() + interval '30 seconds' "
                "WHERE id = (SELECT id FROM local_queue WHERE queue = %s AND visible_at <= now() "
                "ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING *", (queue,)).fetchone()
        if not row:
            return False
        try:
            handler(json.loads(row["body"]))
        except Exception:
            logging.exception("message %s failed (attempt %s)", row["id"], row["attempts"])
            if row["attempts"] >= MAX_ATTEMPTS:
                with self.pool.connection() as c:
                    c.execute("UPDATE local_queue SET queue = queue || '-dead' WHERE id = %s", (row["id"],))
            return True
        with self.pool.connection() as c:
            c.execute("DELETE FROM local_queue WHERE id = %s", (row["id"],))
        return True


class ServiceBusQueue:
    def __init__(self):
        from azure.identity import DefaultAzureCredential
        from azure.servicebus import ServiceBusClient, ServiceBusMessage

        self._message = ServiceBusMessage
        self.client = ServiceBusClient(os.environ["SERVICEBUS_NAMESPACE"], DefaultAzureCredential())
        self._receivers = {}
        self._senders = {}
        self._send_lock = threading.Lock()  # the SDK objects are not safe to share between threads
        self.suffix = os.getenv("QUEUE_SUFFIX", "")

    def send(self, queue: str, message: dict, conn=None) -> None:
        queue += self.suffix
        with self._send_lock:
            if queue not in self._senders:
                self._senders[queue] = self.client.get_queue_sender(queue)
            self._senders[queue].send_messages(self._message(json.dumps(message)))

    def receive_one(self, queue: str, handler) -> bool:
        queue += self.suffix
        if queue not in self._receivers:
            self._receivers[queue] = self.client.get_queue_receiver(queue)
        receiver = self._receivers[queue]
        messages = receiver.receive_messages(max_message_count=1, max_wait_time=5)
        if not messages:
            return False
        message = messages[0]
        try:
            handler(json.loads(str(message)))
        except Exception:
            logging.exception("message failed (attempt %s)", message.delivery_count)
            receiver.abandon_message(message)  # Service Bus dead-letters it after the max delivery count
            return True
        receiver.complete_message(message)
        return True


def make_queue(pool):
    if os.getenv("QUEUE_BACKEND", "postgres") == "servicebus":
        return ServiceBusQueue()
    return PostgresQueue(pool)
