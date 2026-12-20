# coding:utf-8
import json
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import requests
from requests.packages.urllib3.exceptions import ReadTimeoutError


LOCAL_HOSTS = ('localhost', '127.0.0.1', '::1')


class ModelError(Exception):
    """ User-facing error code. Provider responses are never included. """


@dataclass(frozen=True)
class ModelOptions:
    baseUrl: str
    model: str
    timeout: int
    jsonMode: bool
    apiKey: str = field(default='', repr=False)

    def endpoint(self, requireKey=True):
        if not isinstance(self.baseUrl, str) or not isinstance(self.model, str):
            raise ModelError('configuration')
        try:
            url = urlsplit(self.baseUrl)
            port = url.port
        except ValueError:
            raise ModelError('configuration') from None

        local = url.hostname in LOCAL_HOSTS
        if (not self.model.strip() or not url.hostname or
                url.username is not None or url.password is not None or url.query or url.fragment or
                any(char.isspace() for char in self.baseUrl) or '\\' in self.baseUrl or
                port == 0 or url.scheme not in (('https', 'http') if local else ('https',)) or
                (requireKey and not local and not self.apiKey) or
                any(char in self.apiKey for char in '\r\n') or
                (self.apiKey and (self.apiKey in self.baseUrl or self.apiKey in self.model))):
            raise ModelError('configuration')
        return self.baseUrl.rstrip('/') + '/chat/completions', local


def requestCompletion(options, messages, interrupted=lambda: False):
    if interrupted():
        raise ModelError('cancelled')
    endpoint, local = options.endpoint()
    headers = {'Authorization': 'Bearer ' + options.apiKey} if options.apiKey else {}
    payload = {'model': options.model, 'messages': messages}
    if options.jsonMode:
        payload['response_format'] = {'type': 'json_object'}

    deadline = time.monotonic() + 10 + options.timeout
    try:
        with requests.Session() as session:
            if local:
                session.trust_env = False
            with session.post(endpoint, headers=headers, json=payload,
                              timeout=(10, options.timeout), allow_redirects=False,
                              stream=True) as response:
                status = response.status_code
                if status in (401, 403):
                    raise ModelError('auth')
                if status == 429:
                    raise ModelError('rate')
                if status >= 500:
                    raise ModelError('server')
                if not 200 <= status < 300:
                    raise ModelError('http')

                data = bytearray()
                for chunk in response.iter_content(4096):
                    if interrupted():
                        raise ModelError('cancelled')
                    if time.monotonic() > deadline:
                        raise ModelError('timeout')
                    data.extend(chunk)
                    if len(data) > 1024 * 1024:
                        raise ModelError('response')
    except requests.Timeout:
        raise ModelError('timeout') from None
    except requests.ConnectionError as error:
        # requests wraps some read timeouts while consuming a streamed response.
        timeout = error.args and isinstance(error.args[0], ReadTimeoutError)
        code = 'timeout' if timeout else 'network'
        raise ModelError(code) from None
    except (requests.RequestException, UnicodeError, ValueError):
        raise ModelError('network') from None

    try:
        content = json.loads(data)['choices'][0]['message']['content']
        if isinstance(content, str) and content.strip():
            return content
    except (ValueError, TypeError, KeyError, IndexError, RecursionError):
        pass
    raise ModelError('response')
