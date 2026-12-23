import unittest,tempfile,shutil,json,threading,urllib.request,urllib.error,uuid
from pathlib import Path
from tailorbird_rig.config import Project,confined
from tailorbird_rig.store import ReviewStore,atomic,read
from tailorbird_rig.server import make_server
from tailorbird_rig.workflow import activate,handoff,update_issue

class CoreTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)/'project'
  shutil.copytree(Path(__file__).parents[1]/'tailorbird_rig/starter',self.root)
  self.config=self.root/'rig.json';self.store=ReviewStore(self.config)
 def tearDown(self):self.temp.cleanup()
 def event(self,op,ident='mark',**values):return dict(operation=op,operationId=str(uuid.uuid4()),id=ident,**values)
 def add(self,ident='mark',**override):
  mark=dict(revision='v1',page='welcome',device='phone-a',kind='rect',coordinate_space='image-extended',points=[[-.2,.1],[.6,.4]],color='#ff675f',width=3);mark.update(override)
  return self.event('add',ident,mark=mark)
 def test_feedback_lifecycle_and_retry(self):
  add=self.add();self.store.apply(add);self.store.apply(add)
  c=self.event('comment',text='改这里',attachments=[]);self.store.apply(c);self.store.apply(c)
  snapshot=self.store.snapshot();self.assertEqual(len(snapshot['marks']),1);self.assertEqual(len(snapshot['issues']),1)
  self.store.apply(self.event('comment',text='补充'));self.store.apply(self.event('move',points=[[-.1,.2],[.7,.5]]))
  mark=ReviewStore(self.config).snapshot()['marks'][0]
  self.assertEqual(mark['comment']['issueNumber'],1);self.assertEqual(len(mark['geometry_history']),1)
  self.assertEqual(handoff(self.config)['issues'][0]['number'],1)
  update_issue(self.config,1,'已完成（设计）','已调整','screens/phone-a/welcome.png')
  self.assertFalse(handoff(self.config)['issues'])
  update_issue(self.config,1,'已合并处理（并入同类问题）','保留原号与证据','fixture')
  self.assertFalse(handoff(self.config)['issues'])
  self.store.apply(self.event('comment',text='已完成后补充'))
  self.assertEqual(handoff(self.config)['issues'][0]['number'],1)
  self.assertTrue(self.store.snapshot()['issues'][0]['status'].startswith('待处理'))
  self.store.apply(self.event('delete'));self.assertIn('撤回',self.store.snapshot()['issues'][0]['status'])
 def test_design_iterations_keep_public_version_and_require_finalization(self):
  from tailorbird_rig.workflow import iterate,finalize
  data=Project(self.config).raw
  data['version_policy']='draft-until-final'
  data['revisions'][0]['design_version']='V1'
  atomic(self.config,data)
  new=self.root/'designs/edit-one';shutil.copytree(self.root/'designs/v1',new)
  self.store.apply(self.add())
  with self.assertRaisesRegex(ValueError,'iterate'):
   activate(self.config,'v2',new)
  ident=iterate(self.config,new)
  self.assertEqual(Project(self.config).public()['designVersion'],'V1')
  self.assertEqual(Project(self.config).current,ident)
  self.assertEqual(self.store.snapshot()['marks'][0]['revision'],'v1')
  self.assertIn('iterate',handoff(self.config)['version_guidance'])
  another=self.root/'designs/edit-two';shutil.copytree(new,another)
  second=iterate(self.config,another)
  self.assertNotEqual(ident,second)
  self.assertEqual(Project(self.config).public()['designVersion'],'V1')
  with self.assertRaises(ValueError): iterate(self.config,another)
  finalize(self.config,'用户明确说这个功能定稿')
  self.assertEqual(Project(self.config).public()['designStatus'],'final')
  with self.assertRaises(ValueError): iterate(self.config,self.root/'designs/other')
  next_root=self.root/'designs/v2';shutil.copytree(new,next_root)
  activate(self.config,'v2',next_root,new_version=True)
  self.assertEqual(Project(self.config).public()['designVersion'],'V2')

 def test_revision_publication_and_isolation(self):
  self.store.apply(self.add());root=self.root/'designs/v2';shutil.copytree(self.root/'designs/v1',root)
  activate(self.config,'v2',root)
  self.assertEqual(self.store.snapshot()['currentRevision'],'v2');self.assertEqual(self.store.snapshot()['marks'][0]['revision'],'v1')
  with self.assertRaises(ValueError):activate(self.config,'v2',root)
  (root/'screens/phone-a/welcome.png').unlink()
  with self.assertRaises(ValueError):activate(self.config,'v3',root)
  self.assertEqual(Project(self.config).current,'v2')
 def test_technical_specs_follow_design_revisions(self):
  from tailorbird_rig.technical_docs import validate_technical_pages
  project=Project(self.config)
  atomic(self.config,{**project.raw,'require_technical_docs':True})
  old,_=project.revision()
  new=self.root/'designs/v2';shutil.copytree(old,new)
  shutil.copyfile(new/'screens/phone-a/form.png',new/'screens/phone-a/welcome.png')
  with self.assertRaisesRegex(ValueError,'须补齐开发规格'):
   activate(self.config,'v2',new)
  spec={'requirements':[{'id':'FR-01','title':'入口','behavior':['显示入口'],'implementation':['可用时接收点击']}],
        'cases':[{'id':'TC-01','title':'入口可用','requirement':'FR-01','steps':['打开页面'],'expected':['入口可见']}]}
  path=new/'page-docs.json';atomic(path,{'pages':{'welcome':{'technical':spec}}})
  activate(self.config,'v2',new)
  project=Project(self.config)
  validate_technical_pages(project,'v2','welcome')
  handoff_doc=handoff(self.config,'v2','welcome','phone-b')['technical_documents'][0]
  self.assertTrue(handoff_doc['ready'])
  self.assertEqual(handoff_doc['specification'],spec)
  latest=self.root/'designs/v3';shutil.copytree(new,latest)
  shutil.copyfile(old/'screens/phone-b/form.png',latest/'screens/phone-b/welcome.png')
  with self.assertRaisesRegex(ValueError,'同步更新'):
   activate(self.config,'v3',latest)
  self.assertEqual(Project(self.config).current,'v2')
  spec['cases'][0]['expected'].append('手机 B 的按钮在可操作区域内')
  spec['requirements'].append({'id':'FR-02','title':'返回','behavior':['退回主页'],'implementation':['保留输入状态']})
  atomic(latest/'page-docs.json',{'pages':{'welcome':{'technical':spec}}})
  with self.assertRaisesRegex(ValueError,'FR-02'):
   activate(self.config,'v3',latest)
  spec['cases'].append({'id':'TC-02','title':'返回主页','requirement':'FR-02','steps':['按返回键'],'expected':['可见主页']})
  atomic(latest/'page-docs.json',{'pages':{'welcome':{'technical':spec}}})
  activate(self.config,'v3',latest)
  self.assertNotEqual(handoff(self.config,'v2','welcome')['technical_documents'][0]['specification'],spec)
 def test_journal_recovery(self):
  atomic(self.store.root/'review-pending.json',{'issues':{'next_issue_number':9,'issues':[]},'annotations':{'marks':[],'operations':[]}})
  self.store.snapshot();self.assertEqual(read(self.store.root/'issues.json',{})['next_issue_number'],9);self.assertFalse((self.store.root/'review-pending.json').exists())
 def test_page_confirmation_content_and_revision_lifecycle(self):
  from tailorbird_rig.page_checks import snapshot,confirm
  def status():return snapshot(self.store,Project(self.config).current,'phone-a')['pages']['welcome']
  def accept():confirm(self.store,dict(revision=Project(self.config).current,page='welcome',device='phone-a',**{k:status()[k] for k in ('content_sha256','feedback_sha256')}))
  self.assertEqual(status()['status'],'default');accept();self.assertEqual(status()['status'],'confirmed')
  self.assertEqual(snapshot(self.store,'v1','phone-b')['pages']['welcome']['status'],'default')
  for revision,changed in [('v2',False),('v3',True),('v4',False)]:
   directory=self.root/'designs'/revision;shutil.copytree(self.root/'designs/v1',directory)
   if changed:shutil.copyfile(directory/'screens/phone-a/form.png',directory/'screens/phone-a/welcome.png')
   activate(self.config,revision,directory)
   self.assertEqual(status()['status'],'confirmed' if revision=='v2' else 'needs_check')
  self.assertEqual(snapshot(self.store,'v1','phone-a')['pages']['welcome']['status'],'confirmed')
 def test_fixed_feedback_yellow_and_stale_confirmation(self):
  from tailorbird_rig.page_checks import snapshot,confirm
  def status():return snapshot(self.store,'v1','phone-a')['pages']['welcome']
  stale=status();self.store.apply(self.add());self.store.apply(self.event('comment',text='调整标题'))
  with self.assertRaises(ValueError):confirm(self.store,dict(revision='v1',page='welcome',device='phone-a',**{k:stale[k] for k in ('content_sha256','feedback_sha256')}))
  self.assertEqual(status()['status'],'needs_work')
  update_issue(self.config,1,'已完成（设计）','标题已调整','synthetic fixture')
  self.assertEqual(status()['status'],'needs_check')
  confirm(self.store,dict(revision='v1',page='welcome',device='phone-a',**{k:status()[k] for k in ('content_sha256','feedback_sha256')}))
  self.assertEqual(status()['status'],'confirmed')
  self.store.apply(self.event('comment',text='再调整字号'));self.assertEqual(status()['status'],'needs_work')
 def test_changed_accepted_design_stays_yellow_until_reviewed(self):
  from tailorbird_rig.page_checks import snapshot,confirm
  def status(revision):
   return snapshot(ReviewStore(self.config),revision,'phone-a','welcome',True)
  def accept(revision,desired=True):
   check=status(revision)['pages']['welcome']
   confirm(self.store,dict(revision=revision,page='welcome',device='phone-a',confirmed=desired,**check))
  accept('v1')
  v2=self.root/'designs/v2';shutil.copytree(self.root/'designs/v1',v2)
  shutil.copyfile(v2/'screens/phone-a/form.png',v2/'screens/phone-a/welcome.png')
  activate(self.config,'v2',v2)
  changed=status('v2')
  self.assertEqual(changed['pages']['welcome']['status'],'needs_check')
  self.assertEqual(changed['pages']['welcome']['review_reason'],'design_changed')
  self.assertTrue(changed['progress']['welcome']['needs_check'])
  self.assertEqual(changed['device_statuses']['welcome']['phone-b'],'default')
  self.store.apply(self.add(revision='v2'))
  self.assertEqual(status('v2')['pages']['welcome']['status'],'needs_work')
  self.store.apply(self.event('delete'))
  self.assertEqual(status('v2')['pages']['welcome']['status'],'needs_check')
  accept('v2')
  v3=self.root/'designs/v3';shutil.copytree(v2,v3);activate(self.config,'v3',v3)
  self.assertEqual(status('v3')['pages']['welcome']['status'],'confirmed')
  accept('v3',False)
  v4=self.root/'designs/v4';shutil.copytree(self.root/'designs/v1',v4);activate(self.config,'v4',v4)
  self.assertEqual(status('v4')['pages']['welcome']['status'],'default')
 def test_progress_counts_every_page_device_and_bare_mark(self):
  from tailorbird_rig.page_checks import snapshot,confirm
  _,manifest=Project(self.config).revision('v1')
  total=len(manifest['states'])*len(manifest['devices'])
  for page in manifest['states']:
   for device in manifest['devices']:
    ident=device['id']
    check=snapshot(self.store,'v1',ident)['pages'][page]
    confirm(self.store,dict(revision='v1',page=page,device=ident,**check))
  progress=snapshot(self.store,'v1','phone-b')
  self.assertEqual(progress['overall'],dict(confirmed=total,total=total,needs_check=False,needs_work=False))
  self.store.apply(self.add())
  progress=snapshot(self.store,'v1','phone-b')
  self.assertEqual(progress['pages']['welcome']['status'],'confirmed')
  self.assertEqual(progress['progress']['welcome'],dict(confirmed=6,total=7,needs_check=False,needs_work=True))
  self.assertEqual(progress['overall'],dict(confirmed=total-1,total=total,needs_check=False,needs_work=True))
  check=snapshot(self.store,'v1','phone-a')['pages']['welcome']
  confirm(self.store,dict(revision='v1',page='welcome',device='phone-a',**check))
  self.assertEqual(snapshot(self.store,'v1','phone-b')['overall']['confirmed'],total)
 def test_batch_confirmation_rejects_stale_device_without_partial_writes(self):
  from tailorbird_rig.page_checks import snapshot,confirm
  event=dict(revision='v1',page='welcome',device='phone-a')
  def current():
   return snapshot(self.store,'v1','phone-a','welcome')
  before=current()
  total=before['progress']['welcome']['total']
  self.store.apply(self.add(device='phone-b'))
  with self.assertRaisesRegex(ValueError,'changed'):
   confirm(self.store,dict(event,batch_sha256=before['batch_sha256']))
  self.assertEqual(current()['overall']['confirmed'],0)
  result=confirm(self.store,dict(event,batch_sha256=current()['batch_sha256']))
  self.assertEqual(result['progress']['welcome']['confirmed'],total)
  self.assertEqual(result['overall']['confirmed'],total)
  other=current()['pages']['done']
  confirm(self.store,dict(event,page='done',**other))
  result=confirm(self.store,dict(event,batch_sha256=current()['batch_sha256'],confirmed=False))
  self.assertEqual(result['progress']['welcome']['confirmed'],0)
  self.assertEqual(result['device_statuses']['welcome']['phone-b'],'needs_work')
  self.assertEqual(result['progress']['done']['confirmed'],1)
 def test_scoped_confirmation_does_not_compute_other_pages(self):
  from unittest.mock import patch
  from tailorbird_rig.page_checks import _Review, snapshot, confirm
  original=_Review.status
  def only_welcome(review,page,*args,**kwargs):
   self.assertEqual(page,'welcome')
   return original(review,page,*args,**kwargs)
  with patch.object(_Review,'status',only_welcome):
   result=snapshot(self.store,'v1','phone-a','welcome',page_only=True)
   result=confirm(self.store,dict(revision='v1',page='welcome',device='phone-a',scope='page',
                                batch_sha256=result['batch_sha256']))
  self.assertEqual(list(result['progress']),['welcome'])
  self.assertIsNone(result['overall'])
  self.assertEqual(result['progress']['welcome']['confirmed'],7)
 def test_alpha_requires_passing_evidence_or_explicit_exclusions(self):
  project=Project(self.config);root,manifest=project.revision('v1')
  entry=dict(status='alpha',environment='simulator',result='passed',build='test',
             summary='Form passed',screenshot='screens/phone-a/form.png')
  data={'pages':{'form':{'phone-a':entry}}}
  path=root/'implementation-evidence.json'
  atomic(path,data)
  with self.assertRaisesRegex(ValueError,'Missing Alpha simulator evidence'):
   project.validate_assets()
  data['exclusions']={'form':{d['id']:{'kind':'not_implemented','reason':'Fixture implements A only'}
                              for d in manifest['devices'] if d['id']!='phone-a'}}
  atomic(path,data)
  self.assertGreater(project.validate_assets(),0)
  with self.assertRaisesRegex(ValueError,'页面未登记'):
   project.validate_assets(require_alpha=True)
  for page in set(manifest['states'])-{'form'}:
   data['pages'][page]={}
   data['exclusions'][page]={d['id']:{'kind':'out_of_scope','reason':'Fixture only covers the form'}
                             for d in manifest['devices']}
  atomic(path,data)
  self.assertGreater(project.validate_assets(require_alpha=True),0)
  entry['result']='failed'
  atomic(path,data)
  with self.assertRaisesRegex(ValueError,'Expected passing Alpha simulator evidence'):
   project.validate_assets()
 def test_changed_device_preserves_other_confirmations_and_alpha(self):
  from tailorbird_rig.implementation import implementation_report
  from tailorbird_rig.page_checks import snapshot,confirm
  v1,manifest=Project(self.config).revision('v1')
  devices=[d['id'] for d in manifest['devices']]
  pages={}
  for page in manifest['states']:
   pages[page]={}
   for device in devices:
    screenshot=f'evidence/{device}/{page}.png'
    target=v1/screenshot
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(v1/f'screens/{device}/{page}.png',target)
    pages[page][device]=dict(status='alpha',environment='simulator',result='passed',build='fixture.1',
                             summary='Passed',screenshot=screenshot)
   check=snapshot(self.store,'v1',devices[0],page,page_only=True)
   confirm(self.store,dict(revision='v1',page=page,device=devices[0],batch_sha256=check['batch_sha256']))
  atomic(v1/'implementation-evidence.json',{'pages':pages})
  v2=self.root/'designs/v2';shutil.copytree(v1,v2)
  shutil.copyfile(v2/'screens/phone-a/form.png',v2/'screens/phone-a/welcome.png')
  # This revision copied stale evidence for the changed page, and omitted evidence for other pages.
  evidence=v2/'implementation-evidence.json'
  atomic(evidence,{'pages':{'welcome':pages['welcome']}})
  activate(self.config,'v2',v2)
  project=Project(self.config)
  review=snapshot(self.store,'v2','phone-b')['progress']
  self.assertEqual(review['welcome']['confirmed'],len(devices)-1)
  self.assertEqual(review['form']['confirmed'],len(devices))
  self.assertEqual(snapshot(self.store,'v1','phone-b')['progress']['welcome']['confirmed'],len(devices))
  report=implementation_report(project,'v2')['pages']
  self.assertNotIn('phone-a',report['welcome'])
  self.assertEqual(len(report['welcome']),len(devices)-1)
  self.assertEqual(report['form']['phone-b']['revision'],'v1')
  self.assertEqual(len(implementation_report(project,'v1')['pages']['welcome']),len(devices))
  with self.assertRaisesRegex(ValueError,'待重测'):
   project.validate_assets(require_alpha=True)
  for entry in pages['welcome'].values():entry['build']='fixture.2'
  atomic(evidence,{'pages':{'welcome':pages['welcome']}})
  self.assertEqual(len(implementation_report(project,'v2')['pages']['welcome']),len(devices))
  self.assertGreater(project.validate_assets(require_alpha=True),0)
 def test_multi_platform_development_progress_and_invalidation(self):
  from tailorbird_rig.implementation import implementation_report
  v1,manifest=Project(self.config).revision('v1')
  platforms=[
   {'id':'harmonyos','label':'鸿蒙','devices':['phone-a','fold-a-closed','fold-a-open']},
   {'id':'ios','label':'iOS','devices':['phone-b','fold-b-closed','fold-b-open']},
   {'id':'android','label':'安卓','devices':['phone-a']},
  ]
  done=lambda b,s:{'status':'done','build':b,'summary':s}
  data={
   'platforms':platforms,
   'pages':{
    'form':{
     'phone-a':{'platforms':{'harmonyos':done('hm.1','鸿蒙直板完成'),'android':done('an.1','安卓直板完成')}},
     'phone-b':{'platforms':{'ios':done('ios.1','iOS 直板完成')}},
    }
   },
   'exclusions':{
    'form':{'fold-a-open':{'platforms':{'harmonyos':{'kind':'out_of_scope','reason':'暂不适配展开态'}}}}
   }
  }
  atomic(v1/'implementation-evidence.json',data)
  project=Project(self.config)
  self.assertGreater(project.validate_assets(),0)
  report=implementation_report(project,'v1')
  self.assertEqual([p['id'] for p in report['platforms']],['harmonyos','ios','android'])
  self.assertEqual(set(report['pages']['form']['phone-a']['platforms']),{'harmonyos','android'})
  self.assertEqual(report['exclusions']['form']['fold-a-open']['platforms']['harmonyos']['kind'],'out_of_scope')
  with self.assertRaisesRegex(ValueError,'开发进度验收未完成'):
   project.validate_assets(require_alpha=True)
  # Inapplicable platform on device is rejected.
  bad=json.loads((v1/'implementation-evidence.json').read_text())
  bad['pages']['form']['phone-b']['platforms']['harmonyos']=done('hm.1','invalid')
  atomic(v1/'implementation-evidence.json',bad)
  with self.assertRaisesRegex(ValueError,'Unknown or inapplicable platform'):
   project.validate_assets()
  atomic(v1/'implementation-evidence.json',data)
  # Changing phone-a image invalidates phone-a across platforms while preserving phone-b (including inheritance).
  v2=self.root/'designs/v2';shutil.copytree(v1,v2)
  shutil.copyfile(v2/'screens/phone-a/welcome.png',v2/'screens/phone-a/form.png')
  v2_data=json.loads((v2/'implementation-evidence.json').read_text())
  del v2_data['pages']['form']['phone-b']
  atomic(v2/'implementation-evidence.json',v2_data)
  activate(self.config,'v2',v2)
  report_v2=implementation_report(Project(self.config),'v2')
  self.assertNotIn('phone-a',report_v2['pages'].get('form',{}))
  self.assertIn('ios',report_v2['pages']['form']['phone-b']['platforms'])
  self.assertEqual(report_v2['pages']['form']['phone-b']['platforms']['ios']['revision'],'v1')
 def test_live_preview_validation_and_confirmation_history(self):
  from tailorbird_rig.page_checks import snapshot,confirm
  root=self.root/'designs/v1'
  manifest=read(root/'coverage.json',{})
  manifest['live_previews']={'welcome':'../escape.html'}
  atomic(root/'coverage.json',manifest)
  with self.assertRaisesRegex(ValueError,'relative HTML path'):
   Project(self.config).validate_assets()
  manifest['live_previews']={'welcome':'preview.html'}
  atomic(root/'coverage.json',manifest)
  with self.assertRaisesRegex(ValueError,'Missing live preview HTML'):
   Project(self.config).validate_assets()
  (root/'preview.html').write_text('<button>Check</button>')
  Project(self.config).validate_assets()
  for device in ('phone-a','phone-b'):
   check=snapshot(self.store,'v1',device)['pages']['welcome']
   confirm(self.store,dict(revision='v1',page='welcome',device=device,**check))
  v2=self.root/'designs/v2'
  shutil.copytree(root,v2)
  manifest['devices'][0]['w']+=10
  atomic(v2/'coverage.json',manifest)
  activate(self.config,'v2',v2)
  self.assertEqual(snapshot(self.store,'v2','phone-a')['pages']['welcome']['status'],'needs_check')
  self.assertEqual(snapshot(self.store,'v2','phone-b')['pages']['welcome']['status'],'confirmed')
  v3=self.root/'designs/v3'
  shutil.copytree(v2,v3)
  (v3/'preview.html').write_text('<button>Changed</button>')
  activate(self.config,'v3',v3)
  self.assertEqual(snapshot(self.store,'v3','phone-b')['pages']['welcome']['status'],'needs_check')
  self.assertEqual(snapshot(self.store,'v1','phone-a')['pages']['welcome']['status'],'confirmed')
 def test_withdrawing_inherited_confirmation_keeps_history(self):
  from tailorbird_rig.page_checks import snapshot,confirm
  def set_checked(revision,desired):
   check=snapshot(self.store,revision,'phone-a')['pages']['welcome']
   return confirm(self.store,dict(revision=revision,page='welcome',device='phone-a',confirmed=desired,**check))
  set_checked('v1',True)
  for revision in ('v2','v3'):
   directory=self.root/'designs'/revision;shutil.copytree(self.root/'designs/v1',directory)
   activate(self.config,revision,directory)
   if revision=='v2':
    self.assertEqual(snapshot(self.store,'v2','phone-b')['device_statuses']['welcome']['phone-a'],'confirmed')
    withdrawn=set_checked('v2',False)
    self.assertEqual(withdrawn['device_statuses']['welcome']['phone-a'],'default')
    self.assertEqual(withdrawn['overall']['confirmed'],0)
  self.assertEqual(snapshot(self.store,'v3','phone-a')['pages']['welcome']['status'],'default')
  self.assertEqual(snapshot(self.store,'v1','phone-a')['pages']['welcome']['status'],'confirmed')
  self.assertEqual(set_checked('v3',True)['overall']['confirmed'],1)
 def test_reports_docs_refresh_and_legacy_confirmations_are_independent(self):
  from tailorbird_rig.page_checks import snapshot,confirm,_RevisionContent
  from tailorbird_rig.implementation import implementation_report
  root,manifest=Project(self.config).revision()
  docs={'pages':{'form':{'product':['提交表单'],'test':['输入合法数据并提交']}}}
  atomic(root/'page-docs.json',docs)
  for device in ('phone-a','phone-b'):
   check=snapshot(self.store,'v1',device)['pages']['form']
   confirm(self.store,dict(revision='v1',page='form',device=device,**check))
  # Read existing page-wide records without overwriting the user's original history.
  records=read(self.store.root/'page-checks.json',{})
  content=_RevisionContent(Project(self.config),'v1')
  records['records'][0]['content_sha256']=content.page_digest('form')
  records['records'][0].pop('content_scope')
  atomic(self.store.root/'page-checks.json',records)
  entry=dict(status='alpha',environment='simulator',result='passed',build='test.1',
             summary='通过',screenshot='screens/phone-a/form.png')
  evidence={'pages':{'form':{'phone-a':entry}},
            'exclusions':{'form':{d['id']:{'kind':'not_implemented','reason':'测试夹具仅实现 A'}
                                  for d in manifest['devices'] if d['id']!='phone-a'}}}
  atomic(root/'implementation-evidence.json',evidence)
  self.assertEqual(implementation_report(Project(self.config),'v1')['pages']['form']['phone-a']['build'],'test.1')
  self.assertEqual(snapshot(ReviewStore(self.config),'v1','phone-b')['progress']['form']['confirmed'],2)
  latest=self.root/'designs/v2';shutil.copytree(root,latest)
  docs['pages']['form']['test'].append('增加边界用例')
  atomic(latest/'page-docs.json',docs)
  activate(self.config,'v2',latest)
  self.assertEqual(snapshot(ReviewStore(self.config),'v2','phone-a')['progress']['form']['confirmed'],2)
  self.assertEqual(implementation_report(Project(self.config),'v2')['pages']['form'],{})
  entry['build']='test.2'
  atomic(latest/'implementation-evidence.json',evidence)
  self.assertEqual(implementation_report(Project(self.config),'v2')['pages']['form']['phone-a']['build'],'test.2')
  self.assertEqual(snapshot(ReviewStore(self.config),'v2','phone-a')['progress']['form']['confirmed'],2)
  checks=read(self.store.root/'page-checks.json',{})
  self.assertEqual(checks,records)
 def test_multiple_store_instances_serialize_issue_numbers(self):
  def write(n):
   store=ReviewStore(self.config);store.apply(self.add(str(n)));store.apply(self.event('comment',str(n),text=str(n)))
  threads=[threading.Thread(target=write,args=(n,)) for n in range(10)]
  for t in threads:t.start()
  for t in threads:t.join()
  self.assertEqual(sorted(i['number'] for i in self.store.snapshot()['issues']),list(range(1,11)))
 def test_invalid_geometry_and_path_escape(self):
  with self.assertRaises(ValueError):self.store.apply(self.add(points=[[float('nan'),0],[0,0]]))
  with self.assertRaises(ValueError):self.store.apply(self.add(kind='rect',points=[[0,0]]))
  with self.assertRaises(ValueError):confined(self.root,'../private.txt')
  (self.root/'outside').symlink_to(self.root.parent,target_is_directory=True)
  with self.assertRaises(ValueError):confined(self.root,'outside/private.txt')
 def test_server_routes_and_write_origin(self):
  server=make_server(self.config,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
  try:
   self.assertEqual(json.load(urllib.request.urlopen(base+'/api/project'))['revision'],'v1')
   self.assertEqual(urllib.request.urlopen(base+'/revisions/v1/screens/phone-a/welcome.png').status,200)
   self.assertTrue(urllib.request.urlopen(base+'/revisions/v1/index.html').geturl().endswith('/?revision=v1'))
   with self.assertRaises(urllib.error.HTTPError) as err:urllib.request.urlopen(base+'/assets/../../rig.json')
   self.assertEqual(err.exception.code,404)
   request=urllib.request.Request(base+'/api/annotations',data=json.dumps(self.add()).encode(),headers={'Content-Type':'application/json','Origin':'https://external.example'})
   with self.assertRaises(urllib.error.HTTPError) as err:urllib.request.urlopen(request)
   self.assertEqual(err.exception.code,403)
   request=urllib.request.Request(base+'/api/images',data=b'invalid',headers={'Content-Type':'image/png'})
   with self.assertRaises(urllib.error.HTTPError) as err:urllib.request.urlopen(request)
   self.assertEqual(err.exception.code,400)
   with self.assertRaises(ValueError):make_server(self.config,0)
  finally:server.shutdown();server.server_close();server.workspace_lock.close();thread.join()

if __name__=='__main__':unittest.main()

class AnimationAndGuardTests(unittest.TestCase):
 def test_shared_component_registry_and_publish_validation(self):
  from tailorbird_rig.components import validate,load
  import copy
  with tempfile.TemporaryDirectory() as t:
   root=Path(t)/'project';shutil.copytree(Path(__file__).parents[1]/'tailorbird_rig/starter',root);config=root/'rig.json';project=Project(config)
   bundle=load(project);self.assertFalse(bundle['example']);self.assertEqual(len(bundle['system']['components']),9)
   invalid=copy.deepcopy(bundle['system']);invalid['components'].append(copy.deepcopy(invalid['components'][0]))
   with self.assertRaises(ValueError):validate(invalid)
   invalid=copy.deepcopy(bundle['system']);invalid['components'][-1]['children']=['confirm-actions']
   with self.assertRaises(ValueError):validate(invalid)
   candidate=root/'designs/v2';shutil.copytree(root/'designs/v1',candidate);manifest=json.loads((candidate/'coverage.json').read_text());manifest['component_usage']={'welcome':['unknown-control']};atomic(candidate/'coverage.json',manifest)
   with self.assertRaises(ValueError):activate(config,'v2',candidate)
   self.assertEqual(Project(config).current,'v1')
   manifest['component_usage']={'welcome':['primary-action:loading']};atomic(candidate/'coverage.json',manifest);activate(config,'v2',candidate)
   self.assertEqual(load(Project(config))['usage']['welcome'],['primary-action:loading'])
   self.assertIn('公共元素集',handoff(config)['markdown'])
 def test_component_changes_invalidate_page_acceptance(self):
  from tailorbird_rig.page_checks import snapshot,confirm
  with tempfile.TemporaryDirectory() as t:
   root=Path(t)/'project';shutil.copytree(Path(__file__).parents[1]/'tailorbird_rig/starter',root);config=root/'rig.json';store=ReviewStore(config)
   v1=root/'designs/v1';manifest=read(v1/'coverage.json',{})
   manifest['component_usage']={'welcome':['primary-action'],'form':['secondary-action']}
   atomic(v1/'coverage.json',manifest)
   for page in ('welcome','form'):
    item=snapshot(store,'v1','phone-a')['pages'][page];confirm(store,dict(revision='v1',page=page,device='phone-a',**item))
   candidate=root/'designs/v2';shutil.copytree(v1,candidate)
   system=read(candidate/'design-system.json',{})
   next(c for c in system['components'] if c['id']=='primary-action')['tokens']={'radius':24}
   atomic(candidate/'design-system.json',system);activate(config,'v2',candidate)
   self.assertEqual(snapshot(store,'v2','phone-a')['pages']['welcome']['status'],'needs_check')
   self.assertEqual(snapshot(store,'v2','phone-a')['pages']['form']['status'],'confirmed')
 def test_authoring_and_rebuild(self):
  from tailorbird_rig.lottie_tools import build_animation,inspect_animation,create_bundle
  for motion in ['bounce','pulse','draw']:
   data=build_animation(motion=motion);self.assertFalse(inspect_animation(data)['errors']);self.assertEqual(data['v'],'5.12.2')
  with tempfile.TemporaryDirectory() as t:
   path=Path(t)/'motion';create_bundle(path,{'motion':'draw'})
   self.assertTrue((path/'generator.py').is_file());self.assertTrue((path/'inspection.json').is_file())
  self.assertTrue(inspect_animation({'w':0,'h':50,'fr':60,'ip':0,'op':20,'layers':[]})['errors'])
  data=build_animation();data['layers'][0]['ks']['p']['x']='alert(1)';self.assertTrue(inspect_animation(data)['errors'])
 def test_framework_integrity_gate(self):
  from unittest.mock import patch
  from tailorbird_rig import guard
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);(root/'core.js').write_text('stable')
   with patch.object(guard,'ROOT',root),patch.object(guard,'LOCK',root/'framework.lock.json'):
    guard.seal('fixture');self.assertTrue(guard.verify()['ok']);(root/'core.js').write_text('modified')
    with self.assertRaises(ValueError):guard.verify()
 def test_themes_configuration_validation(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t)/'project';shutil.copytree(Path(__file__).parents[1]/'tailorbird_rig/starter',root);config=root/'rig.json'
   base=read(config,{})
   self.assertIsNone(Project(config).public()['themes'])
   valid={**base,'themes':{'label':'主题','default':'alpha','items':[
    {'id':'alpha','label':'蓝主题','prefix':'alpha-','accent':'#1478ff','label_prefixes':['蓝 · ']},
    {'id':'beta','label':'橙主题','prefix':'beta-','accent':'#ff6600','label_prefixes':['橙 · ']},
   ]}}
   atomic(config,valid)
   pub=Project(config).public()['themes']
   self.assertEqual(pub['default'],'alpha')
   self.assertEqual([item['id'] for item in pub['items']],['alpha','beta'])
   bad_accent={**base,'themes':{'items':[{'id':'a','label':'A','prefix':'a-','accent':'red'}]}}
   atomic(config,bad_accent)
   with self.assertRaisesRegex(ValueError,'accent'):Project(config)
   bad_default={**base,'themes':{'default':'missing','items':[{'id':'a','label':'A','prefix':'a-'}]}}
   atomic(config,bad_default)
   with self.assertRaisesRegex(ValueError,'default'):Project(config)
 def test_live_draft_configuration_validation(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t)/'project';shutil.copytree(Path(__file__).parents[1]/'tailorbird_rig/starter',root);config=root/'rig.json'
   base=read(config,{})
   self.assertIsNone(Project(config).public()['liveDraft'])
   (root/'designs/v1/flow.html').write_text('<!doctype html><title>flow</title>')
   valid={**base,'themes':{'items':[{'id':'a','label':'A','prefix':'a-'}]},
          'live_draft':{'id':'full-flow','label':'完整动态设计稿','description':'全模块可点','url':'flow.html',
                        'states':{'a':'welcome'},'section_label':'静态设计稿','prefer_static_pages':True}}
   atomic(config,valid)
   pub=Project(config).public()['liveDraft']
   self.assertEqual(pub['id'],'full-flow')
   self.assertTrue(pub['prefer_static_pages'])
   bad_url={**base,'live_draft':{'label':'完整动态设计稿','url':'../escape.html'}}
   atomic(config,bad_url)
   with self.assertRaisesRegex(ValueError,'relative HTML'):Project(config)
   bad_theme={**base,'themes':{'items':[{'id':'a','label':'A','prefix':'a-'}]},
              'live_draft':{'label':'完整动态设计稿','url':'flow.html','states':{'missing':'welcome'}}}
   atomic(config,bad_theme)
   with self.assertRaisesRegex(ValueError,'theme'):Project(config)
