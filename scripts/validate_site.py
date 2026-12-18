"""Offline publication checks. Validate the whole candidate tree before the feed commit."""
import json, re, sys, subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit
from collections import Counter
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf8"))

def check(value, message):
    if not value:
        raise ValueError(message)

def validate():
    if __package__:
        from . import update_feeds as u
    else:
        import update_feeds as u
    types = read('data/types.json')
    keys = {t['k'] for t in types}
    check(len(keys)==len(types) and len(types)>0, 'Missing or duplicate directory entries')
    u.patient.validate(types, ROOT / 'feeds')
    pdq=read('feeds/_pdq.json')['types']
    seer=read('feeds/_seer.json')['types']
    check('childhood-pheochromocytoma-and-paraganglioma-tumors' not in seer or
          'childbrain' not in seer['childhood-pheochromocytoma-and-paraganglioma-tumors']['url'], 'Unrelated SEER cohort')
    for k,tail in [('childhood-acute-lymphoblastic-leukemia-all','child-all-treatment-pdq'),
                   ('childhood-non-hodgkin-lymphoma-nhl','child-nhl-treatment-pdq')]:
        check(pdq[k][0]['patient'].endswith('/'+tail), 'NCI source changed for '+k)
    for k,links in pdq.items():
        for link in links:
            check(urlsplit(link['patient']).hostname=='www.cancer.gov','Wrong PDQ host')
            check('hairy-cell' not in link['patient'] or 'hairy-cell' in k,'Hairy cell subtype mismatch')
    check(set(read('feeds/_patient_index.json')['items'])==keys,'Incomplete summaries')
    check('surv' not in seer.get('acute-lymphoblastic-leukemia-all',{}),'All-age survival shown for adult-only ALL')
    counts=Counter(diagnoses=len(keys), nciTopics=len(pdq), seerCohorts=len(seer))
    home=(ROOT/'index.html').read_text(encoding='utf8')
    check('class="home-views"' not in home and 'alt="Homepage views"' not in home,'Homepage counter exposed')
    sm={x.text for x in ET.parse(ROOT/'sitemap.xml').iter() if x.tag.endswith('}loc')}
    check(sm=={u.SITE,u.SITE+'corrections.html',u.SITE+'privacy.html'},'Sitemap must list exactly the public research pages')
    check(not list(ROOT.glob('diagnosis-*.html')) and not (ROOT/'type.html').exists(),'Archived patient pages are back on the live site')
    for t in types:
        k=t['k']
        ped='pediatric' in t['a'] and 'adult' not in t['a']
        check(not ped or t['ped'], 'Missing pediatric query for '+k)
        for f in ('funded','experts'):
            check(read(f'feeds/{f}/{k}.json')['type']==t['n'],f+' wrong topic '+k)
        data=read(f'feeds/{k}.json')
        check(data['name']==t['n'], 'Topic mismatch '+k)
        items=data['items']
        check(len({i['id'] for i in items})==len(items),'Duplicate identifier '+k)
        dates=[i['date'] for i in items]
        check(dates==sorted(dates,reverse=True), 'Order '+k)
        for item in items:
            check(u.feed_item_allowed(t,item), 'Excluded diagnosis or age pairing '+k+' '+item['id'])
            kind=item['kind']
            ident=item['id'].split(':',1)[1]
            link=('https://pubmed.ncbi.nlm.nih.gov/'+ident+'/' if kind=='paper' else 'https://clinicaltrials.gov/study/'+ident)
            check(kind in ('paper','trial') and item['url']==link and item['title'], 'Unexpected source '+k)
            counts[kind]+=1
            if ped and kind=='trial':
                if item.get('ageUnverified'):
                    check(item['st']=='UNKNOWN' and not item['loc'],'Unconfirmed recruitment '+k)
                    counts['historicalPediatricTrials']+=1
                else:
                    check(u.child_age_evidence(ident,item['title'],{'stdAges':item['ageGroups'],'minimumAge':item['minAge'],'maximumAge':item['maxAge']}),'Invalid pediatric ages '+k)
        rss=ET.parse(ROOT/f'feeds/rss/{k}.xml')
        check([x.text for x in rss.findall('channel/item/guid')]==[i['id'] for i in items[:30]], 'RSS mismatch '+k)
        counts['rss']+=1
    for k in ('_fda','_pediatric','_grants'):
        feed=read('feeds/'+k+'.json')['items']
        check(feed and len({i['id'] for i in feed})==len(feed),'Empty or duplicate '+k)
        check(ET.parse(ROOT/f'feeds/rss/{k}.xml').find('channel') is not None,'Invalid aggregate RSS '+k)
        counts['rss']+=1
    for it in read('feeds/_fda.json')['items']:
        expected=u.assign_fda(dict(it))
        check(expected['topics']==it['topics'] and expected['label']==it['label'] and set(it['topics'])<=keys, 'FDA source match '+it['id'])
        check(not it['topics'] or it['label'] in ('FDA approval','FDA accelerated approval'), 'Non-approval mapped '+it['id'])
        if 'small-cell-lung-cancer' in it['topics']:
            check(not re.search(r'non[\s-]*small|nsclc',it['title'],re.I),'Small cell subtype mismatch')
        counts['fdaNotices']+=1
    check(not any('Peer-reviewed journal' in f.read_text(encoding='utf8') for f in ROOT.glob('*.html')), 'Unsupported peer review label')
    if __package__:
        from . import safety_checks
    else:
        import safety_checks
    counts.update(safety_checks.run(types))
    return dict(counts)

def run_checks():
    stats=validate()
    if __package__:
        from . import safety_checks
    else:
        import safety_checks
    stale=safety_checks.freshness()
    if stale:
        print('::warning title=Stale sources::'+', '.join(stale[:20]))
    subprocess.run([sys.executable,'-B','-m','unittest','discover','-s','scripts','-p','test_*.py'],cwd=ROOT,check=True)
    for test in sorted((ROOT/'scripts').glob('test_*.*js')):
        subprocess.run(['node',str(test)],cwd=ROOT,check=True)
    return {'checked':datetime.now(timezone.utc).isoformat(timespec="seconds"),'checks':'passed','counts':stats,'stale':stale}

if __name__=='__main__':
    print(json.dumps(run_checks(),indent=2))
