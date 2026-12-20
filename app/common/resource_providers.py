"""Resource adapters. Only track metadata crosses the network boundary."""
import json
import math
import re
import sys
import time
import unicodedata
from urllib.parse import urlparse

import requests

IMAGE_LIMIT = 6 * 1024 * 1024


class Cancelled(Exception):
    pass


class Client:
    def __init__(self, stop):
        self.stop = stop
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': 'GrooveDesktop/1.0 (local music player)'})
        self.last = {}

    def check(self):
        if self.stop.is_set():
            raise Cancelled()

    def fetch(self, url, params=None, image=False):
        self.check()
        host = urlparse(url).hostname
        interval = 1.1 if host == 'musicbrainz.org' else .4
        if self.stop.wait(max(0, self.last.get(host, 0) + interval - time.monotonic())):
            raise Cancelled()
        self.last[host] = time.monotonic()
        # Windows can advertise the same HTTP CONNECT proxy as https:// for TLS URLs.
        proxies = {}
        if sys.platform == 'win32':
            settings = requests.utils.get_environ_proxies(url)
            http, https = settings.get('http', ''), settings.get('https', '')
            if http.startswith('http://') and https == 'https://' + http[7:]:
                proxies['https'] = http
        limit = IMAGE_LIMIT if image else 3 * 1024 * 1024
        with self.session.get(url, params=params, proxies=proxies, stream=True,
                              timeout=(4, 7)) as response:
            response.raise_for_status()
            if image and response.headers.get('Content-Type', '').split(';')[0].lower() not in (
                    'image/jpeg', 'image/png'):
                raise ValueError('封面类型不支持')
            data = bytearray()
            for chunk in response.iter_content(32768):
                self.check()
                if time.monotonic() - self.last[host] > 25:
                    raise requests.Timeout()
                data.extend(chunk)
                if len(data) > limit:
                    raise ValueError('资源过大')
            return bytes(data) if image else json.loads(data)


def norm(value):
    return re.sub(r'[\s\W_]+', '', unicodedata.normalize('NFKC', value or '').casefold())


def choose(song, candidates):
    """Require matching identity. Reject different editions and ambiguous ties."""
    title, singer, album = map(norm, (song.title, song.singer, song.album))
    if not title or not singer or singer in ('unknownartist', '未知歌手', '未知艺术家'):
        return
    if album in ('unknownalbum', '未知专辑'):
        album = ''
    matches = []
    for name, artist, record, duration, payload in candidates:
        if not payload or norm(name) != title or norm(artist) != singer:
            continue
        if album and norm(record) != album:
            continue
        delta = abs(float(duration or 0) - song.duration) if song.duration else 0
        if not math.isfinite(delta) or delta > 4 or not (album or song.duration):
            continue
        matches.append((delta, norm(record), payload))
    if matches:
        best = min(row[0] for row in matches)
        tied = [row for row in matches if row[0] == best]
        if all(row[1:] == tied[0][1:] for row in tied):
            return tied[0][2]


class LrcLib:
    def lyric(self, client, song):
        params = {'track_name': song.title, 'artist_name': song.singer}
        if norm(song.album) not in ('', 'unknownalbum', '未知专辑'):
            params['album_name'] = song.album
        rows = client.fetch('https://lrclib.net/api/search', params)
        return choose(song, ((r['trackName'], r['artistName'], r['albumName'],
                              r['duration'], r.get('syncedLyrics')) for r in rows))


def artist_image(client, singer, candidates, domain):
    """Only accept one exact artist identity and a trusted image host."""
    matches = {}
    for name, identity, url in candidates:
        if not identity or not url or name.strip().casefold() != singer.strip().casefold():
            continue
        parsed = urlparse(url)
        if parsed.scheme in ('https', 'http') and (parsed.hostname or '').endswith('.' + domain):
            matches[identity] = parsed._replace(scheme='https').geturl()
    if len(matches) == 1:
        return client.fetch(next(iter(matches.values())), image=True)


class KuwoArtist:
    def avatar(self, client, singer):
        rows = client.fetch('https://search.kuwo.cn/r.s', {
            'all': singer, 'ft': 'artist', 'pn': 0, 'rn': 5,
            'encoding': 'utf8', 'rformat': 'json', 'mobi': 1
        })['abslist']
        return artist_image(client, singer, (
            (r['ARTIST'], r.get('ARTISTID'), r.get('hts_PICPATH')) for r in rows
        ), 'kuwo.cn')


class NetEase:
    def avatar(self, client, singer):
        result = client.fetch('https://music.163.com/api/search/get',
                              {'s': singer, 'type': 100, 'limit': 10})['result']
        return artist_image(client, singer, (
            (r['name'], r.get('id'), r.get('img1v1Url')) for r in result.get('artists', [])
            if r.get('img1v1Id')
        ), 'music.126.net')

    def search(self, client, song):
        result = client.fetch('https://music.163.com/api/search/get',
                              {'s': song.singer + ' ' + song.title, 'type': 1, 'limit': 20})
        if result.get('code') != 200:
            raise ValueError('检索接口不可用')
        return choose(song, ((r['name'], '/'.join(a['name'] for a in r['artists']),
                              r['album']['name'], r['duration']/1000, int(r['id']))
                             for r in result['result'].get('songs', [])))

    def lyric(self, client, song):
        track = self.search(client, song)
        if track:
            row = client.fetch('https://music.163.com/api/song/lyric', {'id': track, 'lv': 1})
            return row.get('lrc', {}).get('lyric')

    def cover(self, client, song):
        track = self.search(client, song)
        if track:
            rows = client.fetch('https://music.163.com/api/song/detail/',
                                {'ids': json.dumps([track])})['songs']
            for row in rows:
                url = row['album'].get('picUrl', '')
                if row['id'] == track and (urlparse(url).hostname or '').endswith('.music.126.net'):
                    return client.fetch('https://' + url.split('://', 1)[1], image=True)


class MusicBrainz:
    def cover(self, client, song):
        def quoted(value):
            return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'

        # The cache and Cover Art Archive both identify covers at album level.
        query = 'releasegroup:' + quoted(song.album) + ' AND artist:' + quoted(song.singer)
        rows = client.fetch('https://musicbrainz.org/ws/2/release-group/',
                            {'query': query, 'fmt': 'json', 'limit': 5})['release-groups']
        candidates = set()
        for row in rows:
            artist = ''.join(a['name'] + a.get('joinphrase', '') for a in row['artist-credit'])
            if norm(artist) == norm(song.singer) and norm(row['title']) == norm(song.album):
                candidates.add(row['id'])
        if len(candidates) != 1:
            return
        group = candidates.pop()
        if re.fullmatch('[0-9a-f-]{36}', group):
            return client.fetch('https://coverartarchive.org/release-group/' + group +
                                '/front-500', image=True)
