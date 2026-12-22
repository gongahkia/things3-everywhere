from copy import deepcopy
import json
from pathlib import Path
import resource
import subprocess
import unittest

from applescript_test_support import requires_things_dictionary

from things3_everywhere.errors import BridgeError
from things3_everywhere.transport import AppleScriptTransport
from things3_everywhere.workspace import checked_rows, WorkspaceReads
from tag_native_fixture import native_tag

FIELDS={'title':'Synthetic 雪 tag'}
PREPARE={'operation':'prepare_tag','fields':FIELDS}
CREATE={**PREPARE,'operation':'create_tag','execution':'execute'}
INSPECT={'operation':'inspect_tag','id':'existing-tag'}
INDEPENDENT={'tag_id':'existing-tag','fields':FIELDS}
TAG={'id':'existing-tag','name':FIELDS['title']}


@requires_things_dictionary
class NativeTagTests(unittest.TestCase):
    def test_title_validation_before_any_creation(self):
        for title in ('', ' ', ' a', 'a ', 'a,b', 'a\nb','a\rb','a\x00b','a\x85b','a\u2028b','x'*81):
            with self.subTest(title=repr(title)):
                r=native_tag({**CREATE,'fields':{'title':title}},enabled=True)
                self.assertFalse(r['ok']);self.assertEqual(r['synthetic_dispatches'],0)
        r=native_tag({**CREATE,'fields':{'title':'🐢'*80}},enabled=True)
        self.assertTrue(r['ok']);self.assertEqual(r['synthetic_dispatches'],1)

    def test_unknown_fields_parent_and_raw_parameters_never_dispatch(self):
        for r in ({**CREATE,'parent_tag_id':'tag'}, {**CREATE,'fields':{**FIELDS,'parent':'tag'}}, {**CREATE,'fields':{**FIELDS,'notes':''}}, {**CREATE,'raw':'script'}):
            result=native_tag(r,enabled=True)
            self.assertFalse(result['ok']);self.assertEqual(result['synthetic_dispatches'],0)

    def test_native_gate_requires_optin_and_explicit_execute(self):
        for enabled,request in ((False,CREATE),(True,{**CREATE,'execution':'preview'})):
            r=native_tag(request,enabled=enabled)
            self.assertEqual(r['error_number'],7101);self.assertEqual(r['synthetic_dispatches'],0)

    def test_exact_and_conservative_unicode_collisions_block(self):
        for existing,wanted,code in [('Engineering','Engineering',7204),('Engineering','engineering',7205),
                ('Café','Cafe\u0301',7205),('Ａ','A',7205),('Straße','STRASSE',7205),('Σ','ς',7205)]:
            with self.subTest(existing=existing,wanted=wanted):
                r=native_tag({**CREATE,'fields':{'title':wanted}},tags=[{'name':existing}],enabled=True)
                self.assertEqual(r.get('error_number'),code,r);self.assertEqual(r['synthetic_dispatches'],0)

    def test_complete_bounded_preflight_and_noncolliding_names(self):
        r=native_tag(PREPARE,tags=[{'id':'a','name':'Café'},{'id':'b','name':'Cafe'}])
        self.assertTrue(r['ok']);self.assertEqual(r['preflight']['scanned_count'],2)
        self.assertTrue(r['preflight']['complete']);self.assertEqual(r['synthetic_dispatches'],0)
        r=native_tag(PREPARE,tags=[{'id':f'tag-{i}','name':f'Tag {i}'} for i in range(501)])
        self.assertFalse(r['ok']);self.assertEqual(r['error_number'],7111)

    def test_one_native_make_receipt(self):
        r=native_tag(CREATE,enabled=True)
        self.assertTrue(r['ok']);self.assertTrue(r['write_started']);self.assertTrue(r['creation_acknowledged'])
        self.assertEqual(r['id'],'created-tag');self.assertEqual(r['synthetic_dispatches'],1)

    def test_missing_malformed_or_wrong_class_receipt_not_success(self):
        for change in ({'returned_id':None},{'returned_id':'bad/id'},{'created_class':'tspt'},{'created_class':'tstk'},{'created_class':'tsaa'}):
            r=native_tag(CREATE,enabled=True,**change)
            self.assertFalse(r['ok']);self.assertTrue(r['creation_acknowledged']);self.assertEqual(r['synthetic_dispatches'],1)

    def test_timeout_after_make_stays_uncertain_without_retry(self):
        r=native_tag(CREATE,enabled=True,make_error=-1712)
        self.assertFalse(r['ok']);self.assertTrue(r['write_started']);self.assertFalse(r['creation_acknowledged'])
        self.assertEqual(r['synthetic_dispatches'],1);self.assertEqual(r['error_number'],-1712)

    def test_genuine_tag_lookup_and_explicit_parent_absence(self):
        r=native_tag(INSPECT,tags=[TAG])
        self.assertTrue(r['ok']);self.assertEqual(r['class_code'],'tstg');self.assertEqual(r['typed_matches'],1)
        self.assertEqual(r['tag']['parent_tag_id'],None);self.assertEqual(r['tag']['id'],'existing-tag')

    def test_wrong_kind_duplicate_and_missing_typed_membership(self):
        for tags in ([],[TAG,TAG],[{**TAG,'class_code':'tstk'}],[{**TAG,'class_code':'tspt'}],[{**TAG,'class_code':'tsaa'}]):
            r=native_tag(INSPECT,tags=tags)
            self.assertFalse(r['ok']);self.assertEqual(r['synthetic_dispatches'],0)

    def test_discovery_parent_child_and_hierarchy_anomalies(self):
        request={'operation':'workspace_collections','kind':'tag'}
        r=native_tag(request,tags=[{'id':'parent','name':'Parent'},{**TAG,'parent':'parent'}])
        self.assertTrue(r['ok']);self.assertEqual(r['rows'][1][3],'parent')
        for tags in ([{**TAG,'parent':'missing'}],[{**TAG,'parent':'existing-tag'}],
            [{'id':'a','parent':'b'},{'id':'b','parent':'a'}],[TAG,TAG],
            [{**TAG,'parent':'parent','parent_class':'tspt'},{'id':'parent'}]):
            with self.subTest(tags=tags):self.assertFalse(native_tag(request,tags=tags)['ok'])

    def test_native_500_deep_parent_chain_within_unchanged_timeout(self):
        # Processor time, not wall time: how long the script waits for a busy machine says nothing about it.
        limit = AppleScriptTransport(None).timeout
        self.assertEqual(limit, 20)
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        tags=[{'id':f'tag-{i:03}','name':f'Tag {i}', 'parent':f'tag-{i-1:03}' if i else None} for i in range(500)]
        r=native_tag({'operation':'workspace_collections','kind':'tag'},tags=tags)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        self.assertLess(after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime, limit)
        self.assertTrue(r['ok'])
        self.assertEqual(len(r['rows']),500)
        self.assertEqual(r['synthetic_dispatches'],0)

    def test_native_read_errors_preserved(self):
        for prop in ('name','parent'):
            for code in (-1708,-1728,-1743,-1712):
                r=native_tag(INSPECT,tags=[TAG],failures={prop:code})
                self.assertFalse(r['ok']);self.assertEqual(r['error_number'],code)


