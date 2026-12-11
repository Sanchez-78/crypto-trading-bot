"""Exercise the real operator rollback body in disposable files, without SSH/systemd."""
from pathlib import Path
import ast
import hashlib
import json
import tempfile
import sys
from types import SimpleNamespace

root = Path(__file__).resolve().parents[1]
source = root/'_workspace/deploy_stonkfly_remote_20260929.py'
tree = ast.parse(source.read_text(encoding='utf-8'))
functions = [node for node in tree.body if isinstance(node,ast.FunctionDef) and
             node.name in ('digest','target','assert_base','stop_decision_service','apply_decision_status_locked')]
code = compile(ast.Module(body=functions,type_ignores=[]),str(source),'exec')
results=[]
release_id = sys.argv[1] if len(sys.argv) > 1 else 'decision-status-20261015'
assert release_id in ('decision-status-20261015', 'paper-learning-20261019', 'stonkfly-context-20261020')
cases = ['cryptomaster.service', 'cryptomaster-dashboard.service']
if release_id == 'stonkfly-context-20261020':
    cases += ['missing_committed_pair', 'wrong_effective_flag']
for failed_service in cases:
    work = Path(tempfile.mkdtemp(prefix='decision-rollback-',dir=root/'_workspace'))
    assert work.resolve().is_relative_to((root/'_workspace').resolve())
    app,release,backup = work/'app',work/'release',work/'backup'
    app.mkdir(); release.mkdir()
    epoch=app/'local_learning_storage/performance_epoch.json'
    epoch.parent.mkdir();epoch.write_text('{"keep":"history"}')
    archive=work/'artifact';archive.write_bytes(b'artifact')
    dropin=work/'service/snapshot.conf'
    scope=['source.py','new.py']
    (app/'source.py').write_bytes(b'old')
    for name in scope:
        (release/name).write_bytes(b'new')
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
    protected={'stable':'data-code-config'}
    manifest={'release_id':release_id,'base_head':'head','base_branch':'main',
              'expected':{p:digest(app/p) for p in scope},'files':{p:digest(release/p) for p in scope},
              'preserved_stonkfly':protected,'expected_decision_dropin':None}
    (release/'manifest.json').write_text(json.dumps(manifest))
    (release/'stage-passed.json').write_text(json.dumps({'archive_sha256':digest(archive)}))
    states={name:{'MainPID':str(100+i),'ActiveState':'active','ExecMainStatus':'0'} for i,name in enumerate(
            ('cryptomaster.service','cryptomaster-dashboard.service'))}
    starts=[]
    def run(*args,**kwargs):
        if args[:2]==('git','rev-parse'): return 'head'
        if args[:2]==('git','branch'): return 'main'
        if args[:2]==('systemctl','stop'):
            name=args[2]
            failed = name=='cryptomaster.service' or states[name]['ActiveState']=='failed'
            states[name].update(MainPID='0',ActiveState='failed' if failed else 'inactive',ExecMainStatus='143' if name=='cryptomaster.service' and states[name]['ActiveState']=='active' else states[name]['ExecMainStatus'])
            return ''
        if args[:2]==('systemctl','start'):
            name=args[2]; starts.append(name)
            if (app/'source.py').read_bytes()==b'new' and name==failed_service:
                states[name].update(MainPID='0',ActiveState='failed',ExecMainStatus='1')
            else:
                states[name].update(MainPID=str(200+len(starts)),ActiveState='active',ExecMainStatus='0')
            return ''
        if args[:2]==('systemctl','daemon-reload'): return ''
        if args[0]=='journalctl': return '[STONKFLY_INIT] evaluation owned by canonical paper pipeline'
        raise AssertionError(args)
    before_env={key:'true' for key in ('STONKFLY_ENABLED','STONKFLY_PAIRED_ENABLED','PAPER_UNIFIED_ENGINE_ENABLED',
                'PAPER_EVIDENCE_STOP_RULE_ENABLED','PAPER_P0_8_PLUS_LIVE_ENABLED')}
    before_env.update(STONKFLY_MODE='shadow',STONKFLY_VARIANT='frozen',STONKFLY_REWARD_MODE='disabled',
                      MALLOC_ARENA_MAX='2',ARROW_IO_THREADS='1',PAPER_DECISION_SNAPSHOT_ENABLED=None,PAPER_DECISION_SNAPSHOT_GROUP=None)
    if release_id == 'stonkfly-context-20261020':
        before_env.update(PAPER_EVIDENCE_STOP_RULE_ENABLED='false', PAPER_ADAPTIVE_EXPLORATION_ENABLED='true',
                          PAPER_STONKFLY_CONTEXT_ENABLED=None, PAPER_DECISION_SNAPSHOT_ENABLED='true',
                          PAPER_DECISION_SNAPSHOT_GROUP='cryptomaster-dashboard')
    def safe_env():
        if release_id == 'stonkfly-context-20261020':
            if not dropin.exists():
                return dict(before_env)
            assert dropin.read_text() == '[Service]\nEnvironment="PAPER_STONKFLY_CONTEXT_ENABLED=true"\n'
            return {**before_env, 'PAPER_STONKFLY_CONTEXT_ENABLED':
                    'false' if failed_service == 'wrong_effective_flag' else 'true'}
        if release_id == 'paper-learning-20261019':
            return {**before_env, **({'PAPER_ADAPTIVE_EXPLORATION_ENABLED':'true',
                                     'PAPER_EVIDENCE_STOP_RULE_ENABLED':'false'} if dropin.exists() else {})}
        return {**before_env,**({'PAPER_DECISION_SNAPSHOT_ENABLED':'true','PAPER_DECISION_SNAPSHOT_GROUP':'cryptomaster-dashboard'} if dropin.exists() else {})}
    def access(**kwargs):
        assert all(s['ActiveState']=='active' for s in states.values()), 'injected startup failure'
        return {name:dict(state) for name,state in states.items()}
    def api():
        if states['cryptomaster-dashboard.service']['ActiveState']!='active': raise OSError('web down')
        if release_id == 'stonkfly-context-20261020' and (app/'source.py').read_bytes() == b'new':
            return {'decision_status': {
                'known': True, 'stale': False, 'writer_pid': int(states['cryptomaster.service']['MainPID']),
                'generated_at_epoch': 1000, 'decision_engine': {'adaptive_exploration_enabled': True,
                    'evidence_stop_rule_enabled': False, 'neural_context': {'enabled': True,
                        'pairs_received': 0 if failed_service == 'missing_committed_pair' else 1}},
                'stonkfly': {'stonkfly_enabled': True, 'stonkfly_status': 'ready',
                    'stonkfly_variant': 'paired', 'stonkfly_mode': 'shadow', 'stonkfly_checkpoint_valid': True,
                    'stonkfly_execution_allowed': False, 'stonkfly_readiness_eligible': False}}}
        return {'decision_status':None}
    def atomic(path,data,mode=0o644):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    tick=[0]
    def monotonic():
        tick[0]+=11
        return tick[0]
    namespace=dict(Path=Path,hashlib=hashlib,json=json,APP=app,RELEASE=release,BACKUP=backup,
                   ARCHIVE=archive,DROPIN=dropin,SCOPE=scope,DECISION_RELEASE='decision-status-20261015',
                   RELEASE_ID=manifest['release_id'],LEARNING_RELEASE='paper-learning-20261019',
                   NEURAL_RELEASE='stonkfly-context-20261020',
                   learning_preflight=lambda *_:None,
                   run=run,atomic=atomic,safe_env=safe_env,decision_service_access=access,
                   wait_decision_service_access=access,decision_api=api,
                   service_properties=lambda service:dict(states[service]),
                   preserved_stonkfly=lambda:protected,tree_fingerprint=lambda path:{'checkpoint':'preserved'},
                   paper_position_count=lambda:0,journal_pending=lambda:0,
                   time=SimpleNamespace(time=lambda:1000,monotonic=monotonic,sleep=lambda seconds:None))
    exec(code,namespace)
    try:
        namespace['apply_decision_status_locked']()
        raise AssertionError('Injected startup failure did not fail')
    except (AssertionError, RuntimeError) as exc:
        expected_failure = {'missing_committed_pair': 'Fresh decision API / stable neural startup gate failed',
                            'wrong_effective_flag': 'Unrelated effective configuration changed'}.get(
                                failed_service, 'injected startup failure')
        assert str(exc) == expected_failure, repr(exc)
    assert (app/'source.py').read_bytes()==b'old'
    assert not (app/'new.py').exists() and not dropin.exists()
    assert epoch.read_text()=='{"keep":"history"}'
    assert not (release/'deployed.json').exists()
    assert all(s['ActiveState']=='active' and int(s['MainPID'])>0 for s in states.values())
    assert starts.count('cryptomaster.service')==starts.count('cryptomaster-dashboard.service')==2
    assert safe_env() == before_env
    results.append({'failure':failed_service,'source_and_config_restored':True,'both_original_services_started':True,
                    'epoch_unchanged':True,'failed_release_not_marked_deployed':True})
path=root/('_workspace/'+release_id+'-rollback-fixtures.json')
path.write_text(json.dumps({'operator_sha256':digest(source),'cases':results},indent=2))
print(json.dumps(results))
