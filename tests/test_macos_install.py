"""Disposable homes only: the macOS installer never touches the real home or launchd here."""
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('macos_installer',Path(__file__).parents[1]/'scripts/install-macos.py')
installer=importlib.util.module_from_spec(spec);spec.loader.exec_module(installer)
REPO=Path(__file__).parents[1]
# Real signing on macOS; elsewhere there is no codesign and bundles stay unsigned.
SIGNER=None if shutil.which('codesign') else (lambda app:None)


def snapshot(root):
    return {str(p.relative_to(root)):(p.read_bytes(),p.stat().st_mode&0o777) if p.is_file() else None for p in sorted(root.rglob('*'))}


class MacInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name).resolve()
        self.home=self.root/'home';self.home.mkdir()
        self.menubar=self.root/'build/PitPat.app'
        executable=self.menubar/'Contents/MacOS/PitPatMenuBar';executable.parent.mkdir(parents=True)
        shutil.copy(REPO/'integration/macos/PitPatMenuBar/Info.plist',self.menubar/'Contents/Info.plist')
        executable.write_text('#!/bin/sh\nexit 0\n');executable.chmod(0o755)
        self.launcher=self.root/'build/PitPatSafety';self.launcher.write_text('#!/bin/sh\nexit 0\n');self.launcher.chmod(0o755)
        (self.home/'Library/Logs').mkdir(parents=True)
        self.bin=self.home/'.local/bin';self.bin.mkdir(parents=True);(self.bin/'other').write_text('keep')
        self.manifest=self.root/'manifest.json'
        self.before=snapshot(self.home)

    def tearDown(self):self.temp.cleanup()

    def plan(self):return installer.plan(self.home,REPO,self.menubar,self.launcher)

    def apply(self):
        plan=self.plan();installer.apply(plan,self.home,self.manifest,SIGNER);return plan

    def rollback(self,**kwargs):
        return installer.rollback(json.loads(self.manifest.read_text()),self.home,services=kwargs.pop('services',dict),**kwargs)

    def test_plan_writes_nothing_and_fills_every_placeholder(self):
        plan=self.plan()
        self.assertEqual(snapshot(self.home),self.before)
        for item in plan['operations']:
            if not item['path'].endswith(('PitPatMenuBar','MacOS/pitpat-safety')):self.assertIsNone(installer.PLACEHOLDER.search(installer.unpacked(item['after'])),item['path'])
        bridge=plistlib.loads(installer.unpacked(plan['operations'][1]['after']))
        self.assertEqual(bridge['ProgramArguments'][0],str(REPO/'.venv/bin/python'))
        self.assertEqual(bridge['StandardOutPath'],str(self.home/'Library/Logs/PitPat/bridge.log'))
        safety=plistlib.loads(installer.unpacked(plan['operations'][0]['after']))
        self.assertEqual(safety['ProgramArguments'],[str(self.home/'Applications/PitPat.app/Contents/Helpers/PitPat Safety.app/Contents/MacOS/pitpat-safety')])
        script=next(item for item in plan['operations'] if item['path'].endswith('Resources/pitpat-safety'))
        self.assertIn('-m bridge.safety_main',installer.unpacked(script['after']).decode())
        self.assertIn('Next steps (not run):',installer.next_steps(self.home))

    def test_apply_creates_targets_with_modes_and_rollback_restores_exactly(self):
        self.apply()
        self.assertEqual(list((self.home/'Applications').iterdir()),[self.home/'Applications/PitPat.app'])
        modes={'Library/LaunchAgents/com.gberfield.pitpat.safety.plist':0o644,'Library/LaunchAgents/com.gberfield.pitpat.bridge.plist':0o644,
               '.local/bin/pitpat':0o755,'Applications/PitPat.app/Contents/Helpers/PitPat Safety.app/Contents/Info.plist':0o644,
               'Applications/PitPat.app/Contents/Helpers/PitPat Safety.app/Contents/MacOS/pitpat-safety':0o755,'Applications/PitPat.app/Contents/Helpers/PitPat Safety.app/Contents/Resources/pitpat-safety':0o755,
               'Applications/PitPat.app/Contents/Info.plist':0o644,'Applications/PitPat.app/Contents/MacOS/PitPatMenuBar':0o755}
        for path,mode in modes.items():self.assertEqual((self.home/path).stat().st_mode&0o777,mode,path)
        self.assertEqual((self.home/'Library/Logs/PitPat').stat().st_mode&0o777,0o700)
        self.assertEqual(self.manifest.stat().st_mode&0o777,0o600)
        self.assertIn('cd '+str(REPO)+' ',(self.home/'.local/bin/pitpat').read_text().replace("'",''))
        if SIGNER is None:
            for app in ('PitPat.app/Contents/Helpers/PitPat Safety.app','PitPat.app'):
                check=subprocess.run(['codesign','--verify','--deep','--strict',str(self.home/'Applications'/app)],capture_output=True,text=True)
                self.assertEqual(check.returncode,0,check.stderr)
            self.assertTrue((self.home/'Applications/PitPat.app/Contents/_CodeSignature/CodeResources').exists())
        state=self.home/'Library/Logs/PitPat/bridge.log';state.write_text('kept')
        walks=self.home/'.local/state/pitpat/walks.sqlite3';walks.parent.mkdir(parents=True);walks.write_bytes(b'keep records')
        self.assertEqual(self.rollback(),[])
        self.assertEqual(state.read_text(),'kept');self.assertEqual(walks.read_bytes(),b'keep records')
        for name in ('Library/LaunchAgents','Applications'):self.assertFalse((self.home/name).exists(),name)
        after=snapshot(self.home)
        for name in ('Library/Logs/PitPat','Library/Logs/PitPat/bridge.log','.local/state','.local/state/pitpat','.local/state/pitpat/walks.sqlite3'):after.pop(name)
        self.assertEqual(after,self.before)

    def test_reapply_over_previous_install_and_rollback_restores_previous_bytes(self):
        self.apply();first=snapshot(self.home)
        (self.home/'.local/bin/pitpat').write_text('#!/bin/sh\n# older helper\n')
        self.manifest,older=self.root/'second.json',(self.home/'.local/bin/pitpat').read_bytes()
        self.apply();self.rollback()
        self.assertEqual((self.home/'.local/bin/pitpat').read_bytes(),older)
        restored=snapshot(self.home);first['.local/bin/pitpat']=(older,0o755)
        self.assertEqual(restored,first)

    def test_siri_metadata_round_trip(self):
        for relative in installer.METADATA:
            path=self.menubar/relative
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(relative)
        self.apply()
        for relative in installer.METADATA:
            self.assertEqual((self.home/installer.MENUBAR_APP/relative).read_text(),relative)
        self.rollback()
        self.assertFalse((self.home/'Applications').exists())

    def test_outer_signing_failure_leaves_previous_install_intact(self):
        self.apply()
        before=snapshot(self.home)
        calls=[]
        def fail_outer(app):
            calls.append(app.name)
            if app.name=='PitPat Safety.app':
                (app/'Contents/MacOS/pitpat-safety').write_bytes(b'signed helper')
            else:
                (app/'Contents/MacOS/PitPatMenuBar').write_bytes(b'partial signature')
                raise OSError('outer signing failed')
        manifest=self.root/'upgrade.json'
        with self.assertRaisesRegex(ValueError,'outer signing failed'):
            installer.apply(self.plan(),self.home,manifest,fail_outer)
        self.assertEqual(calls,['PitPat Safety.app','PitPat.app'])
        self.assertFalse(manifest.exists())
        self.assertEqual(snapshot(self.home),before)
        self.rollback()

    def test_new_metadata_after_planning_is_never_adopted(self):
        for relative in installer.METADATA:
            plan=self.plan()
            path=self.home/installer.MENUBAR_APP/relative
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b'user data')
            before=snapshot(self.home)
            with self.assertRaisesRegex(ValueError,'drift'):
                installer.apply(plan,self.home,self.manifest,SIGNER)
            self.assertFalse(self.manifest.exists())
            self.assertEqual(snapshot(self.home),before)
            path.unlink()

    def test_metadata_created_during_signing_is_preserved(self):
        path=self.home/installer.MENUBAR_APP/installer.METADATA[0]
        def concurrent_write(app):
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b'concurrent')
        with self.assertRaisesRegex(ValueError,'drift'):
            installer.apply(self.plan(),self.home,self.manifest,concurrent_write)
        self.assertFalse(self.manifest.exists())
        self.assertEqual(path.read_bytes(),b'concurrent')

    def test_reinstall_repairs_mode_and_rollback_restores_it(self):
        # A deterministic signer keeps the executable bytes identical.
        installer.apply(self.plan(),self.home,self.manifest,lambda app:None)
        launcher=self.home/installer.SAFETY_APP/'Contents/MacOS/pitpat-safety'
        launcher.chmod(0o644)
        self.manifest=self.root/'upgrade.json'
        plan=self.plan()
        installer.apply(plan,self.home,self.manifest,lambda app:None)
        self.assertEqual(launcher.stat().st_mode&0o777,0o755)
        self.rollback()
        self.assertEqual(launcher.stat().st_mode&0o777,0o644)
        self.rollback()
        self.assertEqual(launcher.stat().st_mode&0o777,0o644)

    def test_permission_only_edit_during_signing_refuses_apply(self):
        path=self.home/installer.MENUBAR_APP/installer.METADATA[0]
        path.parent.mkdir(parents=True)
        path.write_bytes(b'private')
        path.chmod(0o644)
        with self.assertRaisesRegex(ValueError,'drift'):
            installer.apply(self.plan(),self.home,self.manifest,lambda app:path.chmod(0o600))
        self.assertFalse(self.manifest.exists())
        self.assertEqual(path.read_bytes(),b'private')
        self.assertEqual(path.stat().st_mode&0o777,0o600)

    def test_manifest_claimed_during_signing_is_preserved(self):
        def claim_manifest(app):
            if app.name=='PitPat.app':self.manifest.write_bytes(b'other backup')
        with self.assertRaisesRegex(ValueError,'Manifest already exists'):
            installer.apply(self.plan(),self.home,self.manifest,claim_manifest)
        self.assertEqual(self.manifest.read_bytes(),b'other backup')
        self.assertFalse((self.home/'Applications').exists())
        self.assertFalse((self.home/installer.STATIC[0]).exists())

    def test_rollback_refuses_permission_drift_before_any_restore(self):
        self.apply()
        (self.home/installer.STATIC[0]).chmod(0o600)
        before=snapshot(self.home)
        with self.assertRaisesRegex(ValueError,'drift'):self.rollback()
        self.assertEqual(snapshot(self.home),before)

    def legacy_install(self,previous_plist=None):
        # Materialize a live v1 installation with a previous standalone launcher.
        app=self.home/'Applications/PitPat Safety.app'
        launcher=app/'Contents/MacOS/pitpat-safety'
        entries=[(self.home/name,None,b'installed') for name in installer.STATIC]
        entries.extend([(launcher,b'previous',b'installed launcher'),
                        (app/'Contents/Info.plist',previous_plist,b'installed plist'),
                        (self.home/'Applications/PitPat.app/Contents/Info.plist',None,b'menu')])
        operations=[]
        for path,before,after in entries:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(after)
            path.chmod(0o644)
            operations.append(dict(path=str(path),before=installer.packed(before),
                before_sha256=installer.digest(before),before_mode=0o755 if before else None,
                after=installer.packed(after),after_sha256=installer.digest(after),mode=0o644))
        self.manifest.write_text(json.dumps(dict(version=1,platform='macos',home=str(self.home),
            logs=str(self.home/installer.LOGS),id='20261111T185200-0500-01234567',
            operations=operations,directories=[])))
        return app,launcher

    def test_failed_legacy_restore_can_retry_from_original_manifest(self):
        app,launcher=self.legacy_install(previous_plist=b'previous plist')
        shutil.rmtree(app)
        original=installer.atomic
        def fail_second_write(path,data,mode):
            if path.name=='pitpat-safety':raise OSError('interrupted')
            original(path,data,mode)
        with patch.object(installer,'atomic',fail_second_write):
            with self.assertRaisesRegex(OSError,'interrupted'):self.rollback()
        self.assertFalse(app.exists())
        self.rollback()
        self.assertEqual((app/'Contents/Info.plist').read_bytes(),b'previous plist')
        self.assertEqual(launcher.read_bytes(),b'previous')
        self.rollback()

    def test_deleted_legacy_app_restores_previous_launcher(self):
        app,launcher=self.legacy_install()
        shutil.rmtree(app)
        self.rollback()
        self.assertEqual(launcher.read_bytes(),b'previous')
        self.assertEqual(launcher.stat().st_mode&0o777,0o755)
        self.assertFalse((app/'Contents/Info.plist').exists())
        self.assertFalse((self.home/installer.STATIC[0]).exists())
        self.assertFalse((self.home/installer.MENUBAR_APP/'Contents/Info.plist').exists())

    def test_deleted_legacy_app_does_not_relax_other_drift_checks(self):
        app,_=self.legacy_install()
        shutil.rmtree(app)
        (self.home/installer.STATIC[0]).write_bytes(b'edited')
        before=snapshot(self.home)
        with self.assertRaisesRegex(ValueError,'drift'):self.rollback()
        self.assertEqual(snapshot(self.home),before)

    def test_partial_legacy_deletion_still_refuses_drift(self):
        app,launcher=self.legacy_install()
        launcher.unlink()
        before=snapshot(self.home)
        with self.assertRaisesRegex(ValueError,'drift'):self.rollback()
        self.assertEqual(snapshot(self.home),before)

    def test_live_legacy_rollback_restores_previous_launcher(self):
        app,launcher=self.legacy_install()
        self.rollback()
        self.assertEqual(launcher.read_bytes(),b'previous')
        self.assertFalse((app/'Contents/Info.plist').exists())

    def test_manifest_inside_bundle_is_rejected_before_writing(self):
        for relative in ('Applications/PitPat.app/Contents/Resources/install.json',
                         'Applications/pitpat.APP/manifest.json',
                         'Applications/other/../PitPat.app/manifest.json',
                         'Applications/PitPat Safety.app/manifest.json',
                         installer.STATIC[0]):
            with self.subTest(relative=relative):
                with self.assertRaisesRegex(ValueError,'Manifest path'):
                    installer.apply(self.plan(),self.home,self.home/relative,SIGNER)
                self.assertEqual(snapshot(self.home),self.before)

    def test_volume_alias_cannot_overlap_install_targets(self):
        alias=Path('/System/Volumes/Data')/self.home.relative_to('/')
        if not alias.exists() or not alias.samefile(self.home):
            self.skipTest('requires the macOS Data volume alias')
        for relative in (installer.STATIC[1], 'Applications/PitPat.app/Contents/manifest.json',
                         'Library/LaunchAgents'):
            with self.subTest(relative=relative):
                with self.assertRaisesRegex(ValueError,'Manifest path'):
                    installer.apply(self.plan(),self.home,alias/relative,SIGNER)
                self.assertEqual(snapshot(self.home),self.before)
        installer.check_manifest_path(self.home,alias/'Library/LaunchAgents/backup.json')

    def apply_with_verification_change(self,change):
        run=subprocess.run
        def change_during_verify(args,**kwargs):
            if '--verify' in args:change()
            if SIGNER is None:return run(args,**kwargs)
            return subprocess.CompletedProcess(args,0)
        with patch.object(installer.subprocess,'run',change_during_verify), \
                patch.object(installer.shutil,'which',return_value='codesign'):
            # Injecting SIGNER skips verification on hosts without codesign.
            installer.apply(self.plan(),self.home,self.manifest)

    def test_standalone_restored_during_verification_blocks_success(self):
        legacy=self.home/installer.LEGACY_SAFETY_APP
        with self.assertRaisesRegex(ValueError,'verification failed: Found standalone'):
            self.apply_with_verification_change(
                lambda:shutil.copytree(self.home/installer.SAFETY_APP,legacy))
        self.rollback()
        self.assertTrue((legacy/'Contents/Info.plist').exists())

    def test_permission_change_during_verification_blocks_success(self):
        agent=self.home/installer.STATIC[1]
        with self.assertRaisesRegex(ValueError,'verification failed: File drift'):
            self.apply_with_verification_change(lambda:agent.chmod(0o600))
        self.assertEqual(agent.stat().st_mode&0o777,0o600)
        self.assertTrue(self.manifest.exists())

    def test_late_metadata_fails_verification_and_survives_rollback(self):
        path=self.home/installer.MENUBAR_APP/installer.METADATA[0]
        original=installer.atomic
        def inject_after_manifest(target,*args,**kwargs):
            original(target,*args,**kwargs)
            if target==self.manifest:
                path.parent.mkdir(parents=True)
                path.write_bytes(b'late metadata')
        with patch.object(installer,'atomic',inject_after_manifest):
            with self.assertRaisesRegex(ValueError,'verification failed'):
                self.apply()
        self.rollback()
        self.assertEqual(path.read_bytes(),b'late metadata')

    @unittest.skipUnless(shutil.which('codesign'),'requires macOS codesign')
    def test_invalid_final_signature_prevents_success(self):
        run=subprocess.run
        def fail_verification(args,**kwargs):
            if '--verify' in args:
                self.assertIn('--strict',args)
                self.assertIn('--deep',args)
                self.assertEqual(args[-1],str(self.home/installer.MENUBAR_APP))
                raise subprocess.CalledProcessError(1,args,stderr=b'In subcomponent: PitPat Safety.app\n')
            return run(args,**kwargs)
        with patch.object(installer.subprocess,'run',fail_verification):
            with self.assertRaisesRegex(ValueError,'In subcomponent: PitPat Safety.app') as error:
                self.apply()
        self.assertIn(str(self.manifest),str(error.exception))
        self.rollback()
        self.assertFalse((self.home/'Applications').exists())

    def test_legacy_rollback_restoring_helper_blocks_nested_install(self):
        app,launcher=self.legacy_install()
        self.rollback()
        self.assertEqual(launcher.read_bytes(),b'previous')
        before=snapshot(self.home)
        with self.assertRaisesRegex(ValueError,'standalone'):
            self.plan()
        self.assertEqual(snapshot(self.home),before)

    def test_legacy_helper_appearing_during_signing_blocks_install(self):
        legacy=self.home/installer.LEGACY_SAFETY_APP
        def restore(app):
            legacy.mkdir(parents=True,exist_ok=True)
            (legacy/'keep').write_bytes(b'original')
        with self.assertRaisesRegex(ValueError,'standalone'):
            installer.apply(self.plan(),self.home,self.manifest,restore)
        self.assertFalse(self.manifest.exists())
        self.assertFalse((self.home/installer.MENUBAR_APP).exists())
        self.assertEqual((legacy/'keep').read_bytes(),b'original')

    def test_drift_refuses_without_changing_files(self):
        stray=self.home/'Applications/PitPat.app/Contents/Resources/extra.png';stray.parent.mkdir(parents=True);stray.write_bytes(b'x')
        with self.assertRaises(ValueError):self.plan()
        stray.unlink();plan=self.plan()
        (self.home/'.local/bin/pitpat').write_text('appeared after planning')
        with self.assertRaises(ValueError):installer.apply(plan,self.home,self.manifest,SIGNER)
        self.assertFalse(self.manifest.exists());self.assertFalse((self.home/'Library/LaunchAgents').exists())
        (self.home/'.local/bin/pitpat').unlink();self.apply()
        with self.assertRaises(ValueError):installer.apply(self.plan(),self.home,self.manifest,SIGNER)
        helper=self.home/'.local/bin/pitpat';helper.write_text('user edit')
        with self.assertRaises(ValueError):self.rollback()
        self.assertEqual(helper.read_text(),'user edit')
        self.assertTrue((self.home/'Applications/PitPat.app/Contents/Info.plist').exists())

    def test_symlinks_and_forged_manifests_refuse(self):
        target=self.root/'elsewhere';target.mkdir()
        (self.home/'Applications').symlink_to(target,target_is_directory=True)
        with self.assertRaises(ValueError):self.plan()
        (self.home/'Applications').unlink();self.apply()
        manifest=json.loads(self.manifest.read_text())
        forged=json.loads(json.dumps(manifest));forged['operations'][0]['path']=str(self.home/'.zshrc')
        with self.assertRaises(ValueError):installer.rollback(forged,self.home,services=dict)
        forged=json.loads(json.dumps(manifest));forged['directories'].append(str(self.root))
        with self.assertRaises(ValueError):installer.rollback(forged,self.home,services=dict)
        forged=json.loads(json.dumps(manifest));forged['operations'][0]['after_sha256']='0'*64
        with self.assertRaises(ValueError):installer.rollback(forged,self.home,services=dict)

    def test_rollback_refuses_loaded_or_running_services(self):
        self.apply();installed=snapshot(self.home)
        with self.assertRaises(ValueError):self.rollback(services=lambda:{'com.gberfield.pitpat.bridge':'running'})
        with self.assertRaises(ValueError):self.rollback(services=lambda:{'com.gberfield.pitpat.safety':'not'})
        with self.assertRaises(ValueError):self.rollback(services=lambda:{'com.gberfield.pitpat.bridge':'running'},force_while_loaded=True)
        self.assertEqual(snapshot(self.home),installed)
        self.rollback(services=lambda:{'com.gberfield.pitpat.safety':'not'},force_while_loaded=True)
        self.assertFalse((self.home/'Applications').exists())

    def test_unbuilt_menu_bar_app_refuses(self):
        with self.assertRaises(ValueError):installer.plan(self.home,REPO,self.root/'missing.app',self.launcher)
        with self.assertRaises(ValueError):installer.plan(self.home,REPO,self.menubar,self.root/'missing')
