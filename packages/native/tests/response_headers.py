# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Independent wire oracle for the plaintext HTTP/2 tests (libnghttp2)."""
from ctypes import (CDLL, POINTER, Structure, byref, c_int, c_size_t, c_ssize_t,
                    c_ubyte, c_void_p, string_at)
from ctypes.util import find_library


class Header(Structure):
    _fields_ = [('name', c_void_p), ('value', c_void_p), ('namelen', c_size_t),
                ('valuelen', c_size_t), ('flags', c_ubyte)]


class Inflater:
    def __init__(self):
        name = find_library('nghttp2')
        if not name:
            raise RuntimeError('the wire correctness test requires libnghttp2')
        self.lib = CDLL(name)
        self.lib.nghttp2_hd_inflate_new.argtypes = [POINTER(c_void_p)]
        self.lib.nghttp2_hd_inflate_hd2.argtypes = [
            c_void_p, POINTER(Header), POINTER(c_int), POINTER(c_ubyte), c_size_t, c_int]
        self.lib.nghttp2_hd_inflate_hd2.restype = c_ssize_t
        self.lib.nghttp2_hd_inflate_end_headers.argtypes = [c_void_p]
        self.lib.nghttp2_hd_inflate_change_table_size.argtypes = [c_void_p, c_size_t]
        self.lib.nghttp2_hd_inflate_del.argtypes = [c_void_p]
        self.lib.nghttp2_hd_inflate_del.restype = None
        self.state = c_void_p()
        if self.lib.nghttp2_hd_inflate_new(byref(self.state)) != 0:
            raise MemoryError('HPACK inflater allocation')

    def limit(self, capacity):
        assert self.lib.nghttp2_hd_inflate_change_table_size(self.state, capacity) == 0

    def decode(self, payload):
        fields = []
        self.last_field_flags = []
        pos = 0
        while True:
            nv, flags = Header(), c_int()
            data = (c_ubyte * (len(payload) - pos)).from_buffer_copy(payload[pos:])
            size = self.lib.nghttp2_hd_inflate_hd2(
                self.state, byref(nv), byref(flags), data, len(data), 1)
            assert 0 <= size <= len(data), ('invalid HPACK response wire', size, payload.hex())
            pos += size
            if flags.value & 2:
                fields.append((string_at(nv.name, nv.namelen), string_at(nv.value, nv.valuelen)))
                self.last_field_flags.append((fields[-1][0], nv.flags))
            if flags.value & 1:
                assert pos == len(payload) and self.lib.nghttp2_hd_inflate_end_headers(self.state) == 0
                return fields
            assert size or flags.value & 2, 'incomplete HPACK block'

    def close(self):
        self.lib.nghttp2_hd_inflate_del(self.state)
