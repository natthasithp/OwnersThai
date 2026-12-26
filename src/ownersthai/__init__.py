# SPDX-License-Identifier: MIT
"""Thai mail whose charset name is wrong, missing or unknown: bytes and headers in, readable text out, "not sure" when it is not."""
from .reader import Reading, read_bytes, read_filename, read_header, read_part, register_codecs

__all__ = ["Reading", "read_bytes", "read_header", "read_filename", "read_part", "register_codecs"]
__version__ = "0.1.0"
