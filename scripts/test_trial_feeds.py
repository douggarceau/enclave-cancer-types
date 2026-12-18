"""Offline regression checks for ClinicalTrials.gov feed ingestion."""
import json
import pathlib
import unittest
import sys
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import update_feeds as feeds

class TrialFeeds(unittest.TestCase):
    def test_age(self):
        def ok(lo, hi='30 Years', ages=('CHILD',), nct='NCT00000001'):
            return feeds.child_age_evidence(nct, 'Example', dict(minimumAge=lo, maximumAge=hi, stdAges=ages))
        self.assertTrue(ok('1 Year'))
        self.assertTrue(ok('6 Months'))
        self.assertFalse(ok('18 Years'))
        self.assertFalse(ok('216 Months'))
        self.assertFalse(ok('unknown'))
        self.assertFalse(ok('9 Years','1 Year'))
        self.assertFalse(ok('1 Month',ages=('ADULT',)))
        self.assertFalse(ok('1 Month',nct='NCT06198296'))

    def test_recruiting_sites(self):
        t=dict(a=['pediatric'],q=['Example'],ped=False)
        p=dict(identificationModule=dict(nctId='NCT00000001',briefTitle='Example'),
               eligibilityModule=dict(minimumAge='1 Year',stdAges=['CHILD']),
               contactsLocationsModule=dict(locations=[
                   dict(country='Canada',status='RECRUITING'),
                   dict(country='United States',status='COMPLETED'),
                   dict(country='United Kingdom')]),
               statusModule=dict(overallStatus='RECRUITING',lastUpdatePostDateStruct=dict(date='2026-01-02')))
        with patch.object(feeds,'get',return_value={'studies':[{'protocolSection':p}]}) as fetch:
            rows=feeds.trials(t)
            self.assertEqual(fetch.call_args.args[1]['aggFilters'],'ages:child')
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['loc'],['Canada|'])
            p['eligibilityModule']['minimumAge']='21 Years'
            self.assertEqual(feeds.trials(t),[])

    def test_pediatric_cache(self):
        for t in feeds.TYPES:
            if not feeds.pediatric_topic(t):continue
            with open(pathlib.Path(feeds.FEEDS)/(t['k']+'.json'),encoding='utf8') as fh:
                rows=json.load(fh)['items']
            for i in rows:
                self.assertFalse(feeds.adult_title(i['title']),i['id'])
                if i['kind']!='trial':continue
                self.assertNotEqual(i['id'],'nct:NCT06198296')
                if i.get('ageUnverified'):
                    self.assertEqual(i['st'],'UNKNOWN')
                    self.assertFalse(i['loc'])
                else:
                    self.assertTrue(feeds.child_age_evidence(i['id'][4:],i['title'],
                        dict(minimumAge=i['minAge'],maximumAge=i['maxAge'],stdAges=i['ageGroups'])),i['id'])

if __name__=='__main__':
    unittest.main()
