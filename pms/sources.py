# -*- coding: utf-8 -*-
"""Pack sources: zip/jar files or unpacked folders."""
import os
import struct
import zlib
import zipfile


class SourceError(Exception):
    pass


class _RawZip:
    """Central-directory driven zip reader that tolerates local headers with empty names."""

    def __init__(self, path):
        self.path = path
        self.f = open(path, 'rb')
        self.f.seek(0, 2)
        size = self.f.tell()
        tail_len = min(size, 66000)
        self.f.seek(size - tail_len)
        tail = self.f.read(tail_len)
        eocd = tail.rfind(b'PK\x05\x06')
        if eocd < 0:
            raise SourceError('not a zip file')
        (_, _, _, _, total, cd_size, cd_off, _) = struct.unpack('<IHHHHIIH', tail[eocd:eocd + 22])
        if total == 0xFFFF or cd_off == 0xFFFFFFFF:
            loc = tail.rfind(b'PK\x06\x07')
            if loc < 0:
                raise SourceError('zip64 locator missing')
            z64off = struct.unpack('<Q', tail[loc + 8:loc + 16])[0]
            self.f.seek(z64off)
            z64 = self.f.read(56)
            if z64[:4] != b'PK\x06\x06':
                raise SourceError('zip64 eocd missing')
            total, cd_size, cd_off = struct.unpack('<QQQ', z64[32:56])
        self.f.seek(cd_off)
        cd = self.f.read(cd_size)
        pos = 0
        self.entries = {}
        self.names = []
        for _ in range(total):
            if cd[pos:pos + 4] != b'PK\x01\x02':
                break
            (vm, vn, flag, method, mt, md, crc, csize, usize, nl, el, cl,
             disk, iattr, eattr, lho) = struct.unpack('<HHHHHHIIIHHHHHII', cd[pos + 4:pos + 46])
            raw_name = cd[pos + 46:pos + 46 + nl]
            name = raw_name.decode('utf-8' if flag & 0x800 else 'cp437', 'replace').replace('\\', '/')
            self.entries[name] = (method, csize, usize, lho, flag)
            self.names.append(name)
            pos += 46 + nl + el + cl

    def read(self, name):
        method, csize, usize, lho, flag = self.entries[name]
        self.f.seek(lho)
        head = self.f.read(30)
        nl, el = struct.unpack('<HH', head[26:30])
        self.f.seek(lho + 30 + nl + el)
        raw = self.f.read(csize)
        if method == 0:
            return raw
        if method == 8:
            return zlib.decompress(raw, -15)
        if method == 12:
            return zlib.decompress(raw)
        raise SourceError('unsupported zip method %s' % method)

    def close(self):
        try:
            self.f.close()
        except Exception:
            pass


class Pack:
    """A resource pack: zip/jar file or folder."""

    def __init__(self, name, path):
        self.name = name
        self.path = path
        self.is_dir = os.path.isdir(path)
        self._names = None
        self._zip = None
        self._set = None
        self.description = ''

    def _load(self):
        if self._names is not None:
            return
        if self.is_dir:
            names = []
            root = self.path
            for base, dirs, files in os.walk(root):
                dirs.sort()
                for f in files:
                    full = os.path.join(base, f)
                    rel = os.path.relpath(full, root).replace('\\', '/')
                    names.append(rel)
            self._names = names
            self._set = set(names)
        else:
            z = None
            try:
                z = zipfile.ZipFile(self.path)
                names = [n.replace('\\', '/') for n in z.namelist()]
                # verify readability quickly with pack.mcmeta if present
                if 'pack.mcmeta' in names:
                    try:
                        z.read('pack.mcmeta')
                    except Exception:
                        z.close()
                        z = None
                if z is None:
                    raise ValueError('bad local headers')
            except Exception:
                try:
                    if z is not None:
                        z.close()
                except Exception:
                    pass
                z = _RawZip(self.path)
                names = z.names
            self._zip = z
            self._names = names
            self._set = set(names)
        # description
        try:
            if 'pack.mcmeta' in self._set:
                import json
                d = json.loads(self.read('pack.mcmeta').decode('utf-8', 'replace'))
                desc = (d.get('pack') or {}).get('description', '')
                if isinstance(desc, dict):
                    desc = desc.get('text', '')
                self.description = str(desc)
        except Exception:
            self.description = ''

    @property
    def names(self):
        self._load()
        return self._names

    def has(self, name):
        self._load()
        return name in self._set

    def read(self, name):
        self._load()
        if self.is_dir:
            with open(os.path.join(self.path, name), 'rb') as f:
                return f.read()
        if self._zip is not None and not isinstance(self._zip, _RawZip):
            return self._zip.read(name)
        return self._zip.read(name)

    def close(self):
        try:
            if self._zip is not None and not self.is_dir:
                self._zip.close()
        except Exception:
            pass


def make_pack(name, path):
    if not os.path.exists(path):
        raise SourceError('file not found: ' + path)
    p = Pack(name, path)
    p._load()
    return p
