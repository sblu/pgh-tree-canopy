"""
Minimal reader for raster datasets stored inside an Esri File Geodatabase.

Why this exists: the rasterio wheels on PyPI are built without the
OpenFileGDB *raster* driver, and this project has no system GDAL. pyogrio's
wheel, however, bundles a full libgdal that does include it. This module
loads that bundled library with ctypes and exposes just enough of the GDAL
C API to read windows of a single-band byte raster.

Only used by 00_export_canopy_raster.py; every later step reads the GeoTIFF
that script writes.
"""

import ctypes as C
import glob
import os

import numpy as np
import pyogrio

_GDAL = None


def _gdal():
    global _GDAL
    if _GDAL is not None:
        return _GDAL
    libs_dir = os.path.join(os.path.dirname(os.path.dirname(pyogrio.__file__)), "pyogrio.libs")
    candidates = glob.glob(os.path.join(libs_dir, "libgdal*.so*"))
    if not candidates:
        raise RuntimeError(f"Bundled libgdal not found under {libs_dir}")
    g = C.CDLL(candidates[0])
    g.GDALAllRegister()
    g.GDALOpenEx.restype = C.c_void_p
    g.GDALOpenEx.argtypes = [C.c_char_p, C.c_uint, C.c_void_p, C.c_void_p, C.c_void_p]
    g.GDALGetRasterBand.restype = C.c_void_p
    g.GDALGetRasterBand.argtypes = [C.c_void_p, C.c_int]
    for fn in ("GDALGetRasterXSize", "GDALGetRasterYSize", "GDALGetRasterCount"):
        getattr(g, fn).argtypes = [C.c_void_p]
    g.GDALGetGeoTransform.argtypes = [C.c_void_p, C.POINTER(C.c_double)]
    g.GDALRasterIO.argtypes = (
        [C.c_void_p, C.c_int] + [C.c_int] * 4 + [C.c_void_p] + [C.c_int] * 5
    )
    g.CPLGetLastErrorMsg.restype = C.c_char_p
    _GDAL = g
    return g


class GdbRaster:
    """A raster dataset inside a File Geodatabase (read-only, band 1, uint8)."""

    def __init__(self, gdb_path, name):
        g = _gdal()
        self.name = name
        self._ds = g.GDALOpenEx(f'OpenFileGDB:"{gdb_path}":{name}'.encode(), 0, None, None, None)
        if not self._ds:
            raise IOError(f"Cannot open raster {name}: {g.CPLGetLastErrorMsg().decode()}")
        self.width = g.GDALGetRasterXSize(self._ds)
        self.height = g.GDALGetRasterYSize(self._ds)
        gt = (C.c_double * 6)()
        g.GDALGetGeoTransform(self._ds, gt)
        self.geotransform = tuple(gt)  # (x_origin, px_w, 0, y_origin, 0, -px_h)

    def read(self, col_off, row_off, width, height):
        """Read a window of band 1 as uint8. The window must be in bounds."""
        g = _gdal()
        out = np.empty((height, width), np.uint8)
        err = g.GDALRasterIO(
            g.GDALGetRasterBand(self._ds, 1), 0,          # GF_Read
            col_off, row_off, width, height,
            out.ctypes.data, width, height, 1,            # GDT_Byte
            0, 0,
        )
        if err:
            raise IOError(f"Read failed on {self.name}: {g.CPLGetLastErrorMsg().decode()}")
        return out

    def read_boundless(self, col_off, row_off, width, height):
        """Like read(), but pixels outside the raster are returned as 0."""
        out = np.zeros((height, width), np.uint8)
        c0, r0 = max(col_off, 0), max(row_off, 0)
        c1, r1 = min(col_off + width, self.width), min(row_off + height, self.height)
        if c1 > c0 and r1 > r0:
            out[r0 - row_off:r1 - row_off, c0 - col_off:c1 - col_off] = self.read(c0, r0, c1 - c0, r1 - r0)
        return out
