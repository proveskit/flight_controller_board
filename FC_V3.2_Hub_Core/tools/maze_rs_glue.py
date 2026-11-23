"""ctypes face of maze_rs (the net stages' A* in Rust; build it with tools/build_maze_rs.sh).

The structures mirror maze_rs/src/lib.rs field for field. maze_route.py owns every value that goes in: this module
knows nothing of the board."""
import ctypes
import os
from ctypes import CFUNCTYPE, POINTER, Structure, c_double, c_int, c_int64, c_uint64, c_void_p

LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maze_rs", "target", "release", "libmaze_rs.dylib")

ABI = 2      # maze_rs/src/lib.rs mz_abi(): the structures below and what their fields mean (2: Search.maxvia)
P3 = c_void_p * 3


class Maps(Structure):
    _fields_ = [("x0", c_double), ("y0", c_double), ("r", c_double), ("g", c_double), ("nx", c_int), ("ny", c_int),
                ("cl", P3), ("cu", P3), ("tk", P3), ("padf", P3), ("ovr", P3), ("slots", P3), ("nogo", P3),
                ("l5keep", c_void_p), ("pow", c_void_p)]


class Tee(Structure):
    _fields_ = [("li", c_int), ("perp", c_int), ("a", c_double * 2), ("e", c_double * 2), ("u", c_double * 2),
                ("reach", c_double), ("m", c_double), ("len", c_double)]


class Land(Structure):
    _fields_ = [("li", c_int), ("d", c_int), ("x0", c_double), ("x1", c_double), ("y0", c_double), ("y1", c_double)]


CB_STOP = CFUNCTYPE(c_int, c_int, c_double, c_double, c_int)
CB_LEG1 = CFUNCTYPE(c_int, c_double, c_double)
CB_LEG3 = CFUNCTYPE(c_int, c_double, c_double, c_double, c_double, c_double, c_double)
CB_PLANE = CFUNCTYPE(c_int, c_double, c_double)
CB_TEE = CFUNCTYPE(c_int, c_int, c_double, c_double)
CB_NECK = CFUNCTYPE(c_int, c_int, c_double, c_double, POINTER(c_double))


class Search(Structure):
    _fields_ = [("ok", c_void_p), ("c", c_int), ("gndc", c_int), ("ex", c_uint64), ("ax", c_double), ("ay", c_double),
                ("layers0", c_void_p), ("n_layers0", c_int), ("d0", c_int), ("force", c_int), ("mv", c_int), ("exr", c_double),
                ("bx", c_int * 4), ("max_nodes", c_int64),
                ("gc", c_void_p), ("n_gc", c_int), ("gz", c_void_p), ("n_gz", c_int),
                ("rects", c_void_p), ("n_rects", c_int), ("ex_rects", c_void_p), ("n_ex_rects", c_int),
                ("ban", c_void_p), ("n_ban", c_int), ("lay", c_void_p), ("n_lay", c_int), ("lcost", c_double * 3),
                ("tees", c_void_p), ("n_tees", c_int), ("lands", c_void_p), ("n_lands", c_int),
                ("holes", c_void_p), ("n_holes", c_int), ("bars", c_void_p), ("n_bars", c_int),
                ("held", c_void_p), ("n_held", c_int), ("vring", c_void_p), ("n_vring", c_int), ("pring", c_void_p), ("n_pring", c_int),
                ("has_plane", c_int), ("has_stop", c_int), ("vias", c_int), ("novia", c_int), ("minrun", c_int), ("maxvia", c_int), ("pitch", c_int * 4),
                ("turn", c_double), ("stub", c_double), ("via_cost", c_double), ("l5_cost", c_double), ("near_own", c_double),
                ("slot_own", c_double), ("row_narrow", c_double), ("hw", c_double), ("via_sep", c_double), ("via_dr2", c_double),
                ("hole_clr", c_double),
                ("cb_stop", CB_STOP), ("cb_leg1", CB_LEG1), ("cb_leg3", CB_LEG3), ("cb_plane", CB_PLANE), ("cb_tee", CB_TEE),
                ("cb_neck", CB_NECK),
                ("nodes", c_int64), ("closest_set", c_int), ("closest_li", c_int), ("closest_h", c_double), ("closest_x", c_double),
                ("closest_y", c_double), ("fin_kind", c_int), ("fin_ref", c_int), ("chain_len", c_int)]


def load():
    """The library, or None when it has not been built. A library built from another lib.rs is refused."""
    if not os.path.exists(LIB):
        return None
    lib = ctypes.CDLL(LIB)
    if getattr(lib, "mz_abi", lambda: 0)() != ABI:
        raise RuntimeError("%s was built from another maze_rs/src/lib.rs: run tools/build_maze_rs.sh" % LIB)
    lib.mz_set_maps.argtypes = [POINTER(Maps)]
    lib.mz_set_maps.restype = None
    lib.mz_slot_nets.argtypes = [c_int, c_void_p, c_int]
    lib.mz_okmap_new.argtypes = [c_int, c_void_p, c_int, c_uint64]
    lib.mz_okmap_new.restype = c_void_p
    lib.mz_okmap_free.argtypes = [c_void_p]
    lib.mz_okmap_free.restype = None
    lib.mz_ok.argtypes = [c_void_p, c_int, c_int]
    lib.mz_n_search.argtypes = [POINTER(Search)]
    lib.mz_chain.argtypes = [c_void_p]
    lib.mz_chain.restype = None
    lib.mz_test_hypot.argtypes = [c_double, c_double]
    lib.mz_test_hypot.restype = c_double
    lib.mz_test_sq.argtypes = [c_double]
    lib.mz_test_sq.restype = c_double
    lib.mz_test_k.argtypes = [c_double, c_double]
    return lib


def addr(buf):
    """Address of a bytearray's or an array's storage (neither is resized while the router runs)."""
    if isinstance(buf, bytearray):
        return ctypes.addressof(ctypes.c_char.from_buffer(buf))
    return buf.buffer_info()[0]


# the C library's pow, the one CPython's ** calls: x ** 2 is not x * x in the last bit
LIBM_POW = ctypes.cast(ctypes.CDLL(None).pow, c_void_p).value