@requires_things_dictionary
class IndependentTagTests(unittest.TestCase):
    def test_independent_native_identity_and_exact_name(self):
        r=native_tag(INDEPENDENT,tags=[TAG],independent=True)
        self.assertTrue(r['verified']);self.assertEqual(r['id'],'existing-tag')
        self.assertEqual(r['class_code'],'tstg');self.assertEqual(r['typed_matches'],1)
        self.assertTrue(r['name_matches']);self.assertTrue(r['parent_absent'])

    def test_wrong_kind_conflicting_ids_duplicates_and_missing(self):
        for tags in ([],[TAG,TAG],[{**TAG,'id':'other'}],*[ [{**TAG,'class_code':c}] for c in ('tstk','tspt','tsaa','cobj') ]):
            r=native_tag(INDEPENDENT,tags=tags,independent=True)
            self.assertFalse(r['verified']);self.assertEqual(r['verification_stage'],'typed_identity')

    def test_name_mismatch_and_any_parent_cannot_verify(self):
        for change in ({'name':'Wrong'},{'parent':'other'},{'parent':'existing-tag'},{'parent':'other','parent_class':'tspt'}):
            r=native_tag(INDEPENDENT,tags=[{**TAG,**change}],independent=True)
            self.assertFalse(r['verified']);self.assertNotIn('error_number',r)

    def test_unavailable_read_remains_an_error_with_stage(self):
        for prop,stage in [('name','name_read_compare'),('parent','parent_read')]:
            for code in (-1708,-1728,-1743,-1712):
                r=native_tag(INDEPENDENT,tags=[TAG],failures={prop:code},independent=True)
                self.assertFalse(r['verified']);self.assertEqual(r['error_number'],code);self.assertEqual(r['verification_stage'],stage)

    def test_independent_invalid_input_never_reads(self):
        for request in ({}, {'tag_id':'bad/id','fields':FIELDS},{**INDEPENDENT,'parent':'x'},
                        {**INDEPENDENT,'fields':{'title':'x','parent':'y'}}, {**INDEPENDENT,'fields':{'title':'x,y'}}):
            r=native_tag(request,independent=True)
            self.assertFalse(r['verified']);self.assertEqual(r['verification_stage'],'input')


