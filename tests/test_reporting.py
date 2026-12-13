"""Минимальные CSV проверяют семантику отчёта, а не физику C."""
from __future__ import annotations
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from html.parser import HTMLParser
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from reporting.data import load_series,resolve_run,compatible
from reporting.analysis import analyze
from reporting.cubesat_report import build
from reporting.context import report_context
from reporting.charts import wheel_momentum

class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.run=self.root/'results/run';self.run.mkdir(parents=True)
    def tearDown(self):self.tmp.cleanup()
    def write(self,path,header,rows):
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('w',encoding='utf-8',newline='') as f:w=csv.writer(f);w.writerow(header);w.writerows(rows)
    def case(self,cid='B00',env='analytic_demo',seed=42,columns=None):
        folder=self.run/cid;folder.mkdir()
        times=[0,10,11,12,50];roll=[0,0,9.75,10.1,10.01]
        data={'time_s':times,'ref_roll_deg':[0,10,10,10,10],'true_roll_deg':roll,'est_roll_deg':roll,'estimation_error_deg':[.01]*5,'camera_to_nadir_deg':[0,0,1,1,1],'camera_to_command_deg':[0,10,.25,.1,.01]}
        if columns is not None:data={k:v for k,v in data.items() if k in columns}
        pd.DataFrame(data).to_csv(folder/'telemetry.csv',index=False)
        inputs='time_s,ref_roll_deg,gyro_noise_scale,star_noise_scale,star_dropout,unload_enabled\n0,0,1,1,0,1\n10,10,1,1,0,1\n50,10,1,1,0,1\n'
        meta={'case_id':cid,'environment_profile':env,'seed':seed,'duration_s':50,'warmup_s':0,'solver':'rk4','plant_substep_s':.001,'initial_profile':'tracking','core_source_sha256':'test','inputs':[{'content':inputs,'path':'input.csv'}]}
        (folder/'run_metadata.json').write_text(json.dumps(meta))
        header=['case_id','metric','value','unit','window_start_s','window_end_s','status','comment']
        self.write(folder/'metrics.csv',header,[[cid,'attitude_command_error_max_deg',2,'deg',0,50,'ok','full grid'],[cid,'estimation_error_rms_deg',.02,'deg',0,50,'ok','full grid'],[cid,'rise_10_90_s',7,'s',10,50,'ok','full grid'],[cid,'overshoot_pct',3,'percent',10,50,'ok','full grid']])
        ids=[p.name for p in self.run.iterdir() if p.is_dir()];(self.run/'suite.json').write_text(json.dumps({'completed':ids,'failed':[]}))
        return folder
    def test_exact_c_metrics_preferred(self):
        self.case();c=load_series(self.run,project_root=self.root)['B00'];section=analyze(c,{'B00':c})
        item=next(i for i in section['indicators'] if i.key=='attitude_command_error_max_deg');self.assertEqual(item.value,2);self.assertTrue(item.source.startswith('C:'))
    def test_new_settling_band_is_distinct(self):
        self.case('B01');c=load_series(self.run,project_root=self.root)['B01'];items=analyze(c,{'B01':c})['indicators'];get=lambda k:next(i for i in items if i.key==k)
        self.assertEqual(get('settling_roll_2pct_s').value,2)
        self.assertIn('телеметрии',get('settling_roll_2pct_s').source)
        self.assertEqual(get('rise_10_90_s').value,7)
    def test_missing_columns_produce_no_data_not_zero(self):
        self.case('B01',columns=['time_s']);out=build(self.run,self.root/'report','B01',want_pdf=False,project_root=self.root)
        text=(out/'report.html').read_text();self.assertIn('Нет данных',text)
        details=pd.read_csv(out/'metrics_details.csv');v=details.loc[details.key=='settling_roll_2pct_s'].iloc[0]
        self.assertTrue(pd.isna(v['value']));self.assertEqual(v['status'],'missing')
        manifest=json.loads((out/'report_manifest.json').read_text());self.assertEqual(manifest['figure_counts']['B01'],0)
    def test_mixed_environments_rejected(self):
        self.case('B00');self.case('B03',env='original_tables')
        with self.assertRaisesRegex(ValueError,'Нельзя объединять'):load_series(self.run,project_root=self.root)
    def test_duplicate_case_rejected(self):
        self.case('B00');folder=self.case('B03');m=json.loads((folder/'run_metadata.json').read_text());m['case_id']='B00';(folder/'run_metadata.json').write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError,'два прогона'):load_series(self.run,project_root=self.root)
    def test_invalid_time_is_not_silently_sorted(self):
        folder=self.case();df=pd.read_csv(folder/'telemetry.csv');df.loc[2,'time_s']=9;df.to_csv(folder/'telemetry.csv',index=False)
        with self.assertRaisesRegex(ValueError,'строго возрастать'):load_series(self.run,project_root=self.root)
    def test_missing_time_column_error(self):
        folder=self.case();self.write(folder/'telemetry.csv',['omega'],[[0],[1]])
        with self.assertRaisesRegex(ValueError,'time_s'):load_series(self.run,project_root=self.root)
    def test_incomplete_run_rejected(self):
        folder=self.case();df=pd.read_csv(folder/'telemetry.csv').iloc[:-1];df.to_csv(folder/'telemetry.csv',index=False)
        with self.assertRaisesRegex(ValueError,'неполная'):load_series(self.run,project_root=self.root)
    def test_compatibility_checks_seed(self):
        self.case();self.case('B03',seed=43);data=load_series(self.run,project_root=self.root);ok,why=compatible(data['B00'],data['B03']);self.assertFalse(ok);self.assertIn('seed',why)
    def test_relative_latest_pointer(self):
        self.case();(self.root/'results/latest_run.json').write_text(json.dumps({'path':'results/run'}));self.assertEqual(resolve_run(self.root/'results'),self.run.resolve())
    def test_native_dropout_events_and_half_open_interval(self):
        folder=self.case('B05');meta=json.loads((folder/'run_metadata.json').read_text());meta['duration_s']=500
        meta['inputs']=[{'content':'time_s,ref_roll_deg,gyro_noise_scale,star_noise_scale,star_dropout,unload_enabled\n0,0,1,1,0,1\n200,0,1,1,1,1\n300,0,1,1,0,1\n500,0,1,1,0,1\n'}];(folder/'run_metadata.json').write_text(json.dumps(meta))
        self.write(folder/'telemetry.csv',['time_s','star_new'],[[0,0],[200,0],[300,0],[500,0]])
        self.write(folder/'star_frames.csv',['time_s','physical_valid','forced_dropout','effective_valid','used_by_filter'],[[199.5,1,0,1,1],[200,1,1,0,0],[299.5,1,1,0,0],[300,1,0,1,1],[300.5,1,0,1,1]])
        c=load_series(self.run,project_root=self.root)['B05'];items=analyze(c,{'B05':c})['indicators'];get=lambda k:next(i for i in items if i.key==k)
        self.assertEqual(get('star_used_during_dropout').value,0);self.assertEqual(get('first_accepted_star_delay_after_dropout_s').value,0)
    def test_raw_files_not_changed_and_pdf_created(self):
        self.case('B01');out=build(self.run,self.root/'report',want_pdf=True,project_root=self.root)
        self.assertTrue((out/'report.pdf').read_bytes().startswith(b'%PDF'))
        manifest=json.loads((out/'report_manifest.json').read_text());self.assertTrue(manifest['raw_files_unchanged'])
        for key in ['report.html','summary.csv','metrics_details.csv','technical_appendix.html']:self.assertTrue((out/key).exists())
        self.assertTrue(list((out/'B01').glob('*.svg')))
    def test_not_reached_settling_is_not_zero(self):
        folder=self.case('B01');df=pd.read_csv(folder/'telemetry.csv');df.loc[len(df)-1,'true_roll_deg']=11;df.to_csv(folder/'telemetry.csv',index=False)
        c=load_series(self.run,project_root=self.root)['B01'];i=next(i for i in analyze(c,{'B01':c})['indicators'] if i.key=='settling_roll_2pct_s')
        self.assertIsNone(i.value);self.assertEqual(i.status,'not_reached')
    def test_missing_metrics_do_not_fabricate_exact_peak(self):
        folder=self.case();(folder/'metrics.csv').unlink();c=load_series(self.run,project_root=self.root)['B00'];i=next(i for i in analyze(c,{'B00':c})['indicators'] if i.key=='camera_to_nadir_max_deg')
        self.assertIsNone(i.value);self.assertEqual(i.status,'missing')
    def test_diagnostics_detect_stuck_axis_and_resource_violation(self):
        folder=self.case();df=pd.read_csv(folder/'telemetry.csv');df['u_req_x_Nm']=[0,.01,0,.01,0];df.to_csv(folder/'telemetry.csv',index=False)
        path=folder/'metrics.csv';m=pd.read_csv(path);extra=[]
        for key,value in [('u_req_x_max_abs_Nm',.01),('u_actual_x_max_abs_Nm',0),('quaternion_max_norm_deviation',.002),('h_x_max_abs_Nms',.051),('h_y_max_abs_Nms',0),('h_z_max_abs_Nms',0)]:extra.append(['B00',key,value,'1',0,50,'ok','test'])
        pd.concat([m,pd.DataFrame(extra,columns=m.columns)]).to_csv(path,index=False)
        meta=json.loads((folder/'run_metadata.json').read_text());meta['inputs'].append({'path':'config.csv','content':'parameter,value,unit,provenance\nwheel_momentum_limit,.05,N*m*s,test\n'});(folder/'run_metadata.json').write_text(json.dumps(meta))
        c=load_series(self.run,project_root=self.root)['B00'];text=' '.join(analyze(c,{'B00':c})['diagnostics'])
        self.assertIn('команда меняется',text);self.assertIn('выше 10⁻⁶',text);self.assertIn('Превышен физический предел',text)
    def test_single_case_directory_selects_only_that_section(self):
        self.case();folder=self.case('B01');out=build(folder,self.root/'single',want_pdf=False,project_root=self.root)
        m=json.loads((out/'report_manifest.json').read_text());self.assertEqual(m['case_ids'],['B01'])
    def test_initial_snapshot_distinct_from_observed_post_warmup(self):
        folder=self.case();path=folder/'run_metadata.json';m=json.loads(path.read_text());m['warmup_s']=300
        m['inputs'] += [{'content':'profile,q_true_w,omega_x_rad_s,h_x_Nms,h_y_Nms,h_z_Nms\ntracking,1,0,0.049,0,0\n'},
                        {'content':'parameter,value,unit,provenance\nwheel_momentum_limit,0.05,N*m*s,test\n'}]
        path.write_text(json.dumps(m));df=pd.read_csv(folder/'telemetry.csv');df['time_abs_s']=df.time_s+300
        df['omega_true_x_rad_s']=.012;df['h_true_x_Nms']=.04;df['h_true_y_Nms']=0;df['h_true_z_Nms']=0;df.to_csv(folder/'telemetry.csv',index=False)
        c=load_series(self.run,project_root=self.root)['B00'];context=report_context(c);get=lambda k:next(r for r in context['initial_rows'] if r['key']==k)
        self.assertEqual(context['time_abs_s'],300);self.assertEqual(get('h')['configured'],[.049,0,0]);self.assertEqual(get('h')['observed'],[.04,0,0])
        self.assertAlmostEqual(get('h_capacity_pct')['configured'][0],98);self.assertAlmostEqual(get('h_capacity_pct')['observed'][0],80)
        self.assertEqual(get('omega_body')['configured'],[0,None,None]);self.assertEqual(get('omega_body')['observed'],[.012,None,None])
    def test_initial_conditions_missing_are_not_invented(self):
        self.case();c=load_series(self.run,project_root=self.root)['B00'];context=report_context(c)
        for r in context['initial_rows']:
            self.assertTrue(all(x is None for x in r['configured']))
        self.assertIn('скорости роторов',context['rotor_note']);self.assertIn('Нет данных',context['rotor_note'])
    def test_external_moment_sum_uses_same_time_samples(self):
        folder=self.case();df=pd.read_csv(folder/'telemetry.csv')
        for stem,values in [('Mgg',[1e-6,2e-6,0]),('Mmag',[-1e-6,-2e-6,0]),('Mtest',[0,0,0])]:
            for x,value in zip('xyz',values):df[f'{stem}_{x}_Nm']=value
        df.to_csv(folder/'telemetry.csv',index=False);c=load_series(self.run,project_root=self.root)['B00'];items={r['key']:r for r in report_context(c)['moments']}
        self.assertAlmostEqual(items['Mgg']['max_norm'],np.sqrt(5)*1e-6);self.assertEqual(items['Mexternal']['max_norm'],0)
        self.assertIn('сохранённая сетка',items['Mexternal']['source'])
    def test_missing_external_component_does_not_create_zero(self):
        folder=self.case();df=pd.read_csv(folder/'telemetry.csv');df['Mgg_x_Nm']=1e-6;df.to_csv(folder/'telemetry.csv',index=False)
        c=load_series(self.run,project_root=self.root)['B00'];context=report_context(c)
        self.assertTrue(all(r['status']=='missing' and r['max_norm'] is None for r in context['moments']))
    def test_report_contains_initial_conditions_and_external_moments(self):
        self.case();out=build(self.run,self.root/'context_report',want_pdf=False,project_root=self.root)
        text=(out/'report.html').read_text();self.assertIn('Заданные НУ',text);self.assertIn('Гравитационно-градиентный момент',text)
        initial=pd.read_csv(out/'initial_conditions.csv');self.assertEqual(set(initial.stage),{'configured','observed'})
        moments=pd.read_csv(out/'external_moments.csv');self.assertTrue(moments.value.isna().all())
    def test_wheel_momentum_uses_signed_components_on_three_axes(self):
        folder=self.case('B07_ON');df=pd.read_csv(folder/'telemetry.csv')
        expected={'x':[.049,.045,.04,.035,.032],'y':[0,-.001,-.002,-.001,0],'z':[0,.003,.001,-.002,-.001]}
        for axis,values in expected.items():df[f'h_true_{axis}_Nms']=values
        df.to_csv(folder/'telemetry.csv',index=False);c=load_series(self.run,project_root=self.root)['B07_ON']
        def capture(fig,axes,case,out,name,caption):
            self.assertEqual(name,'wheel_momentum');self.assertEqual(len(axes),3)
            for ax,axis in zip(axes,'xyz'):
                curves=[line for line in ax.lines if line.get_label()=='Кинетический момент маховика '+axis.upper()]
                self.assertEqual(len(curves),1);np.testing.assert_allclose(curves[0].get_ydata(),expected[axis])
                np.testing.assert_array_equal(curves[0].get_xdata(),df.time_s)
                self.assertIn('Н·м·с',ax.get_ylabel())
            import matplotlib.pyplot as plt
            plt.close(fig)
        with patch('reporting.charts.save',side_effect=capture):wheel_momentum(c,self.root/'unused')
    def test_wheel_momentum_missing_axis_is_not_zero_filled(self):
        folder=self.case();df=pd.read_csv(folder/'telemetry.csv');df['h_true_x_Nms']=.02;df['h_true_z_Nms']=-.01;df.to_csv(folder/'telemetry.csv',index=False)
        c=load_series(self.run,project_root=self.root)['B00'];result=wheel_momentum(c,self.root/'partial')
        self.assertIsNotNone(result);self.assertTrue(result['path'].exists())
        self.assertTrue(any('h_true_y_Nms' in note for note in c.notes))
    def test_experiments_are_collapsed_native_dropdowns(self):
        self.case();self.case('B01');out=build(self.run,self.root/'dropdowns',want_pdf=False,project_root=self.root)
        class DropdownParser(HTMLParser):
            def __init__(self):super().__init__();self.cases=[];self.summaries=0;self.buttons=[]
            def handle_starttag(self,tag,attrs):
                a=dict(attrs)
                if tag=='details' and a.get('class')=='case-report':self.cases.append(a)
                if tag=='summary':self.summaries+=1
                if tag=='button':self.buttons.append(a.get('id'))
        parser=DropdownParser();parser.feed((out/'report.html').read_text())
        self.assertEqual([x['data-case'] for x in parser.cases],['B00','B01']);self.assertTrue(all('open' not in x for x in parser.cases))
        self.assertEqual(parser.summaries,2);self.assertIn('expand-cases',parser.buttons);self.assertIn('collapse-cases',parser.buttons)

if __name__=='__main__':unittest.main()
