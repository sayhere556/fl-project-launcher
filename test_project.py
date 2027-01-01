"""Tests work only in temporary directories. They never start FL Studio."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import project as p

D = "2027-01-01"
I = "adF22vfk"
BASE = f"{D} {I}"
FIRST = f"{D} 0001 {I}"
LOOP = BASE + " V25 E Major -50c 155 BPM prod guest"
AUDIO = b"RIFF" + bytes(range(256))*4000

class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="FL fixture + ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.projects, self.templates, self.config, self.loops, self.inst = [
            self.root/x for x in ("Projects","Templates","Config","Loops","Instrumentals")]
        for d in (self.projects,self.templates,self.config,self.loops,self.inst):
            d.mkdir()
        for suffix in ("","-lab","-rec","-demo","-Some Artist"):
            t = self.templates/(p.TOKEN+suffix)
            t.mkdir()
            (t/(t.name+".flp")).write_bytes(b"FLhd"+suffix.encode())
            assets = t / (p.TOKEN + " assets")
            assets.mkdir()
            (assets / (p.TOKEN+".txt")).write_text("untouched")
        self.lab = self.templates/(p.TOKEN+"-lab")
        self.solo = self.templates/p.TOKEN

    def args(self,*args):
        return p.arguments([*args,"--root",str(self.root),"--no-launch"])
    def plan(self,*args):
        return p.make_plan(self.args(*args),lambda *a:self.fail("Unexpected artist prompt"))
    def audio(self,folder,stem=LOOP,ext=".wav"):
        a = folder/(stem+ext)
        a.write_bytes(AUDIO)
        return a
    def check(self,plan,template_bytes):
        self.assertEqual(p.create(plan),"")
        self.assertEqual(plan.flp.read_bytes(),b"FLhd"+template_bytes)
        self.assertEqual((plan.dest/(plan.dest.name+" assets")/(plan.dest.name+".txt")).read_text(),"untouched")

    def test_clipboard_without_intake(self):
        self.loops.rmdir()
        src = self.audio(self.root, "night sky 149 BPM Gb Minor -50 prod guest + duo", ".mp3")
        with patch.object(p, "clipboard_paths", return_value=[f'"{src}"']):
            plan = self.plan("lab", "--clipboard")
        self.assertTrue(plan.dest.name.endswith("prod demo + guest + duo"))
        self.assertIn("149 BPM Gb Minor -50c", plan.relative.name)
        self.check(plan, b"-lab")
        self.assertEqual(src.read_bytes(), (plan.dest/plan.relative).read_bytes())

    def test_clipboard_first_leaves_queue(self):
        queued = self.audio(self.inst)
        src = self.audio(self.root, "new beat prod demo")
        args = self.args("vox", "--artist", "demo")
        args.clipboard_first = True
        with patch.object(p, "clipboard_paths", return_value=[str(src)]):
            plan = p.make_plan(args, None)
        self.assertTrue(plan.dest.name.endswith("vox demo self prod"))
        self.check(plan, b"-demo")
        self.assertTrue(src.exists() and queued.exists())

    def test_ignore_non_audio_clipboard(self):
        src = self.audio(self.loops)
        args = self.args("lab")
        args.clipboard_first = True
        with patch.object(p, "clipboard_paths", return_value=["some text"]):
            plan = p.make_plan(args, None)
        self.assertEqual(plan.source, src)
        self.assertTrue(plan.consume)

    def test_bad_clipboard(self):
        src = self.audio(self.root)
        for lines in [[], [str(src), str(src)], [str(self.root/"missing.wav")]]:
            with patch.object(p, "clipboard_paths", return_value=lines), self.assertRaises(ValueError):
                self.plan("lab","--clipboard")
        self.assertFalse((self.config/"ProjectCounter.txt").exists())

    def test_optional_inboxes(self):
        self.inst.rmdir()
        self.loops.rmdir()
        for mode in ("lab","vox"):
            self.assertIsNone(self.plan(mode,"--artist","Guest").source)

    def test_file_override(self):
        src = self.root/"Custom.flp"
        src.write_bytes(b"single")
        plan = self.plan("solo", "--template", str(src))
        p.create(plan)
        self.assertEqual(list(plan.dest.iterdir()), [plan.flp])
        self.assertEqual(plan.flp.read_bytes(), b"single")

    def test_self_template_override(self):
        self.audio(self.inst, BASE+" prod demo")
        args = self.args("vox", "--artist", "demo")
        args.templates = {"self": str(self.lab), "vox": str(self.solo)}
        self.check(p.make_plan(args, None), b"-lab")

    def test_custom_titles(self):
        bank = self.root / "WordBank.txt"
        bank.write_text("# ignored\nGolden Hour\n", encoding="utf-8-sig")
        args = self.args("solo", "--date", D)
        args.word_bank = bank
        first = p.make_plan(args, None)
        self.assertEqual(first.dest.name, D+" 0001 Golden Hour prod demo")
        p.create(first)
        second = p.make_plan(args, None)
        self.assertEqual(second.dest.name, D+" 0002 Golden Hour prod demo")
        bank.write_text("Golden Hour\nFirst Light")
        self.assertIn(" First Light ", p.make_plan(args, None).dest.name)
        bank.write_text("# empty")
        with self.assertRaises(ValueError):
            p.make_plan(args, None)

    def test_named_version(self):
        (self.projects/(D+" 0004 Golden Hour V3 prod demo")).mkdir()
        self.audio(self.loops, D+" 0004 Golden Hour V3 E Minor 120 BPM prod demo")
        self.assertIn(" Golden Hour V4 ",self.plan("lab").dest.name)

    def test_numbered_title_bare_bpm(self):
        stem = "2027-01-01 0641 new year same shit 152 F Minor prod sayhere"
        parsed = p.parse_audio(stem, loop=True)
        self.assertEqual(parsed.ident, "0641 new year same shit")
        self.assertEqual(parsed.music, "152 BPM F Minor")
        self.assertEqual(parsed.prods, ("sayhere",))
        self.assertEqual(parsed.render(), "2027-01-01 0641 new year same shit 152 BPM F Minor prod sayhere")

    def test_solo(self):
        plan = self.plan("solo","--id",I,"--date",D)
        self.assertEqual(plan.dest.name,FIRST+" prod demo")
        self.check(plan,b"")
        self.assertTrue((self.solo/"year-month-date.flp").exists())
    def test_random_title(self):
        self.assertRegex(self.plan("flp").dest.name,r"^\d{4}-\d\d-\d\d 0001 [A-Za-z ]+ prod demo$")
    def test_collab_manual(self):
        plan = self.plan("collab","--artist","$um1 + Ben, bEn + DEMO")
        self.assertTrue(plan.dest.name.endswith(" prod demo + $um1 + Ben"))
        self.check(plan,b"-lab")
    def test_picker_config(self):
        (self.config/"Collaborators.txt").write_text("# No\ndemo\nA\n; B\nA\nC\n",encoding="utf-8-sig")
        def pick(label,options):
            self.assertEqual(options,["A","C"])
            return options
        self.check(p.make_plan(self.args("lab"),pick),b"-lab")
    def test_vox_config_and_template(self):
        (self.config/"RecordingClients.txt").write_text("Some Artist\n",encoding="utf-16")
        plan = p.make_plan(self.args("vox"),lambda label,options:options[1:])
        self.assertTrue(plan.dest.name.endswith(" vox Some Artist"))
        self.check(plan,b"-Some Artist")
    def test_client_fallback(self):
        src = self.audio(self.inst,BASE+" 155 BPM E Major prod demo + guest",".MP3")
        plan = self.plan("vocals","--artist","Client + Other")
        self.assertTrue(plan.dest.name.endswith(" vox Client + Other prod demo + guest"))
        self.check(plan,b"-rec")
        self.assertFalse(src.exists())
        self.assertEqual((plan.dest/"Instrumentals"/(BASE+" 155 BPM E Major prod demo + guest.MP3")).read_bytes(),AUDIO)
    def test_self(self):
        plan = self.plan("self")
        self.assertTrue(plan.dest.name.endswith(" vox demo self prod"))
        self.check(plan,b"-demo")
    def test_recording_empty_queue_has_no_producer_credit(self):
        plan = self.plan("vox", "--artist", "demo")
        self.assertTrue(plan.dest.name.endswith(" vox demo"))
        self.check(plan, b"-demo")
    def test_multiple_vocalists_empty_queue(self):
        plan = self.plan("vox", "--artist", "demo + Client")
        self.assertTrue(plan.dest.name.endswith(" vox demo + Client"))
    def test_automatic_self(self):
        self.audio(self.inst,BASE+" prod DEMO")
        self.assertTrue(self.plan("vox","--artist","demo").dest.name.endswith(" vox demo self prod"))
    def test_external_producer(self):
        self.audio(self.inst)
        self.assertTrue(self.plan("vox","--artist","demo").dest.name.endswith(" vox demo prod guest"))
    def test_self_rejects_collaboration(self):
        source=self.audio(self.inst,BASE+" prod demo + john")
        with self.assertRaises(ValueError):
            self.plan("self")
        self.assertTrue(source.exists())
        self.assertTrue(self.plan("vox","--artist","demo").dest.name.endswith(" vox demo prod demo + john"))
    def test_automatic_loop(self):
        other=self.audio(self.loops,BASE+" E Minor 155 BPM prod skye")
        os.utime(other,(1,1))
        src=self.audio(self.loops)
        plan=self.plan("lab","--date","2027-10-31")
        self.assertRegex(plan.dest.name, r"^2027-10-31 0001 .+ prod demo [+] guest$")
        self.check(plan,b"-lab")
        self.assertFalse(src.exists())
        self.assertTrue(other.exists())
        self.assertEqual((plan.dest/"loops"/(p.parse_audio(src.stem, loop=True).render()+src.suffix)).read_bytes(),AUDIO)
    def test_resample(self):
        self.audio(self.loops,BASE+" V5 E Major +200c 155 BPM prod demo + guest")
        (self.projects/(BASE+" V25 prod demo")).mkdir()
        self.assertEqual(self.plan("lab").dest.name,FIRST+" V26 prod demo + guest")
        self.assertEqual(self.plan("lab","--version","VX").dest.name,FIRST+" VX prod demo + guest")
    def test_legacy_resample(self):
        src=self.audio(self.loops,D+" demo - "+I+" 155bpm A# min +200c")
        plan=self.plan("lab","--keep-source")
        self.assertEqual(plan.dest.name,FIRST+" V2 prod demo")
        self.check(plan,b"-lab")
        self.assertEqual((plan.dest/"loops"/(BASE+" 155 BPM A# Minor +200c prod demo.wav")).read_bytes(),AUDIO)
        self.assertTrue(src.exists())
    def test_legacy_no_id(self):
        self.audio(self.loops,D+" musician - 155 E Major")
        plan=self.plan("lab")
        self.assertIn(plan.dest.name.split(" 0001 ")[1].split(" prod ")[0], plan.relative.name)
        self.assertRegex(plan.relative.name,r"^2027-01-01 .+ 155 BPM E Major prod musician.wav$")
    def test_legacy_title(self):
        a=p.parse_audio(D+" Bumping 140 BPM E Major prod demo")
        self.assertEqual(a.render(),D+" Bumping 140 BPM E Major prod demo")
    def test_roundtrip(self):
        for suffix in [" V2 E Major +200c 150 BPM prod A + B"," VX C# Minor -25.5c 122.5 BPM prod Two Words"," vox demo self prod"," vox Artist prod Alias"," V25 prod demo"]:
            with self.subTest(suffix=suffix):
                self.assertEqual(p.parse_audio(p.parse_audio(BASE+suffix).render()).render(),p.parse_audio(BASE+suffix).render())
    def test_no_substring(self):
        self.audio(self.loops,BASE+" E Major 110 BPM prod demo2")
        self.assertTrue(self.plan("lab").dest.name.endswith(" prod demo + demo2"))
    def test_explicit_audio_is_copy(self):
        src=self.audio(self.root)
        self.check(self.plan("lab","--audio",str(src)),b"-lab")
        self.assertTrue(src.exists())
    def test_skip_import(self):
        src=self.audio(self.inst)
        self.check(self.plan("self","--skip-import"),b"-demo")
        self.assertTrue(src.exists())
    def test_bad_input(self):
        for s in ["bad",BASE+" 8A 155 BPM prod artist",BASE+" E Major +2 155 BPM prod artist",BASE+" prod artist","2026-02-31 abc 155 E Major prod a",BASE+" E Major 0 BPM prod demo"]:
            with self.subTest(s=s), self.assertRaises(ValueError):
                p.parse_audio(s,loop=True)
    def test_bad_names(self):
        for name in ["..",r"..\evil","bad:name","CON","x?","x*y","z + + invalid"]:
            with self.subTest(name=name),self.assertRaises(ValueError):
                self.plan("vox","--artist",name)
    def test_duplicate(self):
        args=["solo","--id",I,"--date",D]
        plan=self.plan(*args)
        self.check(plan,b"")
        with self.assertRaises(FileExistsError):
            self.plan(*args)
        self.assertEqual(plan.flp.read_bytes(),b"FLhd")
    def test_cancellation(self):
        with patch.object(p,"gui_select",side_effect=p.Cancelled):
            self.assertEqual(p.main(["lab","--root",str(self.root)]),0)
        self.assertFalse(list(self.projects.iterdir()))
    def test_counter(self):
        a, b = self.plan("solo"), self.plan("self")
        p.create(a, dry=True)
        self.assertFalse((self.config/"ProjectCounter.txt").exists())
        p.create(a)
        self.assertEqual(a.dest.name.split()[1], "0001")
        shutil.rmtree(a.dest)
        p.create(b)
        self.assertEqual(b.dest.name.split()[1], "0002")
        self.assertTrue(b.flp.exists())
        self.assertEqual(self.plan("vox","--artist","Client").dest.name.split()[1],"0003")

    def test_numbered_loop(self):
        (self.projects/(FIRST+" V9 prod "+p.DEFAULT_PRODUCER)).mkdir()
        self.audio(self.loops,FIRST+" E Major 155 BPM prod "+p.DEFAULT_PRODUCER)
        self.assertIn(I+" V10 ",self.plan("lab").dest.name)

    def test_upgrade_counter(self):
        import sqlite3
        from contextlib import closing
        legacy = self.config/"ProjectCounter.sqlite3"
        with closing(sqlite3.connect(legacy)) as db:
            db.execute("CREATE TABLE counter (id INTEGER PRIMARY KEY, last INTEGER)")
            db.execute("INSERT INTO counter VALUES (1, 41)")
            db.commit()
        original = legacy.read_bytes()
        path = self.config/"ProjectCounter.txt"
        plan = self.plan("solo")
        p.create(plan, dry=True)
        self.assertFalse(path.exists())
        p.create(plan)
        self.assertEqual(path.read_text().strip(), "0042")
        self.assertEqual(legacy.read_bytes(), original)
        path.write_text("0099")
        self.assertEqual(self.plan("solo").dest.name.split()[1], "0100")

    def test_editable_counter(self):
        path = self.config/"ProjectCounter.txt"
        path.write_text("0041\n", encoding="utf-8-sig")
        plan = self.plan("solo")
        p.create(plan)
        self.assertEqual(plan.dest.name.split()[1], "0042")
        self.assertEqual(path.read_text().strip(), "0042")
        path.write_text("bad")
        with self.assertRaises(ValueError):
            self.plan("solo")

    def test_preview(self):
        src=self.audio(self.loops)
        self.assertIn("Preview only",p.create(self.plan("lab"),dry=True))
        self.assertTrue(src.exists())
        self.assertFalse(list(self.projects.iterdir()))
    def test_nested_flp(self):
        (self.lab/(self.lab.name+".flp")).rename(self.lab/(p.TOKEN+" assets")/"Nested.flp")
        self.check(self.plan("lab","--artist","test"),b"-lab")
    def test_no_template(self):
        src=self.audio(self.loops)
        shutil.rmtree(self.lab)
        with self.assertRaises(ValueError):
            self.plan("lab")
        self.assertTrue(src.exists())
    def test_missing_main(self):
        src=self.audio(self.loops)
        (self.lab/(self.lab.name+".flp")).unlink()
        with self.assertRaises(ValueError):
            p.create(self.plan("lab"))
        self.assertTrue(src.exists())
        self.assertFalse(list(self.projects.iterdir()))
    def test_collision_in_audio_folder(self):
        src=self.audio(self.loops)
        (self.lab/"loops").mkdir()
        (self.lab/"loops"/(p.parse_audio(src.stem, loop=True).render()+src.suffix)).write_text("keep")
        with self.assertRaises(FileExistsError):
            p.create(self.plan("lab"))
        self.assertTrue(src.exists())
    def test_copy_failure(self):
        src=self.audio(self.loops)
        with patch.object(p.shutil,"copy2",side_effect=OSError("disk full")),self.assertRaises(OSError):
            p.create(self.plan("lab"))
        self.assertTrue(src.exists())
        self.assertFalse(list(self.projects.iterdir()))
    def test_bad_hash(self):
        src=self.audio(self.loops)
        with patch.object(p,"digest",side_effect=[b"one",b"two"]),self.assertRaises(OSError):
            p.create(self.plan("lab"))
        self.assertTrue(src.exists())
        self.assertFalse(list(self.projects.iterdir()))
    def test_launch_path(self):
        args=p.arguments(["solo","--root",str(self.root)])
        with patch.object(p,"open_flp") as op,contextlib.redirect_stdout(io.StringIO()):
            p.run(args)
            op.assert_called_once()
            self.assertTrue(op.call_args.args[0].is_file())
    def test_shortcut_args(self):
        specs=list(p.shortcut_specs(self.root))
        self.assertEqual(len(specs),4)
        for key,label,args in specs:
            self.assertEqual(args,f'"{self.root / "project.py"}" {key} --gui')
            self.assertEqual(self.args(key,"--gui").mode,key)
    def test_all_four_cli(self):
        for mode in p.MODES:
            with self.subTest(mode=mode):
                extra=["--artist","jo"] if mode in ("lab","vox") else []
                run=subprocess.run([sys.executable,str(p.HERE/"project.py"),mode,"--no-launch","--root",str(self.root),*extra],capture_output=True,text=True)
                self.assertEqual(run.returncode,0,run.stderr)
                self.assertTrue(Path(run.stdout.strip()).is_file())
        self.assertEqual(len(list(self.projects.iterdir())),4)

    def test_packaged_launchers(self):
        for key,label in p.MODES.items():
            wrapper=(p.HERE/(label+".cmd")).read_text()
            self.assertIn('call "%~dp0_launch.cmd" '+key+' --gui',wrapper)
            icon=(p.HERE/(key+".ico")).read_bytes()
            self.assertEqual(icon[:4],bytes([0,0,1,0]))
            self.assertGreaterEqual(int.from_bytes(icon[4:6],"little"),4)
        for op,label in [('install','Install Shortcuts'),('test','Run Tests')]:
            self.assertIn('_launch.cmd" '+op,(p.HERE/(label+'.cmd')).read_text())
    def test_versions_and_credits(self):
        for mode in ["solo","lab","vox","self"]:
            artist = ["--artist","Duo"] if mode in ("lab","vox") else []
            result=self.plan(mode,*artist,"--date",D,"--id",I,"--version","v25")
            self.assertTrue(result.dest.name.startswith(FIRST+" V25 "))
    def test_all_gui_routes(self):
        for mode in p.MODES:
            callbacks=[mode]+([("Guest",)] if mode in ("vox","lab") else [])
            with patch.object(p,"gui_select",side_effect=callbacks),patch.object(p,"open_flp") as open_cmd,contextlib.redirect_stdout(io.StringIO()):
                result=p.main(["--root",str(self.root),"--gui"])
                self.assertEqual(result,0)
                open_cmd.assert_called_once()
                self.assertTrue(open_cmd.call_args.args[0].is_file())
    def test_ambiguous_template(self):
        (self.solo/(p.TOKEN+".flp")).rename(self.solo/"one.flp")
        (self.solo/"two.flp").write_bytes(b"second")
        with self.assertRaises(ValueError):
            p.create(self.plan("solo"))
        self.assertFalse(list(self.projects.iterdir()))
    def test_consumed_file_changed(self):
        src=self.audio(self.loops)
        plan=self.plan("lab")
        original=p.fingerprint
        def fingerprint(path):
            if plan.dest.exists():
                return ("new",)
            return original(path)
        with patch.object(p,"fingerprint",side_effect=fingerprint):
            self.assertIn("Check the intake",p.create(plan))
        self.assertTrue(src.exists())
        self.assertEqual((plan.dest/plan.relative).read_bytes(),AUDIO)
    @unittest.skipUnless(os.name=="nt","Requires Windows Shell")
    def test_real_windows_shell_links(self):
        exe=Path(sys.executable).with_name("pythonw.exe")
        for key,label,args in p.shortcut_specs(p.HERE):
            path=self.root/(label+".lnk")
            p.windows_link(path,exe,args,p.HERE,label,p.HERE/(key+".ico"))
            self.assertTrue(path.is_file())

if __name__=="__main__":
    unittest.main()
