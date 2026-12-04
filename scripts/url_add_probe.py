"""Separate experimental one-shot probe. Preview is pure; execution needs approval."""
import json
import os
from pathlib import Path
import subprocess
import sys

from things3_everywhere.cli import PrivateArgumentParser
from things3_everywhere.errors import BridgeError
from things3_everywhere.runtime import live_service
from things3_everywhere.safety import WritePolicy
from things3_everywhere import validation as v
from things3_everywhere.url_creation import AddAttempt, CallbackAddress, LoopbackCallbacks, prepare_add


def prepare(request):
    if type(request) is not dict or set(request) != {'fields', 'destination', 'callback'}:
        raise BridgeError('INVALID_INPUT', 'Provide exactly fields, destination and callback.')
    callback = request['callback']
    if type(callback) is not dict or set(callback) != {'port', 'nonce'}:
        raise BridgeError('INVALID_INPUT', 'Callback requires exactly port and nonce.')
    return prepare_add(request['fields'], request['destination'], CallbackAddress(**callback))


def main():
    parser = PrivateArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--callback-receipt', help='Exclusive private callback receipt file for an approved probe.')
    args = parser.parse_args()
    attempt = None
    callback_stream = None
    callback_written = False

    def preserve_callback(value):
        nonlocal callback_written
        if callback_stream is not None and not callback_written:
            callback_written = True
            callback_stream.write(json.dumps(value, ensure_ascii=True) + '\n')
            callback_stream.flush()
            os.fsync(callback_stream.fileno())

    try:
        raw = sys.stdin.read(100001)
        if len(raw) > 100000:
            raise BridgeError('INVALID_INPUT', 'Request is oversized.')
        request = json.loads(raw)
        prepared = prepare(request)
        policy = WritePolicy.from_env(os.environ)
        if not args.execute:
            result = {'outcome': 'preview', 'url': prepared.url,
                      'fields': prepared.fields, 'destination': request['destination'],
                      'mutated': False, 'listener_started': False,
                      'approval_required': True, 'writes_enabled': policy.enabled}
        else:
            policy.require('execute')
            v.require_creation_support(prepared.fields, request['destination'])
            # the read backend remains AppleScript; validate destination and tags afresh.
            service = live_service(read_only=True)
            service.adapter.prepare_creation(request['destination'], prepared.fields)
            if args.callback_receipt:
                callback_stream = Path(args.callback_receipt).open('x')
                os.fchmod(callback_stream.fileno(), 0o600)
            attempt = AddAttempt(prepared, policy)

            def send(url):
                # request content is stdin data, never executable code or argv.
                process = subprocess.run(['/usr/bin/osascript', str(Path(__file__).with_name('open_add_url.applescript'))],
                                         input=json.dumps({'url': url}).encode(), capture_output=True,
                                         env=dict(os.environ, THINGS_ALLOW_WRITES='true'), timeout=20)
                if process.returncode or process.stdout.strip() != b'dispatched':
                    raise BridgeError('DISPATCH_UNCERTAIN', 'URL dispatch was not confirmed.')

            with LoopbackCallbacks(attempt) as receiver:
                attempt.dispatch_once(send, execution='execute')
                result = receiver.wait().private()
                preserve_callback(result)
            if result.get('id'):
                expected = {'notes': '', 'tags': [], 'deadline': None, 'status': 'open', **prepared.fields}
                try:
                    verified = service._verify_written_task(result['id'], expected, destination=request['destination'])
                    result = {**result, 'outcome': verified['outcome'], 'readback_verified': True}
                except BridgeError as error:
                    result = {'error': error.public(), 'callback_event': result['event']}
    except BridgeError as error:
        result = {'error': error.public()}
    except (ValueError, TypeError):
        result = {'error': {'code': 'INVALID_INPUT', 'outcome': 'unknown' if attempt and attempt.dispatched else 'not_attempted', 'retry_safe': False}}
    except Exception:
        # a caller must inspect the private attempt receipt after any uncertain exit.
        result = {'error': {'code': 'UNCONFIRMED', 'outcome': 'unknown' if attempt and attempt.dispatched else 'not_attempted', 'retry_safe': False}}
    if attempt is not None and 'error' in result:
        known = attempt.result
        if known is not None and known.task_id is not None:
            result['error']['id'] = known.task_id
            result['error']['outcome'] = 'accepted_unverified'
        elif attempt.dispatched and result['error'].get('outcome') == 'not_attempted':
            result['error']['outcome'] = 'unknown'
    if callback_stream is not None:
        try:
            if attempt is not None and attempt.result is not None:
                preserve_callback(attempt.result.private())
            callback_stream.close()
        except OSError:
            result['callback_receipt_saved'] = False
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
