"""Synthetic MCP tag checks only; no live mode or real Things transport."""
import argparse
import json
import os
from pathlib import Path
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from check_mcp import call, require
from things3_everywhere.diagnostics import SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[1]


async def check(enabled=False, failure=''):
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT/'tests/fake_server.py')], cwd=str(ROOT),
        env={'THINGS_ALLOW_WRITES':'false', 'TEST_ENABLE_FAKE_WRITES':'true' if enabled else 'false',
             'TEST_TAG_FAILURE':failure})
    with anyio.fail_after(30), open(os.devnull, 'w') as stderr:
        async with stdio_client(params, errlog=stderr) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                require(len((await session.list_tools()).tools) == 34)
                info = await call(session, 'things_server_info', {})
                require(info['schema_version'] == SCHEMA_VERSION)
                require(len(info['capabilities']['operation_capabilities']['operations']) == 74)
                request = {'fields':{'title':'Synthetic 雪 tag'}}
                p = await call(session, 'things_create_tag', request)
                require(p['mutated'] is False and p['creation_backend']=='applescript_make_tag')
                require(p['expected_properties']=={'name':'Synthetic 雪 tag','parent_tag_id':None})
                require(p['preflight']['complete'] is True and p['preflight']['scanned_count']==0)
                require(p['execution_blockers']==([] if enabled else ['READ_ONLY']))
                result = await session.call_tool('things_create_tag', {**request,'execution':'execute'})
                body = result.structuredContent
                if not enabled:
                    require(result.isError and body['error']['code']=='READ_ONLY')
                elif failure:
                    require(result.isError)
                    require(body['error']['outcome']==('unknown' if failure=='timeout' else 'accepted_unverified'))
                    if failure=='mismatch':require(body['error']['id']=='wrong-tag')
                else:
                    require(not result.isError and body['outcome']=='verified')
                    require(body['id']=='created-tag' and body['tag']['class_code']=='tstg')
                    require(body['tag']['parent_tag_id'] is None and body['tag']['typed_matches']==1)
                    duplicate = await call(session, 'things_create_tag', request)
                    require(duplicate['execution_blockers']==['TAG_NAME_EXISTS'])
                    collision = await call(session, 'things_create_tag', {'fields':{'title':'SYNTHETIC 雪 TAG'}})
                    require(collision['execution_blockers']==['TAG_NAME_AMBIGUOUS'])
                for request in ({'fields':{'title':'A,B'}},{'fields':{'title':' Tag'}},
                                {'fields':{'title':'x','parent_tag_id':'parent'}},
                                {'fields':{'title':'x'},'parent_tag_id':'parent'}):
                    require((await session.call_tool('things_create_tag',request)).isError)


async def run():
    report={'source':'synthetic','status':'FAIL','schema_version':SCHEMA_VERSION,'tools':34,'operations':74,
            'real_creation_attempts':0,'real_callbacks':0,'real_ui_actions':0}
    try:
        await check()
        await check(True)
        await check(True,'timeout')
        await check(True,'mismatch')
        report.update(status='PASS',typed_tag=True,duplicates_blocked=True,uncertainty_no_retry=True)
    except Exception:
        report['error_code']='CHECK_FAILED'
    print(json.dumps(report,sort_keys=True))
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fake',action='store_true',required=True)
    parser.parse_args()
    raise SystemExit(anyio.run(run))
