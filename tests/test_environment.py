"""Validate TXT normalization, interpolation and provenance; never simulate physics here."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from prepare_environment import convert, sha
from reporting.render import environment_note

class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.orbit=np.array([[0,7e6,0,1,0],[1,7e6,0,1,0],[2,7e6,0,1,0]])
        self.magnetic=np.array([[0,1e-5,2e-5,3e-5],[2,3e-5,4e-5,5e-5]])
        self.sun=np.array([[0,1,0,0],[.5,1,0,0],[2,1,0,0]])
        self.output=self.root/'output/environment.csv'
    def tearDown(self):self.tmp.cleanup()
    def write(self):
        for name,a in [('orbit',self.orbit),('magnetic',self.magnetic),('sun',self.sun)]:
            np.savetxt(self.root/(name+'_for_simintech.txt'),a)
    def run_convert(self):
        self.write();return convert(self.root,self.output,2)
    def test_retains_knots_and_exact_linear_field(self):
        self.run_convert();a=np.loadtxt(self.output,delimiter=',',skiprows=1)
        np.testing.assert_array_equal(a[:,0],[0,.5,1,2])
        np.testing.assert_allclose(a[1,5:8],[1.5e-5,2.5e-5,3.5e-5])
        p=json.loads(self.output.with_suffix('.provenance.json').read_text())
        self.assertEqual(p['output_sha256'],sha(self.output))
        for name,item in p['sources'].items():self.assertEqual(item['sha256'],sha(self.root/name))
    def test_does_not_extrapolate(self):
        self.magnetic[-1,0]=1
        with self.assertRaisesRegex(ValueError,'coverage'):self.run_convert()
        self.assertFalse(self.output.exists())
    def test_duplicate_time_rejected(self):
        self.orbit[1,0]=0
        with self.assertRaisesRegex(ValueError,'strictly'):self.run_convert()
    def test_nan_rejected(self):
        self.sun[1,1]=np.nan
        with self.assertRaisesRegex(ValueError,'finite'):self.run_convert()
    def test_units_guard(self):
        self.magnetic[:,1:]*=1e9
        with self.assertRaisesRegex(ValueError,'tesla'):self.run_convert()
    def test_direction_not_silently_normalized(self):
        self.orbit[1,3]=2
        with self.assertRaisesRegex(ValueError,'unit vectors'):self.run_convert()
    def test_existing_output_preserved(self):
        self.run_convert();before=self.output.read_bytes()
        with self.assertRaises(FileExistsError):convert(self.root,self.output,2)
        self.assertEqual(before,self.output.read_bytes())
    def test_environment_explanation_matches_profile(self):
        original=environment_note('original_tables')
        self.assertTrue(original.startswith('original_tables'))
        self.assertNotIn('синтетическое',original)
        self.assertIn('синтетическое',environment_note('analytic_demo'))

if __name__=='__main__':unittest.main()
