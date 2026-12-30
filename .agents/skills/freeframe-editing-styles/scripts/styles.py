"""Read the local FreeFrame editing references, or export a private offline guide."""
import argparse
import html
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote

SKILL = Path(__file__).resolve().parents[1]
ROOT = next(p for p in SKILL.parents if (p / 'vw.cmd').is_file())
REF = SKILL / 'references'
IMAGES = ('test0.jpg', 'test7.jpg', 'test278.jpg')
STUDY_DIR = ROOT / 'work' / 'director' / 'year19'


def read(name):
    return json.loads((REF / (name + '.json')).read_text(encoding='utf-8'))


def library():
    config = read('index')
    cards = [dict(entry, family=family) for family in config['families']
             for entry in read(family)]
    return dict(**config, cards=cards, plans=read('sequences'))


def terms(text):
    return {w for w in re.findall(r'[a-z0-9]+', text.lower())
            if w not in ('a', 'an', 'the', 'in', 'to', 'and', 'of', 'me', 'my', 'with')}


def find(db, query='', family=None, signal=None, exact=None, local=False):
    """Prefer exact style names, then tags, then recipe text. Ties use editorial order."""
    wanted = terms(query)
    results = []
    for card in db['cards']:
        if ((family and family != card['family']) or (signal and signal != card['signal'])
                or (exact and exact != card['id']) or (local and not card.get('local'))):
            continue
        name = terms(card['id'] + ' ' + card['title'])
        tags = terms(card['tags'])
        details = terms(' '.join(card[k] for k in ('fit', 'edit', 'check')))
        score = sum(8 if w in name else 4 if w in tags else 1 if w in details else 0
                    for w in wanted)
        if query.strip().lower() == card['id']:
            score += 100
        if score or not wanted:
            results.append((score, card))
    return [card for _, card in sorted(results, key=lambda item: -item[0])]


def guide_html(db, destination):
    template = (SKILL / 'assets' / 'guide.html').read_text(encoding='utf-8')
    data = json.dumps(db, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    refs = [STUDY_DIR / f for f in IMAGES]
    if all(img.is_file() for img in refs):
        for index, img in enumerate(refs):
            relative = Path(os.path.relpath(img, destination.parent)).as_posix()
            template = template.replace('@@FRAME' + str(index) + '@@', html.escape(quote(relative)))
    else:
        # The example photographs are private. A clean checkout still gets the full catalogue.
        template = re.sub(r'<section aria-label="Cliff effect studies">.*?</section>', '', template,
                          count=1, flags=re.S)
    return template.replace('@@LIBRARY@@', data)


def export_guide(db, destination):
    path = destination.resolve()
    if not path.is_relative_to(ROOT) or path.suffix.lower() != '.html':
        raise ValueError('Choose an unused HTML file within ' + str(ROOT))
    page = guide_html(db, path)
    with path.open('x', encoding='utf-8') as out:
        out.write(page)
    return path


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    db = library()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('query', nargs='?', default='')
    parser.add_argument('--family', choices=db['families'])
    parser.add_argument('--signal', choices=db['signals'])
    parser.add_argument('--id')
    parser.add_argument('--limit', type=int)
    parser.add_argument('--local', action='store_true', help='Require a named project precedent')
    parser.add_argument('--plans', action='store_true', help='Show short sequence ideas')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--list', action='store_true', help='Print one line per recipe')
    parser.add_argument('--guide', type=Path, help='Create a new offline HTML guide')
    args = parser.parse_args()
    if args.guide:
        print(export_guide(db, args.guide))
        return
    if args.plans:
        if args.json:
            print(json.dumps(db['plans'], ensure_ascii=False, indent=2))
            return
        for plan in db['plans']:
            print(f"\n{plan['title']} · {plan['seconds']} s · {', '.join(plan['ids'])}")
            for t, beat in plan['beats']:
                print(f'  {t:5.2f}s  {beat}')
        return
    if args.limit is not None and args.limit < 1:
        parser.error('Use a positive limit.')
    cards = find(db, args.query, args.family, args.signal, args.id, args.local)
    size = args.limit or (len(cards) if args.list or args.json else 5)
    shown = cards[:size]
    if args.json:
        keys = sorted({key for card in shown for key in card['sources']})
        print(json.dumps(dict(date=db['date'], count=len(cards), cards=shown,
                              sources={k: db['sources'][k] for k in keys}),
                         ensure_ascii=False, indent=2))
        return
    print(f"{db['date']} · {len(shown)} of {len(cards)} matches · frame suggestions at 60 fps")
    for c in shown:
        print(f"{c['id']:12}  {c['title']}  /  {db['signals'][c['signal']]}")
        if args.list:
            continue
        for key in ('fit', 'edit', 'check', 'local'):
            if c.get(key):
                print(f"  {key.upper()}  {c[key]}")
        for key in c['sources']:
            s = db['sources'][key]
            print(f"  {s['name']}  {s['url']}")
        print()


if __name__ == '__main__':
    main()
