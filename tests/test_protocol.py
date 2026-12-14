"""Tests for the Sphero API v2 framing in protocol.py; no Home Assistant needed."""

import importlib.util
from pathlib import Path
import sys
import unittest

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "sphero_r2d2_ble"
_spec = importlib.util.spec_from_file_location("_r2d2_protocol", COMPONENT / "protocol.py")
protocol = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = protocol
_spec.loader.exec_module(protocol)


class ProtocolTests(unittest.TestCase):
    def test_checksum_is_inverted_low_byte_of_sum(self):
        self.assertEqual(protocol.checksum([0x0A, 0x13, 0x0D, 0x00]), 0xFF - 0x2A)
        self.assertEqual(protocol.checksum([0xFF, 0x01]), 0xFF)

    def test_encode_wake_command(self):
        # FLAGS=0x0A (requests response | activity), DID=0x13, CID=0x0D, SEQ=0.
        self.assertEqual(
            protocol.encode(0x13, 0x0D, 0),
            bytes([0x8D, 0x0A, 0x13, 0x0D, 0x00, 0xD5, 0xD8]),
        )

    def test_encode_escapes_reserved_bytes(self):
        frame = protocol.encode(0x1A, 0x0E, 0x01, bytes([0x8D, 0xAB, 0xD8]))
        body = frame[1:-1]
        self.assertNotIn(0x8D, body)
        self.assertNotIn(0xD8, body)
        self.assertIn(bytes([0xAB, 0x05, 0xAB, 0x23, 0xAB, 0x50]), body)

    def test_round_trip(self):
        for payload in (b"", b"\x00\x07", bytes(range(256))):
            frame = protocol.encode(0x17, 0x05, 0x42, payload)
            packet = protocol.decode(frame[1:-1])
            self.assertEqual(
                (packet.device_id, packet.command_id, packet.sequence, packet.data),
                (0x17, 0x05, 0x42, payload),
            )
            self.assertFalse(packet.is_response)

    def test_decode_response_with_error_code(self):
        body = bytes([0x09, 0x17, 0x05, 0x03, 0x02])
        packet = protocol.decode(body + bytes([protocol.checksum(body)]))
        self.assertTrue(packet.is_response)
        self.assertEqual(packet.error, protocol.ErrorCode.BAD_COMMAND_ID)

    def test_decode_routed_packet(self):
        body = bytes([0x30, 0x12, 0x01, 0x13, 0x1A, 0xFF])
        packet = protocol.decode(body + bytes([protocol.checksum(body)]))
        self.assertEqual((packet.target_id, packet.source_id), (0x12, 0x01))
        self.assertTrue(packet.is_async)

    def test_decode_rejects_bad_frames(self):
        good = bytes([0x00, 0x13, 0x1A, 0xFF])
        good += bytes([protocol.checksum(good)])
        for frame in (
            good[:-1] + bytes([good[-1] ^ 1]),  # checksum
            b"\xab\x99" + good,  # bad escape
            good + b"\xab",  # dangling escape
            b"\x30\xff",  # too short for routed header
            bytes([0x80, 0x13, 0x1A, 0xFF, protocol.checksum([0x80, 0x13, 0x1A, 0xFF])]),
        ):
            with self.assertRaises(protocol.PacketError):
                protocol.decode(frame)

    def test_stream_decoder_handles_fragments_and_resync(self):
        decoder = protocol.StreamDecoder()
        frame = protocol.encode(0x13, 0x0D, 0x05)
        self.assertEqual(decoder.feed(b"\x00\x01" + frame[:3]), [])
        packets = decoder.feed(frame[3:] + frame)
        self.assertEqual([p.sequence for p in packets], [5, 5])
        self.assertEqual(decoder.feed(b"\x8d" + b"\x00" * 2000 + b"\xd8"), [])
        self.assertEqual(len(decoder.feed(frame)), 1)
        self.assertGreater(decoder.dropped, 0)

    def test_sequence_counter_skips_async_sequence(self):
        counter = protocol.SequenceCounter()
        values = [counter.take() for _ in range(600)]
        self.assertNotIn(protocol.SEQ_ASYNC, values)
        self.assertEqual(values[:3], [0, 1, 2])
        self.assertEqual(values[255], 0)

    def test_encode_rejects_out_of_range_fields(self):
        with self.assertRaises(ValueError):
            protocol.encode(0x100, 0, 0)
        with self.assertRaises(ValueError):
            protocol.encode(0x13, 0x0D, 0, flags=protocol.Flags.HAS_TARGET_ID)


if __name__ == "__main__":
    unittest.main()
