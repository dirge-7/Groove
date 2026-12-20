"""Local-first resource completion. No writes to media files or sidecars."""
import io
import json
import logging
import math
import os
from pathlib import Path
import re
import tempfile

import requests
from PIL import Image, UnidentifiedImageError

from common.lyric import Lyric
from common.meta_data.reader import AlbumCoverReader, LyricReader
from common.picture import Avatar, Cover
from common.resource_providers import (Cancelled, Client, IMAGE_LIMIT, KuwoArtist, LrcLib,
                                       MusicBrainz, NetEase, norm)


def parse_lrc(text, duration):
    if not isinstance(text, str) or len(text) > 512000:
        raise ValueError('歌词格式异常')
    lines = {}
    for line in text.splitlines():
        tags = re.findall(r'\[(\d{1,3}):([0-5]\d(?:\.\d{1,3})?)\]', line)
        content = line.rsplit(']', 1)[-1].strip()
        if not tags or not content:
            continue
        for minute, second in tags:
            t = int(minute)*60 + float(second)
            if t > (duration or 86400) + 5:
                raise ValueError('歌词时间超出歌曲长度')
            lines.setdefault(t, []).append(content)
    lyric = Lyric({str(t): lines[t] for t in sorted(lines)})
    if not lyric.isValid():
        raise ValueError('没有有效时间轴')
    return lyric


def image_suffix(data):
    if not data or len(data) > IMAGE_LIMIT:
        raise ValueError('封面大小异常')
    with Image.open(io.BytesIO(data)) as im:
        if im.format not in ('JPEG', 'PNG') or im.width * im.height > 16000000:
            raise ValueError('封面格式或尺寸异常')
        try:
            im.load()
        except OSError as exc:
            raise ValueError('封面解码失败') from exc
        return '.jpg' if im.format == 'JPEG' else '.png'


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    f = tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix='.tmp')
    tmp = Path(f.name)
    try:
        with f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def cached_lyric(path):
    try:
        lyric = Lyric.load(path)
        if (lyric.isValid() and all(math.isfinite(float(t)) and float(t) >= 0 for t in lyric.keys())
                and any(line.strip() for lines in lyric.values() for line in lines)):
            return lyric
    except (OSError, ValueError, TypeError):
        pass


def valid_image(path):
    try:
        if path.is_file() and path.stat().st_size <= IMAGE_LIMIT:
            return image_suffix(path.read_bytes())
    except Exception:
        return False


class Completion:
    def __init__(self, stop, providers=None):
        self.client = Client(stop)
        self.providers = providers if providers is not None else [LrcLib(), MusicBrainz(), KuwoArtist(), NetEase()]

    def local(self, song, kind, target):
        if kind == 'lyric':
            if LyricReader.read(song.file).isValid() or cached_lyric(target):
                return '跳过'
            sidecar = Path(song.file).with_suffix('.lrc')
            if sidecar.is_file() and sidecar.stat().st_size <= 512000:
                try:
                    return self.save(song, kind, target, sidecar.read_text(encoding='utf-8-sig'))
                except ValueError:
                    pass
        else:
            if valid_image(Path(target.path())):
                return '跳过'
            for reader in AlbumCoverReader._readers:
                if reader.canRead(song.file):
                    try:
                        data = reader.read(song.file)
                        if data:
                            image_suffix(data)
                    except Exception:
                        continue
                    if data:
                        return self.save(song, kind, target, data)
            file = Path(song.file)
            for name in (file.stem, 'cover', 'folder'):
                for suffix in ('.jpg', '.png', '.jpeg'):
                    path = file.with_name(name + suffix)
                    if valid_image(path):
                        return self.save(song, kind, target, path.read_bytes())

    def save(self, song, kind, target, data):
        if kind == 'lyric':
            lyric = parse_lrc(data, song.duration)
            if cached_lyric(target):
                return '跳过'
            data = json.dumps(lyric.lyric, ensure_ascii=False).encode()
            path = target
        else:
            suffix = image_suffix(data)
            if valid_image(Path(target.path())):
                return '跳过'
            path = target.folder / ('completed' + suffix)
        self.client.check()
        atomic_write(path, data)
        return '成功'

    def avatar(self, singer):
        self.client.check()
        if norm(singer) in ('', 'unknown', 'unknownartist', '未知歌手', '未知艺术家', '未知歌手名',
                            '未知藝術家', 'variousartists', '群星') or re.search(r'[\\/\r\n]', singer):
            return '跳过'
        target = Avatar(singer)
        if valid_image(Path(target.path())):
            return '跳过'
        return self.lookup(singer, 'avatar', target)

    def complete(self, song, kind):
        if kind == 'avatar':
            return self.avatar(song.singer)
        self.client.check()
        if not Path(song.file).is_file():
            return '文件不存在'
        target = (Lyric.path(song.singer, song.title) if kind == 'lyric'
                  else Cover(song.singer, song.album))
        status = self.local(song, kind, target)
        if status:
            return status
        if any(re.search(r'(?:[A-Za-z]:[\\/]|^/|^\\\\)', field or '')
               for field in (song.title, song.singer, song.album)):
            return '元数据含路径'
        if not norm(song.title) or norm(song.singer) in (
                '', 'unknownartist', '未知歌手', '未知艺术家'):
            return '歌曲信息不足'
        if kind == 'cover' and norm(song.album) in ('', 'unknownalbum', '未知专辑'):
            return '缺少专辑信息'
        return self.lookup(song, kind, target)

    def lookup(self, song, kind, target):
        error = '无可靠匹配'
        for source in self.providers:
            lookup = getattr(source, kind, None)
            if not lookup:
                continue
            self.client.check()
            try:
                data = lookup(self.client, song)
                if data:
                    return self.save(song, kind, target, data)
            except Cancelled:
                raise
            except requests.Timeout:
                error = '请求超时'
            except requests.RequestException:
                error = '网络或接口异常'
            except (KeyError, TypeError, AttributeError, IndexError):
                error = '接口格式异常'
            except (ValueError, Image.DecompressionBombError, UnidentifiedImageError):
                error = '资源格式或时间轴异常'
            except OSError:
                raise
            except Exception:
                logging.exception('Resource provider failed')
                error = '来源异常'
        return error
