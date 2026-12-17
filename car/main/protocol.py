import struct

# =====================================================
#  ESP-NOW message: hand -> car
#  This file must be IDENTICAL in both projects.
# =====================================================

CAR_MSG_MAGIC = 0xC5
CAR_MSG_SIZE = 4

# magic (uint8), left (int8), right (int8), seq (uint8)
_FORMAT = '<BbbB'


def pack_msg(left, right, seq):
    """Pack a CarMsg into a 4-byte bytes object."""
    return struct.pack(_FORMAT, CAR_MSG_MAGIC, left, right, seq & 0xFF)


def unpack_msg(data):
    """Unpack 4 bytes into (magic, left, right, seq)."""
    return struct.unpack(_FORMAT, data)
