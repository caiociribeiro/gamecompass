"""Peças de notebook e vídeo integrado (HARDWARE_REVIEW_2026_12.md): reconhecidas pelo nome e com a comparação estimada."""

import csv
import unittest

from app.services.hardware import ROOT
from app.services.recommendation_engine import describe_match, portable_part

VERSION = 'manual_v1'
CATALOG = list(csv.DictReader((ROOT / 'data/catalog/hardware_manual_v1.csv').open(encoding='utf-8')))


def part(name, score):
    return {'id': name, 'name': name, 'vendor': name.split()[0], 'performance_score': score, 'score_version': VERSION}


def match(gpu_name, cpu_name='Intel Core i5-12400F'):
    hardware = {'CPU': [part(cpu_name, 200)], 'GPU': [part(gpu_name, 300)], 'score_version': VERSION}
    block = {'text': 'Requisito fixture', 'os_text': 'Windows 10 64-bit', 'score_version': VERSION, 'status': 'resolved',
             'issues': [], 'requirements': {'cpu_score': 150, 'gpu_score': 250, 'ram_gb': 8}}
    game = {'id': '1', 'title': 'Jogo fixture', 'genres': ['RPG'], 'themes': [], 'themes_status': 'classified', 'developer': '',
            'platforms': {'Windows': {'native_support': True, 'minimum': block, 'recommended': None},
                          'Linux': {'native_support': False, 'minimum': None, 'recommended': None},
                          'macOS': {'native_support': False, 'minimum': None, 'recommended': None}}}
    user = {'genres': ['RPG'], 'themes': [], 'anchorIds': [],
            'hardware': {'cpuId': cpu_name, 'gpuId': gpu_name, 'ramGb': 16, 'os': 'Windows', 'windowsVersion': '11'}}
    return describe_match(user, game, [], hardware)


class PortablePartsTests(unittest.TestCase):
    def test_every_reviewed_part_is_recognized_and_no_older_part_is(self):
        reviewed = [r for r in CATALOG if 'HARDWARE_REVIEW_2026_12' in r['notes']]
        self.assertEqual(len(reviewed), 51)
        self.assertEqual([r['name'] for r in reviewed if not portable_part(r['component_type'], r['name'])], [])
        self.assertEqual([r['name'] for r in CATALOG if r not in reviewed and portable_part(r['component_type'], r['name'])], [])

    def test_laptop_part_meets_the_requirement_but_the_comparison_is_estimated(self):
        checks = {c['label']: c for c in match('NVIDIA GeForce RTX 4060 Laptop GPU 8GB')['checks']}
        gpu = next(c for label, c in checks.items() if 'vídeo' in label.lower())
        self.assertTrue(gpu['ok'])
        self.assertTrue(gpu['estimated'])
        self.assertIn('Peça de notebook', gpu['detail'])
        cpu = next(c for label, c in checks.items() if 'rocessador' in label)
        self.assertNotIn('estimated', cpu, 'o processador de desktop continua com a comparação normal')

    def test_desktop_parts_keep_the_plain_comparison(self):
        result = match('NVIDIA GeForce RTX 3060 12GB')
        self.assertFalse(any(check.get('estimated') for check in result['checks']))
        self.assertFalse(result['estimated'])


if __name__ == '__main__':
    unittest.main()
