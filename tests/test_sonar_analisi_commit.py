import unittest

from tools.sonar_analisi_commit import trova_analisi_per_commit


class TestTrovaAnalisiPerCommit(unittest.TestCase):
    def test_trova_il_commit(self):
        dati = {'analyses': [{'key': 'a', 'revision': 'abc'}, {'key': 'b', 'revision': 'def'}]}
        self.assertEqual(trova_analisi_per_commit(dati, 'def'), {'key': 'b', 'revision': 'def'})

    def test_commit_assente(self):
        dati = {'analyses': [{'key': 'a', 'revision': 'abc'}]}
        self.assertIsNone(trova_analisi_per_commit(dati, 'zzz'))

    def test_dati_non_validi(self):
        self.assertIsNone(trova_analisi_per_commit(None, 'abc'))
        self.assertIsNone(trova_analisi_per_commit({}, 'abc'))
        self.assertIsNone(trova_analisi_per_commit({'analyses': 'x'}, 'abc'))

    def test_voci_strane_ignorate(self):
        dati = {'analyses': [5, None, {'revision': 'abc'}]}
        self.assertEqual(trova_analisi_per_commit(dati, 'abc'), {'revision': 'abc'})

    def test_commit_vuoto(self):
        self.assertIsNone(trova_analisi_per_commit({'analyses': [{'revision': ''}]}, ''))


if __name__ == '__main__':
    unittest.main()
