# coding:utf-8
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import requests

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / 'app'))

from common.ai.llm_client import ModelError, ModelOptions, requestCompletion
from common.ai.playlist_service import prepareRequest, validateResult
from common.database.entity import SongInfo


class TestAIPlaylistService(TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def song(self, filename, **fields):
        file = self.folder / filename
        file.touch()
        return SongInfo(file=str(file), **fields)

    def test_filters_local_candidates_and_limits_metadata(self):
        song = self.song('first.mp3', title='Same title', singer=str(self.folder), duration=120)
        same_title = self.song('second.mp3', title='Same title')
        duplicate = SongInfo(file=str(self.folder) + os.sep + '.' + os.sep + 'first.mp3')
        request = prepareRequest(
            '5 songs; sample-token; 路径' + song.file,
            [song, duplicate, same_title, SongInfo(file='https://example.invalid/file'),
             SongInfo(file=str(self.folder / 'missing.mp3'))], 80, 'sample-token'
        )
        self.assertEqual(list(request.candidates.values()), [song, same_title])
        content = request.messages[1]['content']
        self.assertNotIn(str(self.folder), content)
        self.assertNotIn('first.mp3', content)
        self.assertNotIn('sample-token', content)
        payload = json.loads(content)
        self.assertEqual(payload['song_count'], 2)
        self.assertEqual(set(payload['candidates'][0]),
                         {'id', 'title', 'singer', 'album', 'genre', 'duration', 'year'})
        self.assertEqual(prepareRequest('10 songs', [], 80).candidates, {})

    def test_limits_large_library_and_prioritizes_matches(self):
        songs = [self.song(f'{index}.mp3', singer='First', genre='Rock')
                 for index in range(150)]
        folk = self.song('folk.mp3', singer='Second', genre='Folk')
        jazz = self.song('jazz.mp3', singer='Third', genre='Jazz')
        request = prepareRequest('适合通勤的八首 Jazz', songs + [folk, jazz], 20)
        self.assertEqual(request.desiredCount, 8)
        self.assertEqual(len(request.candidates), 20)
        self.assertIs(request.candidates[1], jazz)
        self.assertIn(folk, request.candidates.values())

    def test_validates_order_counts_and_expired_files(self):
        songs = [self.song(f'{index}.mp3', duration=60) for index in range(4)]
        request = prepareRequest('2 songs', songs, 80)
        Path(songs[3].file).unlink()
        result = validateResult(self.response([99, True, 4, 3, 3, 1, 2]), request)
        self.assertEqual([item.song for item in result.songs], [songs[2], songs[0]])
        partial = validateResult(self.response([99, 2]), request)
        self.assertEqual(partial.desiredCount, 2)
        self.assertEqual(len(partial.songs), 1)
        self.assertIsNone(validateResult('not JSON', request))
        self.assertIsNone(validateResult('{"playlist_name":"test","songs":null}', request))

    def test_uses_hard_duration_cap_and_preserves_unknowns_without_cap(self):
        songs = [self.song(f'{index}.mp3', duration=duration)
                 for index, duration in enumerate((80, 65, None, 25))]
        request = prepareRequest('总时长不超过两分钟', songs, 80)
        self.assertEqual(request.maximumSeconds, 120)
        self.assertNotIn(songs[2], request.candidates.values())
        result = validateResult(self.response([1, 2, 3]), request)
        self.assertEqual([item.song for item in result.songs], [songs[0], songs[3]])
        request = prepareRequest('约 1 小时的歌', songs, 80)
        self.assertEqual(request.targetSeconds, 3600)
        self.assertIn(songs[2], request.candidates.values())

    @staticmethod
    def response(ids):
        return json.dumps({'playlist_name': 'Preview', 'songs': [
            {'id': id_, 'reason': 'Metadata match'} for id_ in ids
        ]})


class TestLLMClient(TestCase):
    def setUp(self):
        self.options = ModelOptions('https://example.invalid/v1/', 'model', 45, True, 'sample-token')
        patcher = patch('common.ai.llm_client.requests.Session')
        self.session = patcher.start().return_value.__enter__.return_value
        self.addCleanup(patcher.stop)
        self.response = self.session.post.return_value.__enter__.return_value
        self.response.status_code = 200

    def test_success_and_request_options(self):
        self.response.iter_content.return_value = [b'{"choices":[{"message":{"content":"{}"}}]}']
        self.assertEqual(requestCompletion(self.options, []), '{}')
        args, kwargs = self.session.post.call_args
        self.assertEqual(args[0], 'https://example.invalid/v1/chat/completions')
        self.assertEqual(kwargs['headers'], {'Authorization': 'Bearer sample-token'})
        self.assertEqual(kwargs['json']['response_format'], {'type': 'json_object'})
        self.assertNotIn('sample-token', json.dumps(kwargs['json']))
        self.assertEqual(kwargs['timeout'], (10, 45))
        self.assertFalse(kwargs['allow_redirects'])

    def test_fails_without_exposing_provider_errors(self):
        for status, code in ((302, 'http'), (401, 'auth'), (403, 'auth'),
                             (429, 'rate'), (503, 'server')):
            with self.subTest(status=status):
                self.response.status_code = status
                with self.assertRaisesRegex(ModelError, '^' + code + '$'):
                    requestCompletion(self.options, [])

        self.response.status_code = 200
        self.response.iter_content.return_value = [b'{"unexpected":"sample-token"}']
        with self.assertRaisesRegex(ModelError, '^response$'):
            requestCompletion(self.options, [])
        self.session.post.side_effect = requests.Timeout('sample-token')
        with self.assertRaisesRegex(ModelError, '^timeout$'):
            requestCompletion(self.options, [])

    def test_configuration_and_cancellation(self):
        with self.assertRaisesRegex(ModelError, '^configuration$'):
            ModelOptions('http://example.invalid/v1', 'model', 45, False).endpoint()
        with self.assertRaisesRegex(ModelError, '^configuration$'):
            ModelOptions('https://user:secret@example.invalid/v1', 'model', 45, False).endpoint()
        local = ModelOptions('http://127.0.0.1:9876/v1', 'model', 45, False)
        self.response.iter_content.return_value = [b'{"choices":[{"message":{"content":"{}"}}]}']
        self.assertEqual(requestCompletion(local, []), '{}')
        self.assertFalse(self.session.trust_env)
        self.assertNotIn('response_format', self.session.post.call_args.kwargs['json'])
        self.session.post.reset_mock()
        with self.assertRaisesRegex(ModelError, '^cancelled$'):
            requestCompletion(self.options, [], lambda: True)
        self.session.post.assert_not_called()
