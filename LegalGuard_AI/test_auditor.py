import unittest
from pathlib import Path
from auditor import audit, extract_pages, assess

class AuditorTests(unittest.TestCase):
    def test_sample(self):
        p = Path(__file__).with_name('sample_contract.txt')
        rows = audit(extract_pages(p.read_bytes(), p.name))
        self.assertEqual([(r['Clause type'], r['Risk']) for r in rows], [
            ('Termination', 'High'), ('Liability', 'High'),
            ('Indemnification', 'Low'), ('Unclassified', 'Review')])
    def test_short_notice(self):
        self.assertEqual(assess('Termination', 'Either party may terminate with 10 days notice.')[0], 'High')
    def test_mutual_notice(self):
        self.assertEqual(assess('Termination', 'Either party may terminate with 30 days notice.')[0], 'Low')
    def test_cap(self):
        self.assertEqual(assess('Liability', 'Total liability is limited to $10000.')[0], 'Low')
    def test_exception(self):
        self.assertEqual(assess('Liability', 'Liability is limited to $10000 except for negligence.')[0], 'Review')
    def test_unclear(self):
        self.assertEqual(assess('Indemnification', 'The supplier will indemnify the customer.')[0], 'Review')

if __name__ == '__main__':
    unittest.main()
