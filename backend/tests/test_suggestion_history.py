"""Retrato de um cálculo para o histórico de sugestões: o que entra, o que fica de fora e a assinatura."""
import unittest

from app.services.suggestion_history import MAX_PER_GROUP, run_from, snapshot


def match(appid, affinity):
    return {'game': {'id': appid, 'title': f'Jogo {appid}'}, 'affinity': affinity}


PROFILE = {'genres': ['RPG'], 'themes': ['Fantasia'], 'anchorIds': ['1', '2', '3'],
           'hardware': {'cpuId': 'CPU', 'gpuId': 'GPU', 'ramGb': 16, 'os': 'Linux', 'windowsVersion': None}}
RESULT = {'items': [match('10', 80), match('11', 60)], 'pending': [match('12', 55)], 'excluded': [match('13', 40)] * 4}


class SnapshotTests(unittest.TestCase):
    def test_snapshot_keeps_profile_ids_and_affinities_without_nulls(self):
        run = snapshot(PROFILE, RESULT, 'rules_v1', now=100)
        self.assertEqual((run['item_ids'], run['item_affinities']), (['10', '11'], [80, 60]))
        self.assertEqual((run['pending_ids'], run['pending_affinities'], run['excluded_count']), (['12'], [55], 4))
        self.assertEqual((run['hw_cpu'], run['hw_ram_gb'], run['hw_os']), ('CPU', 16, 'Linux'))
        self.assertNotIn('hw_windows_version', run)  # o Neo4j não guarda null
        self.assertNotIn(None, run.values())

    def test_signature_ignores_dates_and_changes_with_the_result_or_the_profile(self):
        first = snapshot(PROFILE, RESULT, 'rules_v1', now=100)
        self.assertEqual(snapshot(PROFILE, RESULT, 'rules_v1', now=999)['signature'], first['signature'])
        other_result = {**RESULT, 'items': [match('10', 81), match('11', 60)]}
        self.assertNotEqual(snapshot(PROFILE, other_result, 'rules_v1', now=100)['signature'], first['signature'])
        other_profile = {**PROFILE, 'themes': ['Terror']}
        self.assertNotEqual(snapshot(other_profile, RESULT, 'rules_v1', now=100)['signature'], first['signature'])

    def test_long_lists_are_cut(self):
        many = {'items': [match(str(i), 50) for i in range(MAX_PER_GROUP + 5)], 'pending': [], 'excluded': []}
        self.assertEqual(len(snapshot(PROFILE, many, 'rules_v1', now=1)['item_ids']), MAX_PER_GROUP)

    def test_public_format_names_games_and_keeps_missing_titles_as_none(self):
        run = {**snapshot(PROFILE, RESULT, 'rules_v1', now=100), 'id': 'r1'}
        public = run_from(run, {'10': 'Jogo dez', '1': 'Âncora um'})
        self.assertEqual(public['items'][0], {'id': '10', 'title': 'Jogo dez', 'affinity': 80})
        self.assertEqual(public['items'][1]['title'], None)  # saiu do catálogo
        self.assertEqual(public['anchors'][0], {'id': '1', 'title': 'Âncora um'})
        self.assertEqual(public['hardware'], {'cpuId': 'CPU', 'gpuId': 'GPU', 'ramGb': 16, 'os': 'Linux'})
        self.assertEqual((public['createdAt'], public['lastSeenAt'], public['excludedCount']), (100, 100, 4))


if __name__ == '__main__':
    unittest.main()
