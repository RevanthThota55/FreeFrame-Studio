"""Project-local Premiere catalog. Offline by default. Discovery reads metadata only."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import re
import sys

SKILL = Path(__file__).resolve().parents[1]
ROOT = SKILL.parents[2]
INDEX = SKILL/'references'/'catalog.json'
GUIDE = INDEX.with_name('families.json')
WORKFLOWS = INDEX.with_name('workflows.json')
PACKAGE = ROOT/'envs/premiere-mcp/node_modules/adobe-premiere-pro-mcp'
LISTS = {'video_fx':'list_available_effects','video_cut':'list_available_transitions',
         'audio_fx':'list_available_audio_effects','audio_cut':'list_available_audio_transitions'}


def extract(reply):
    body=json.loads(reply['content'][0]['text'])
    if reply.get('isError') or body.get('success') is not True or body.get('userActionRequired'):
        raise RuntimeError(body.get('nextStep') or body.get('error') or 'Catalog request failed')
    return body


def inventory(search,schema):
    """The MCP response limit is 25. Split anchored name ranges and verify all category counts."""
    index=search()
    expected={x['category']:x['count'] for x in index['categories']}
    tools={}
    alphabet='abcdefghijklmnopqrstuvwxyz_0123456789'
    def visit(prefix,letters):
        pattern='^'+prefix+'['+letters+'][a-z_0-9]*$'
        batch=search(pattern=pattern,detail='schema',limit=25)['matches']
        if len(batch)==25:
            if len(letters)>1:
                k=len(letters)//2
                visit(prefix,letters[:k])
                visit(prefix,letters[k:])
            elif len(prefix)<48:
                seed=prefix+letters
                exact=search(pattern='^'+seed+'$',detail='schema',limit=25)['matches']
                for t in exact:
                    if t['name']==seed:tools[seed]=t
                visit(seed,alphabet)
            else:raise ValueError('Catalog cannot be partitioned reliably')
            return
        for t in batch:
            if re.fullmatch(pattern,t['name']):tools[t['name']]=t
    visit('',alphabet)
    if not tools or len(tools)!=index['catalogSize'] or Counter(v['category'] for v in tools.values())!=expected:
        raise ValueError('Incomplete inventory. Retain the last complete snapshot.')
    result={}
    for name,t in sorted(tools.items()):
        fmt=t.get('inputSchema') or schema(name)['inputSchema']
        props=fmt.get('properties',{})
        if not set(fmt.get('required',[])).issubset(props):raise ValueError('Incomplete tool schema for '+name)
        result[name]={'group':t['category'],'args':list(props),'required':fmt.get('required',[])}
    return result


def host_lists(client):
    def call(name='search_tools',**args):
        # Only these four no-argument metadata calls may pass through the dispatcher.
        if name=='search_tools':
            param=dict(name=name,arguments=args)
        elif name in LISTS.values() and not args:
            client('get_tool_schema',name=name)
            param=dict(name='invoke_tool',arguments=dict(name=name,arguments={}))
        else:raise ValueError('Unknown catalog operation')
        return extract(client._rpc('tools/call',param))
    return call


def implementation_hints(source):
    """Locate passthrough handlers in the installed bridge, without running their code.

    Shared handlers have more arguments than any one branch. Never treat a source
    hint as a schema, a default, permission to write, or evidence of support.
    """
    block=re.search(r'export const expandedToolNames\s*=\s*\[(.*?)\];',source,re.S)
    if not block:return {}
    expanded=set(re.findall(r"'(\w+)'",block[1]))
    labels=list(re.finditer(r'^ {8}case "(\w+)":',source,re.M))
    result={}
    for i,label in enumerate(labels):
        name=label[1]
        if name in result or name not in expanded:continue
        j=i+1
        while j<len(labels) and not source[labels[j-1].end():labels[j].start()].strip():
            j+=1
        body=source[label.end():labels[j].start() if j<len(labels) else None]
        keys=list(dict.fromkeys(re.findall(r'\bargs\.(\w+)',body)))
        result[name]=(source.count('\n',0,label.start())+1,keys)
    return result


def local_hints(data):
    version=PACKAGE/'package.json'
    path=PACKAGE/'dist/tools/expanded.js'
    if not (version.is_file() and path.is_file()):return {}
    if json.loads(version.read_text(encoding='utf-8'))['version']!=data['mcp']:return {}
    return implementation_hints(path.read_text(encoding='utf-8'))


def live():
    sys.path.insert(0,str(ROOT/'pipeline'))
    from premiere_bridge import Premiere
    pkg=PACKAGE/'package.json'
    with Premiere() as client:
        before=client('verify_premiere_connection')
        call=host_lists(client)
        tools=inventory(call,lambda name:client('get_tool_schema',name=name))
        fx={}
        for kind,n in LISTS.items():
            res=call(n)
            values=res['effects' if kind.endswith('_fx') else 'transitions']
            if not values or len(values)!=res['count'] or not all(isinstance(x,str) and x.strip() for x in values):
                raise ValueError('Incomplete effect list')
            fx[kind]=values
        after=client('verify_premiere_connection')
        if before.get('project')!=after.get('project') or before.get('premiere')!=after.get('premiere'):
            raise RuntimeError('Premiere context changed. Repeat discovery.')
        return {'date':date.today().isoformat(),'premiere':before['premiere'],
                'mcp':json.loads(pkg.read_text(encoding='utf-8'))['version'],
                'tools':tools,'lists':fx}


def report(data):
    print('Premiere',data['premiere'],'MCP',data['mcp'],data['date'])
    print(len(data['tools']),'operations',dict(sorted(Counter(t['group'] for t in data['tools'].values()).items())))
    for kind,items in data['lists'].items():
        counts=Counter(items)
        print(kind,len(items),'rows,',len(counts),'unique names, duplicates',
              {n:v for n,v in counts.items() if v>1})


def families(data):
    guide=json.loads(GUIDE.read_text(encoding='utf-8'))
    for group,items in data['lists'].items():
        names=[n for f in guide.values() if f['group']==group for n in f['names']]
        if Counter(names)!=Counter(set(items)):
            raise ValueError(f'Reconcile {group} names in the guide before using this snapshot')
    return guide


def workflows(data):
    rows=json.loads(WORKFLOWS.read_text(encoding='utf-8'))
    if Counter(n for row in rows for n in row['tools'])!=Counter(data['tools'].keys()):
        raise ValueError('Review changed tools in workflows.json before using this snapshot')
    return rows


def uses(data,query='',group=None,exact=False):
    def matches(row,key,items,tags):
        norm=lambda s:s.casefold().replace('_',' ').replace('-',' ')
        if exact:return norm(query) in {norm(s) for s in [key,*items,*tags.split(', ')] if s}
        words=norm(row+' '+tags)
        return all((v in words.split() if len(v)==1 else v in words) for v in norm(query).split())
    for w in workflows(data):
        names=[n for n in w['tools'] if not group or data['tools'][n]['group']==group]
        if not names:continue
        row=f"{w['purpose']}\n  {w['check']}\n  Tools  "+', '.join(names)
        if matches(row,w['purpose'],names,w.get('keywords','')):yield row
    for key,f in families(data).items():
        if group and group!=f['group']:continue
        row=f"{key} ({f['group']})  {f['use']}\n  {f['check']}\n  Options  "+', '.join(f['names'])
        if matches(row,key,f['names'],f.get('keywords','')):yield row


def lookup(data,query,group=None,exact=False,hints=None):
    needle=query.casefold()
    def match(name):
        return needle==name.casefold() if exact else all(v in name.casefold().replace('_',' ') for v in needle.replace('_',' ').split())
    guide={(f['group'],n):k for k,f in families(data).items() for n in f['names']}
    for name,d in data['tools'].items():
        if (not group or group==d['group']) and match(name):
            keys=[k if k in d['required'] else k+'?' for k in d['args']]
            yield f"{d['group']} / {name}({', '.join(keys)})"
            if hints and name in hints:
                line,fields=hints[name]
                yield f"  Inspect expanded.js line {line}. Shared handler hints only  "+(', '.join(fields) or 'inspect body and helpers')
    for kind,items in data['lists'].items():
        if group and group!=kind:continue
        for name,count in sorted(Counter(items).items()):
            if match(name):
                suffix=f' [{count} entries, ambiguous]' if count>1 else ''
                yield f'{kind} / {name}{suffix} / {guide[kind,name]}'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('query',nargs='?',default='')
    parser.add_argument('--group',help='Tool category or video_fx, video_cut, audio_fx, audio_cut')
    parser.add_argument('--exact',action='store_true')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--guide',action='store_true',help='Find a purpose, family, check or effect name.')
    mode.add_argument('--hints',action='store_true',help='Show extra source fields from locally installed shared handlers.')
    mode.add_argument('--audit',action='store_true',help='Compare with open Premiere, without saving.')
    mode.add_argument('--snapshot',type=Path,help='Write a fresh discovery file exclusively. Existing files are preserved.')
    a=parser.parse_args()
    if a.snapshot:
        path=a.snapshot.resolve()
        if path.suffix!='.json' or not path.is_relative_to(ROOT) or path.exists():
            parser.error('Choose a new project-local JSON file')
        data=live()
        with path.open('x',encoding='utf-8') as f:
            f.write(json.dumps(data,ensure_ascii=False,indent=1)+'\n')
        report(data)
        return
    data=json.loads(INDEX.read_text(encoding='utf-8'))
    if a.audit:
        now=live()
        report(now)
        different=False
        for name in ('premiere','mcp','tools','lists'):
            if now[name]==data[name]:continue
            different=True
            print('Changed',name)
            if name=='tools':
                print([k for k in sorted(set(data[name])|set(now[name])) if data[name].get(k)!=now[name].get(k)])
            if name=='lists':
                for k in LISTS:
                    old,new=Counter(data[name][k]),Counter(now[name][k])
                    if old!=new:print(k,'added',dict(new-old),'removed',dict(old-new))
        if different:raise SystemExit(2)
        print('Snapshot matches the host.')
    elif a.guide or a.query or a.group or a.hints:
        hints=local_hints(data) if a.hints else None
        if a.hints and not hints:print('Local handler source missing or changed. Inspect the live schema.')
        hits=list(uses(data,a.query,a.group,a.exact) if a.guide else lookup(data,a.query,a.group,a.exact,hints))
        print('\n'.join(hits) or 'No matching name. Check live discovery before deciding support.')
    else:
        report(data)
        print(len(workflows(data)), 'workflows and',len(families(data)), 'creative families. Use --guide with a purpose or name.')


if __name__=='__main__':
    main()