class TagHierarchyTests(unittest.TestCase):
    def rows(self,parents):
        return [['tag',id,id,parent,None,None] for id,parent in parents.items()]

    def test_complete_top_level_and_child_graph(self):
        records=checked_rows({'rows':self.rows({'a':None,'b':'a','c':'b'})},'tag')
        self.assertEqual([r['parent_tag_id'] for r in records],[None,'a','b'])
        self.assertEqual(checked_rows({'rows':[]},'tag'),[])

    def test_missing_self_cycle_and_disconnected_cycles(self):
        for graph in ({'a':'missing'},{'a':'a'},{'a':'b','b':'a'},{'a':None,'b':'c','c':'b'}):
            with self.assertRaises(BridgeError) as e:checked_rows({'rows':self.rows(graph)},'tag')
            self.assertEqual(e.exception.code,'TAG_HIERARCHY_INVALID')

    def test_duplicate_conflicting_and_oversized_rows(self):
        for rows in (self.rows({'a':None})*2,[['tag','a','A',None,None,None],['tag','a','B','x',None,None]]):
            with self.assertRaises(BridgeError) as e:checked_rows({'rows':rows},'tag')
            self.assertEqual(e.exception.code,'IDENTITY_CONFLICT')
        with self.assertRaises(BridgeError) as e:checked_rows({'rows':self.rows({str(i):None for i in range(501)})},'tag')
        self.assertEqual(e.exception.code,'SNAPSHOT_LIMIT')

    def test_large_graph_is_bounded_and_iterative(self):
        graph={f'{i:03}':f'{i-1:03}' if i else None for i in range(500)}
        self.assertEqual(len(checked_rows({'rows':self.rows(graph)},'tag')),500)

    def test_pagination_cursor_parent_change_invalidation_and_no_notes(self):
        owner=self
        class Adapter:
            parents={f'{i:03}':None for i in range(205)}
            def workspace_scan(self,request):return checked_rows({'rows':owner.rows(self.parents)},'tag')
            def workspace_notes(self,*args,**kwargs):raise AssertionError('No task notes permitted')
        adapter=Adapter();reads=WorkspaceReads(adapter)
        ids=[];cursor=None
        while True:
            p=reads.collections('tag',page_size=25,cursor=cursor)
            ids.extend(r['id'] for r in p['collections'])
            if not p['has_more']:break
            cursor=p['next_cursor']
        self.assertEqual(len(ids),205);self.assertEqual(ids,sorted(set(ids)))
        p=reads.collections('tag',page_size=25)
        adapter.parents['204']='000'
        with self.assertRaises(BridgeError) as e:reads.collections('tag',page_size=25,cursor=p['next_cursor'])
        self.assertEqual(e.exception.code,'COLLECTION_CHANGED')
