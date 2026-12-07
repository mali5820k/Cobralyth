"""Connection credit regression; does not open sockets or run throughput."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from h2_client import Client, frame

class Output:
    def __init__(self): self.frames = []
    def sendall(self, value): self.frames.append(value)

class CreditTests(unittest.TestCase):
    def test_credit_is_batched_and_counts_every_consumed_byte(self):
        c = Client.__new__(Client)
        c.socket = Output()
        c.consumed = 0
        c.consume_data(32767)
        self.assertEqual(c.socket.frames, [])
        c.consume_data(13)
        self.assertEqual(c.socket.frames, [frame(8, 0, 0, (32780).to_bytes(4, "big"))])
        self.assertEqual(c.consumed, 0)
        c.consume_data(65535)
        self.assertEqual(c.socket.frames[-1], frame(8, 0, 0, (65535).to_bytes(4, "big")))
        self.assertEqual(c.consumed, 0)

if __name__ == "__main__": unittest.main()
