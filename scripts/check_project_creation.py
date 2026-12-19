"""New project MCP integration; --fake is required, never creates real Things data."""
import argparse
from itertools import combinations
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
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT/'tests/fake_server.py')],
        cwd=str(ROOT), env={'THINGS_ALLOW_WRITES': 'false',
                           'TEST_ENABLE_FAKE_WRITES': 'true' if enabled else 'false',
                           'TEST_PROJECT_FAILURE': failure})
    with anyio.fail_after(30), open(os.devnull, 'w') as stderr:
        async with stdio_client(params, errlog=stderr) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                tools=(await session.list_tools()).tools
                require(len(tools)== 33)
                require(any(t.name=='things_create_project' for t in tools))
                info=await call(session,'things_server_info',{})
                require(info['schema_version']==SCHEMA_VERSION=='tranche37d.0')
                require(len(info['capabilities']['operation_capabilities']['operations'])== 73)
                arguments={'fields': {'title':'Synthetic project'}}
                preview=await call(session,'things_create_project',arguments)
                require(preview['outcome']=='preview' and preview['mutated'] is False)
                require(preview['creation_backend']=='things_url_add_project')
                require(preview['execution_blockers']==([] if enabled else ['READ_ONLY']))
                optional={'notes':'Exact 雪\nSecond line &+?#','tags':['Existing'],'deadline':'2032-02-29'}
                profiles=[{'title':'Synthetic project', **{key:optional[key] for key in names}}
                          for length in range(4) for names in combinations(optional,length)]
                for fields in profiles:
                    preview=await call(session,'things_create_project',{'fields':fields})
                    require(preview['normalized_request']=={'fields':fields})
                    require(preview['supported_for_execution'] is True)
                    require(preview['execution_blockers']==([] if enabled else ['READ_ONLY']))
                area=await call(session,'things_create_project',{'fields': {'title':'Other'},'area_id':'area-one'})
                require(area['execution_blockers']==([] if enabled else ['READ_ONLY']))
                optional_area=await call(session,'things_create_project',{'fields': {'title':'Other','notes':''},'area_id':'area-one'})
                require('PROJECT_AREA_UNVERIFIED' in optional_area['execution_blockers'])
                if not failure:
                    area_result=await session.call_tool('things_create_project',{'fields':{'title':'Synthetic Area project'},'area_id':'area-one','execution':'execute'})
                    body=area_result.structuredContent
                    if not enabled:
                        require(area_result.isError and body['error']['code']=='READ_ONLY')
                    else:
                        require(not area_result.isError and body['outcome']=='verified')
                        require(body['project']['area_id']=='area-one')
                        require(body['project']['area_membership']['class_code']=='tsaa')
                        require(body['project']['area_membership']['project_matches']==1)
                        require(body['project']['notes']=='' and body['project']['tags']==[])
                        require(body['project']['deadline'] is None and body['project']['child_count']==0)
                for fields in ([profiles[-1]] if failure else profiles):
                    result=await session.call_tool('things_create_project',{'fields':fields,'execution':'execute'})
                    body=result.structuredContent
                    if not enabled:
                        require(result.isError and body['error']['code']=='READ_ONLY')
                    elif failure:
                        require(result.isError)
                        require(body['error']['outcome']==('unknown' if failure=='timeout' else 'accepted_unverified'))
                        if failure=='mismatch': require(body['error']['id']=='created-one')
                    else:
                        require(not result.isError and body['outcome']=='verified')
                        require(body['id']=='created-one')
                        project=body['project']
                        require(project['typed_matches']==1 and project['class_code']=='tspt')
                        require(project['name']==fields['title'] and project['notes']==fields.get('notes',''))
                        require(set(project['tags'])==set(fields.get('tags',[])))
                        require(project['deadline']==fields.get('deadline') and project['status']=='open')
                        require(project['child_count']==0 and project['area_id'] is None)
                for extra in ({'when':'today'}, {'to-dos':'Child'}, {'recurrence':'daily'}):
                    result=await session.call_tool('things_create_project',{'fields': {**arguments['fields'],**extra}})
                    require(result.isError)


async def run():
    report={'source':'synthetic','status':'FAIL','schema_version':SCHEMA_VERSION,
            'tools':33,'operations':73,'real_creation_attempts':0}
    try:
        await check()
        await check(True)
        await check(True,'timeout')
        await check(True,'mismatch')
        report.update(status='PASS',preview=True,field_combinations=8,disabled_policy=True,typed_verified=True,
                      callback_unknown=True,acknowledged_mismatch=True,real_receivers=0)
    except Exception:
        report['error_code']='CHECK_FAILED'
    print(json.dumps(report,sort_keys=True))
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fake',action='store_true',required=True)
    parser.parse_args()
    raise SystemExit(anyio.run(run))
