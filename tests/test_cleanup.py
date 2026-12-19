#!/usr/bin/env python3
"""No actual APT, compilation, VM, or network. All product commands are fixtures."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PRE = "base-tool\tamd64\t1\tinstall ok installed\n"
TOOL = "new-tool\tamd64\t2\tinstall ok installed\n"
CURL = "curl\tamd64\t3\tinstall ok installed\n"
CA = "ca-certificates\tall\t4\tinstall ok installed\n"
MOCK = r'''#!/usr/bin/python3
import json, os, pathlib, sys, shutil
p=pathlib.Path(os.environ["FIXTURE"])
name=pathlib.Path(sys.argv[0]).name
a=sys.argv[1:]
with (p/"calls").open("a") as f: f.write(json.dumps([name,*a])+"\n")
case=os.environ.get("CASE","")
state=p/"state"
if name=="dpkg": print("amd64")
elif name=="dpkg-query":
    if "-f=${Status}\\t${Version}" in a:
        for line in state.read_text().splitlines():
            n,arch,ver,status=line.split("\t")
            if a[-1] in (n,n+":"+arch): print(status+"\t"+ver,end=""); break
        else: sys.exit(1)
    elif "-f=" in " ".join(a):
        text=state.read_text()
        if case=="partial" or (case=="partial-after" and "new-tool" in text):
            print(text,end=""); sys.exit(2)
        if case=="truncated": print(text.rstrip("\n"),end=""); sys.exit(0)
        if case=="ambiguous": text += text
        print(text,end="")
    else: print("fixture package list")
elif name=="dpkg-deb":
    assert a[-1].endswith(".deb")
    print("new-tool\tamd64\t2" if case!="foreign-deb" else "other-tool\tamd64\t2")
elif name=="apt-mark":
    assert a in (["showauto"],["showmanual"])
    auto=set((p/"auto").read_text().splitlines())
    for line in state.read_text().splitlines():
        n,arch,v,status=line.split("\t")
        if status.endswith(" installed") and ((n+":"+arch in auto)==(a==["showauto"])):
            print(n+":"+arch)
elif name=="sudo":
    if "apt-mark" in a:
        args=a[a.index("apt-mark")+1:]
        assert args[0]=="auto"
        if case=="mark-fail": sys.exit(14)
        (p/"auto").write_text("\n".join(args[1:])+"\n")
        sys.exit()
    # Directly interpret fake sudo commands; never execute a subprocess.
    assert "apt-get" in a
    a=a[a.index("apt-get")+1:]
    if "install" in a:
        archive=next((x.split("=",1)[1] for x in a if x.startswith("Dir::Cache::archives=")),None)
        if archive:
            archive=pathlib.Path(archive)
            (archive/"partial").mkdir(exist_ok=True)
            (archive/"lock").touch()
            if case!="no-new": (archive/"new-tool_2_amd64.deb").write_bytes(b"downloaded")
            if case in ("residual","mark-fail","unexpected-mark"): (p/"auto").write_text("")
            if case=="unknown-archive": (archive/"foreign").write_text("keep")
            if case=="archive-replaced":
                prior=archive.with_name(archive.name+"-prior")
                archive.rename(prior)
                shutil.copytree(prior,archive)
        if case=="install-fail": sys.exit(3)
        if case!="no-new":
            if "curl" in a or "ca-certificates" in a:
                text=state.read_text()
                for name,arch,version in (("curl","amd64","3"),("ca-certificates","all","4")):
                    if name in a:
                        row=f"{name}\t{arch}\t{version}\tinstall ok installed\n"
                        if name+"\t" not in text: text += row
                        elif case=="download-upgrade":
                            text=text.replace(row,row.replace(f"\t{version}\t","\t99\t"))
                state.write_text(text)
            else: state.write_text(state.read_text()+"new-tool\tamd64\t2\tinstall ok installed\n")
            if case=="install-changed": state.write_text(state.read_text().replace("base-tool\tamd64\t1","base-tool\tamd64\t2"))
    elif "purge" in a:
        ids=a[a.index("purge")+1:]
        assert ids and set(ids)<= {"new-tool:amd64","curl:amd64","ca-certificates:all"}
        assert "APT::Get::AutomaticRemove=false" in a
        if "-s" in a:
            if case=="sim-fail": sys.exit(4)
            if case=="preexisting": ids += ["base-tool:amd64"]
            if case=="unknown": ids += ["other-tool:amd64"]
            print(f"0 upgraded, 0 newly installed, {len(ids)} to remove and 0 not upgraded.")
            for i in ids:
                print("Purg %s [%s]"%(i,{"new-tool:amd64":"2","curl:amd64":"3","ca-certificates:all":"4"}.get(i,"1")))
            if case=="sim-change": print("Inst other-tool (1)")
        else:
            assert "-y" in a
            if case=="remove-fail": sys.exit(5)
            if case=="residual": (p/"gprofng.rc").unlink()
            if case=="purge-residue": state.write_text(state.read_text().replace("new-tool\tamd64\t2\tinstall ok installed","new-tool\tamd64\t2\tdeinstall ok config-files")); sys.exit()
            state.write_text("".join(line for line in state.read_text().splitlines(keepends=True) if ":".join(line.split("\t")[:2]) not in ids))
    elif "update" not in a: sys.exit("Unexpected sudo arguments")
elif name=="apt-get": sys.exit("Direct fake apt-get is forbidden")
elif name=="curl":
    if case=="download-fail": sys.exit(6)
    pathlib.Path(a[a.index("--output")+1]).write_bytes(b"fixture archive")
elif name=="gcc":
    if a==["-print-file-name=libc.a"]: print(p/"libc.a")
    elif "-o" in a: pathlib.Path(a[a.index("-o")+1]).write_text("object")
    else: print("gcc fixture")
elif name=="sha256sum":
    if a[-1]==str(p/"libc.a"):
        print("679612af043ab6a3eb9af24136b8d0c9ba1e10114f047271386ee7fa37031326  "+a[-1])
    else: os.execv("/usr/bin/sha256sum",["sha256sum",*a])
elif name=="mv":
    if case=="profile-move-fail" and a[-1].endswith("/documentation/man"): sys.exit(13)
    os.execv("/usr/bin/mv",["mv",*a])
elif name=="mktemp":
    if a==["-d","/tmp/mc-apt-archives.XXXXXXXXXX"]:
        a[-1]=str(p/"mc-apt-archives.XXXXXXXXXX")
    os.execv("/usr/bin/mktemp",["mktemp",*a])
elif name=="make":
    if "--version" in a: print("make fixture"); sys.exit()
    cwd=pathlib.Path.cwd()
    if case=="build-fail" and cwd.name=="build": sys.exit(7)
    if "install" in a:
        if cwd.name=="build":
            f=cwd.parent/"install/bin/mc"; f.parent.mkdir(parents=True); f.write_text("synthetic installed binary")
            (f.parent/"unknown-install").write_text("keep")
            install=f.parent.parent
            for rel in ("share/man/man1/mc.1","share/man/man1/mcedit.1","share/man/man1/mcview.1","share/man/ru/man1/mc.1","libexec/mc/cons.saver","share/mc/help","share/locale/ru/LC_MESSAGES/mc.mo","etc/mc/mc.lib"):
                path=install/rel; path.parent.mkdir(parents=True,exist_ok=True); path.write_text(rel)
            (install/"bin/mcedit").symlink_to("mc")
            if case=="unknown-man": (install/"share/man/foreign").write_text("keep")
            if case=="symlink-man":
                (install/"share/man/man1/mc.1").unlink()
                (install/"share/man/man1/mc.1").symlink_to(p/"outside")
            if case=="symlink-man-parent":
                outside=p/"outside-dir"; outside.mkdir()
                shutil.move(install/"share/man",outside/"man")
                (install/"share/man").symlink_to(outside/"man")
            if case=="symlink-saver":
                (install/"libexec/mc/cons.saver").unlink()
                (install/"libexec/mc/cons.saver").symlink_to(p/"outside")
            if case=="docs-exists":
                (install.parent/"documentation").mkdir()
                (install.parent/"documentation/keep").write_text("keep")
        else:
            f=cwd.parent/"libiconv-install/lib/libiconv.a"; f.parent.mkdir(parents=True); f.write_text("library")
    elif cwd.name=="build":
        f=cwd/"src/main.o"; f.parent.mkdir(); f.write_text("object")
        (f.parent/"mc").write_text("duplicate")
        (f.parent/"mc.map").write_text("keep map")
        if case!="all-owned":
            (f.parent/"unknown.o").write_text("keep unknown object")
            (cwd.parent/"source/mc/foreign").write_text("keep unknown source file")
        (cwd.parent/"foreign-top").write_text("keep top")
        if case=="existing-install":
            (cwd.parent/"install").mkdir()
            (cwd.parent/"install/keep").write_text("keep")
        if case=="cleanup-fail": (cwd/"src/file.o").symlink_to(p/"outside")
    else:
        f=cwd/"lib/iconv.o"; f.parent.mkdir(); f.write_text("object")
elif name=="readelf": print("INTERP")
else: print(name+" fixture")
'''
SOURCE_TREE = r'''#!/bin/bash
set -eu
case $1 in
check) ;;
copy) mkdir "$2"; cp "$FIXTURE/configure" "$2/configure"; for name in COPYING README AUTHORS; do echo "$name" > "$2/$name"; done ;;
snapshot) echo 'synthetic source inventory' ;;
*) exit 90 ;;
esac
'''
SOURCE_ARCHIVE = r'''#!/bin/bash
set -eu
mkdir "$2/libiconv-1.18"; cp "$FIXTURE/configure" "$2/libiconv-1.18/configure"; for name in COPYING COPYING.LIB; do echo "$name" > "$2/libiconv-1.18/$name"; done
'''
CONFIGURE = r'''#!/bin/bash
set -eu
printf '%s\n' "$*" >> "$FIXTURE/configure-args"
if [[ $PWD == */build ]]; then
    mkdir intl
    printf 'CPPFLAGS =\n' > intl/Makefile
fi
'''
VERIFY = r'''#!/bin/bash
set -eu
mkdir "$2"
if [[ ${CASE:-} == verify-fail ]]; then echo 1 > "$2/exit-code.txt"; exit 8; fi
if [[ ${CASE:-} == bad-verification-receipt ]]; then echo 1 > "$2/exit-code.txt"; else echo 0 > "$2/exit-code.txt"; fi
for x in __wrap_iconv_open __wrap_iconv __wrap_iconv_close libiconv_open libiconv libiconv_close; do
    printf '0000 T %s\n' "$x"
done > "$2/symbols.txt"
if [[ ${CASE:-} == symbol-fail ]]; then : > "$2/symbols.txt"; fi
if [[ ${CASE:-} == late-package ]]; then printf 'later-tool\tamd64\t1\tinstall ok installed\n' >> "$FIXTURE/state"; fi
if [[ ${CASE:-} == late-archive ]]; then
    find "$FIXTURE" -type d \( -name archives -o -name 'mc-apt-archives.*' \) -exec sh -c 'echo new > "$1/late.deb"' sh {} \;
fi
if [[ ${CASE:-} == late-mark ]]; then : > "$FIXTURE/auto"; fi
if [[ ${CASE:-} == version-change ]]; then sed -i 's/base-tool\tamd64\t1/base-tool\tamd64\t2/' "$FIXTURE/state"; fi
'''
TOOLCHAIN = r'''#!/bin/bash
set -eu
case "$1" in
install) sudo apt-get update; opts=(); if [[ $# == 3 ]]; then opts=(-o "Dir::Cache::archives=$3"); fi; sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y "${opts[@]}" --no-install-recommends new-tool ;;
check) ;;
*) exit 91 ;;
esac
'''

class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cleanup-fixture-")
        self.addCleanup(self.temp.cleanup)
        self.p = Path(self.temp.name)
        self.repo = self.p/"repo"
        self.repo.mkdir()
        for x in ("build.sh","build-static-mc.sh"):
            shutil.copy2(ROOT/x,self.repo/x)
        for d in ("scripts","checksums","toolchain","patches","licenses"):
            (self.repo/d).mkdir()
        for x in ("cleanup.sh","cleanup-artifacts.txt"):
            if (ROOT/"scripts"/x).exists(): shutil.copy2(ROOT/"scripts"/x,self.repo/"scripts"/x)
        for name in ("README.md","LGPL-2.0.txt","LGPL-2.1.txt"):
            (self.repo/"licenses"/name).write_text(name)
        (self.repo/"LICENSE").write_text("LICENSE")
        self.write(self.repo/"scripts/source_tree.sh", SOURCE_TREE)
        self.write(self.repo/"scripts/source_archive.sh",SOURCE_ARCHIVE)
        self.write(self.repo/"scripts/toolchain.sh",TOOLCHAIN)
        self.write(self.repo/"verify-static-mc.sh",VERIFY)
        self.write(self.p/"configure",CONFIGURE)
        (self.p/"libc.a").write_text("fixture")
        (self.p/"outside").write_text("keep")
        (self.repo/"checksums/libiconv.sha256").write_text(hashlib.sha256(b"fixture archive").hexdigest()+"  archive\n")
        (self.repo/"toolchain/debian13-amd64.lock").write_text("base-tool=1\nnew-tool=2\n")
        (self.repo/"patches/series").write_text("")
        self.cache=self.p/"user/mc-inputs"; self.cache.mkdir(parents=True)
        self.archive=self.cache/"libiconv-1.18.tar.gz"; self.archive.write_bytes(b"fixture archive")
        (self.cache/"unrelated").write_text("keep")
        self.work=self.p/"output"
        (self.p/"state").write_text(PRE)
        (self.p/"auto").write_text("")
        bindir=self.p/"bin"; bindir.mkdir()
        self.write(bindir/"mock",MOCK)
        for name in ("dpkg","dpkg-query","dpkg-deb","sudo","apt-get","apt-mark","curl","gcc","sha256sum","make","ld","ar","pkg-config","msgfmt","file","readelf","nm","strings","ldd","mv","mktemp"):
            (bindir/name).symlink_to("mock")
        self.env=dict(os.environ, PATH=f"{bindir}:/usr/bin:/bin", FIXTURE=str(self.p), HOME=str(self.cache.parent))
    def write(self,path,text):
        path.write_text(text); path.chmod(0o755)
    def run_wrapper(self, wrapper, flags=(), case="", success=True):
        args=[str(self.repo/wrapper),"--work-dir",str(self.work)]
        if wrapper=="build-static-mc.sh": args+=["--libiconv-archive",str(self.archive)]
        proc=subprocess.run(args+list(flags),env=dict(self.env,CASE=case),text=True,capture_output=True)
        if success: self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
        else: self.assertNotEqual(proc.returncode,0,proc.stdout+proc.stderr)
        return proc
    def calls(self):
        import json
        f=self.p/"calls"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []
    def removals(self):
        return [x for x in self.calls() if x[0]=="sudo" and "purge" in x]
    def assert_clean(self,yes):
        self.assertEqual((self.work/"build/src/main.o").exists(),not yes)
        self.assertEqual((self.work/"build/src/mc").exists(),not yes)
        if yes:
            self.assertFalse((self.work/"build/src/mc.map").exists())
            self.assertEqual((self.work/"logs/build-provenance/build/src/mc.map").read_text(),"keep map")
            self.assertFalse((self.work/"source/mc/configure").exists())
            for d in ("libiconv-source","libiconv-build","libiconv-install"):
                self.assertFalse((self.work/d).exists(),d)
            self.assertFalse((self.work/"iconv-wrap.o").exists())
            self.assertFalse((self.work/"wchar-wrap.o").exists())
        else:
            self.assertTrue((self.work/"build/src/mc.map").exists())
            self.assertTrue((self.work/"source/mc/configure").exists())
        self.assertEqual((self.work/"source/mc/foreign").read_text(),"keep unknown source file")
        self.assertEqual((self.work/"foreign-top").read_text(),"keep top")
        self.assertTrue((self.work/"build/src/unknown.o").exists())
        self.assertTrue((self.work/"install/bin/unknown-install").exists())
        self.assertTrue((self.work/"logs/binary.sha256").exists())
        self.assertTrue((self.work/"verification/exit-code.txt").exists())
        self.assertEqual(self.archive.read_bytes(),b"fixture archive")
        self.assertEqual((self.cache/"unrelated").read_text(),"keep")
    def test_all_owned_removed(self):
        self.run_wrapper("build-static-mc.sh",["--clean-build","--with-included-gettext"],"all-owned")
        for d in ("build","source","libiconv-source","libiconv-build","libiconv-install","iconv-wrap.o","wchar-wrap.o"):
            self.assertFalse((self.work/d).exists(),d)
        self.assertEqual((self.work/"foreign-top").read_text(),"keep top")
        self.assertTrue((self.work/"install/bin/mc").exists())
        self.assertEqual((self.work/"logs/build-provenance/build/src/mc.map").read_text(),"keep map")
    def test_inner_default(self):
        self.run_wrapper("build-static-mc.sh"); self.assert_clean(False)
        self.assertFalse(self.removals())
    def test_inner_clean(self):
        self.run_wrapper("build-static-mc.sh",["--clean-build"]); self.assert_clean(True)
        self.assertFalse(self.removals())
    def test_inner_cleanup_no_install(self):
        self.run_wrapper("build-static-mc.sh",["--cleanup","--with-included-gettext"]); self.assert_clean(True)
        self.assertFalse(any(c[0]=="sudo" for c in self.calls()))
        self.assertIn("--with-included-gettext",(self.p/"configure-args").read_text())
    def test_inner_install_cleanup(self):
        self.run_wrapper("build-static-mc.sh",["--cleanup","--install-deps"]); self.assert_clean(True)
        calls=self.removals(); self.assertEqual(len(calls),2)
        self.assertIn("-s",calls[0]); self.assertIn("-y",calls[1])
        self.assertEqual(calls[1][calls[1].index("purge")+1:],["new-tool:amd64"])
        self.assertEqual((self.p/"state").read_text(),PRE)
    def test_outer_default(self):
        self.run_wrapper("build.sh"); self.assert_clean(False); self.assertFalse(self.removals())
    def test_outer_clean(self):
        self.run_wrapper("build.sh",["--clean-build"]); self.assert_clean(True); self.assertFalse(self.removals())
    def test_outer_cleanup(self):
        self.archive.unlink()
        self.run_wrapper("build.sh",["--cleanup","--with-included-gettext"]); self.assert_clean(True)
        calls=self.removals(); self.assertEqual(len(calls),2)
        self.assertEqual(calls[0][calls[0].index("purge")+1:],["ca-certificates:all","curl:amd64","new-tool:amd64"])
        self.assertEqual(calls[1][calls[1].index("purge")+1:],["ca-certificates:all","curl:amd64","new-tool:amd64"])
        self.assertIn("--with-included-gettext",(self.p/"configure-args").read_text())
        trace=self.calls()
        installs=[i for i,c in enumerate(trace) if c[0]=="sudo" and "install" in c]
        queries=[i for i,c in enumerate(trace) if c[0]=="dpkg-query" and any("Architecture" in a for a in c)]
        self.assertEqual(len(installs),2)
        self.assertLess(queries[1],installs[0])
        self.assertGreater(queries[2],installs[0])
        self.assertLess(queries[3],installs[1])
        self.assertGreater(queries[4],installs[1])
        self.assertEqual([a for a in calls[0] if a!="-s"],[a for a in calls[1] if a!="-y"])
        self.assertEqual((self.p/"state").read_text(),PRE)
    def test_prepared(self):
        self.run_wrapper("build.sh",["--cleanup","--prepared-toolchain"]); self.assert_clean(True)
        self.assertFalse(any(c[0]=="sudo" for c in self.calls()))
    def test_download_retained(self):
        self.archive.unlink()
        self.run_wrapper("build.sh",["--cleanup"]); self.assert_clean(True)
        self.assertEqual(len([c for c in self.calls() if c[0]=="curl"]),1)
    def test_no_new(self):
        self.run_wrapper("build.sh",["--cleanup"],"no-new"); self.assert_clean(True); self.assertFalse(self.removals())
    def test_dynamic_no_install(self):
        self.run_wrapper("build-static-mc.sh",["--cleanup","--linkage","dynamic"])
        self.assertFalse((self.work/"build/src/main.o").exists())
        self.assertTrue((self.work/"install/bin/mc").exists())
        self.assertFalse(any(c[0]=="sudo" for c in self.calls()))
    def test_dynamic_reject(self):
        self.run_wrapper("build-static-mc.sh",["--cleanup","--linkage","dynamic","--install-deps"],success=False)
        self.assertFalse(self.work.exists()); self.assertFalse(any(c[0]=="sudo" for c in self.calls()))
    def test_existing_output(self):
        self.work.mkdir(); (self.work/"keep").write_text("keep")
        self.run_wrapper("build.sh",["--cleanup"],success=False)
        self.assertEqual((self.work/"keep").read_text(),"keep")
        self.assertFalse(any(c[0]=="sudo" for c in self.calls()))
    def test_early_failure(self):
        self.run_wrapper("build.sh",["--cleanup"],"install-fail",False); self.assertFalse(self.removals())
    def test_build_failure(self):
        self.run_wrapper("build-static-mc.sh",["--cleanup","--install-deps"],"build-fail",False)
        self.assertTrue((self.work/"libiconv-build/lib/iconv.o").exists()); self.assertFalse(self.removals())
    def test_verify_failure(self):
        self.run_wrapper("build.sh",["--cleanup"],"verify-fail",False)
        self.assertTrue((self.work/"build/src/main.o").exists()); self.assertFalse(self.removals())
    def test_bad_verification_receipt(self):
        self.run_wrapper("build.sh",["--cleanup"],"bad-verification-receipt",False)
        self.assertTrue((self.work/"build/src/main.o").exists()); self.assertFalse(self.removals())
    def test_symbol_failure(self):
        self.run_wrapper("build-static-mc.sh",["--cleanup","--install-deps"],"symbol-fail",False)
        self.assertTrue((self.work/"build/src/main.o").exists()); self.assertFalse(self.removals())
    def test_cleanup_failure(self):
        self.run_wrapper("build-static-mc.sh",["--cleanup","--install-deps"],"cleanup-fail",False)
        self.assertTrue((self.work/"build/src/main.o").exists()); self.assertEqual((self.p/"outside").read_text(),"keep")
        self.assertFalse(self.removals())
    def test_failed_snapshot(self):
        self.run_wrapper("build.sh",["--cleanup"],"partial",False)
        self.assertFalse(any(c[0]=="sudo" for c in self.calls()))
    def test_partial_after_install(self):
        self.run_wrapper("build.sh",["--cleanup"],"partial-after",False)
        self.assertTrue(any(c[0]=="sudo" and "install" in c for c in self.calls()))
        self.assertFalse(self.removals())
        self.assertFalse(self.work.exists())
    def test_truncated_snapshot(self):
        self.run_wrapper("build.sh",["--cleanup"],"truncated",False)
        self.assertFalse(any(c[0]=="sudo" for c in self.calls()))
    def test_ambiguous_snapshot(self):
        self.run_wrapper("build.sh",["--cleanup"],"ambiguous",False)
        self.assertFalse(any(c[0]=="sudo" for c in self.calls()))
    def test_preexisting_removal(self):
        self.run_wrapper("build.sh",["--cleanup"],"preexisting",False)
        self.assertEqual(len(self.removals()),1); self.assertIn("-s",self.removals()[0])
    def test_unknown_removal(self):
        self.run_wrapper("build.sh",["--cleanup"],"unknown",False)
        self.assertEqual(len(self.removals()),1)
    def test_simulation_change(self):
        self.run_wrapper("build.sh",["--cleanup"],"sim-change",False)
        self.assertEqual(len(self.removals()),1)
    def test_simulation_failure(self):
        self.run_wrapper("build.sh",["--cleanup"],"sim-fail",False)
        self.assertEqual(len(self.removals()),1)
    def test_removal_failure(self):
        self.run_wrapper("build.sh",["--cleanup"],"remove-fail",False)
        self.assertEqual(len(self.removals()),2)
    def test_late_package(self):
        self.run_wrapper("build.sh",["--cleanup"],"late-package",False); self.assertFalse(self.removals())
    def test_install_changed_preexisting(self):
        self.run_wrapper("build.sh",["--cleanup"],"install-changed",False)
        self.assertFalse(self.removals())
    def test_version_change(self):
        self.run_wrapper("build.sh",["--cleanup"],"version-change",False); self.assertFalse(self.removals())

    def assert_profile(self, minimal):
        install=self.work/"install"
        docs=self.work/"documentation"
        self.assertEqual((install/"libexec/mc/cons.saver").exists(),not minimal)
        self.assertEqual((install/"share/man").exists(),not minimal)
        for rel in ("man1/mc.1","man1/mcedit.1","man1/mcview.1","ru/man1/mc.1"):
            self.assertEqual(((docs if minimal else install/"share")/"man"/rel).read_text(),"share/man/"+rel)
        for rel in ("share/mc/help","share/locale/ru/LC_MESSAGES/mc.mo","etc/mc/mc.lib"):
            self.assertEqual((install/rel).read_text(),rel)
        self.assertEqual(os.readlink(install/"bin/mcedit"),"mc")
        self.assertEqual((install/"bin/mc").read_text(),"synthetic installed binary")
        if minimal:
            for rel in ("mc/COPYING","mc/README","mc/AUTHORS","libiconv/COPYING","libiconv/COPYING.LIB","delivery/LICENSE","delivery/licenses/LGPL-2.0.txt","delivery/licenses/LGPL-2.1.txt","delivery/licenses/README.md"):
                self.assertEqual((docs/"licenses"/rel).read_text().strip(),Path(rel).name)
        else:
            self.assertFalse(docs.exists())
    def test_profile_inner_default(self):
        self.run_wrapper("build-static-mc.sh")
        self.assert_profile(False)
    def test_profile_inner_bundled_clean(self):
        self.run_wrapper("build-static-mc.sh",["--with-included-gettext","--clean-build"])
        self.assert_profile(False)
    def test_profile_inner_default_cleanup(self):
        proc=self.run_wrapper("build-static-mc.sh",["--cleanup"])
        self.assert_profile(True)
        self.assertIn("Linux console",proc.stdout)
    def test_profile_inner_bundled_cleanup(self):
        self.run_wrapper("build-static-mc.sh",["--with-included-gettext","--cleanup"])
        self.assert_profile(True)
    def test_profile_outer_default_cleanup(self):
        self.run_wrapper("build.sh",["--prepared-toolchain","--cleanup"])
        self.assert_profile(True)
    def test_profile_outer_bundled_cleanup(self):
        self.run_wrapper("build.sh",["--with-included-gettext","--cleanup"])
        self.assert_profile(True)
    def test_profile_outer_bundled_full(self):
        self.run_wrapper("build.sh",["--with-included-gettext"])
        self.assert_profile(False)
    def test_profile_outer_default_clean(self):
        self.run_wrapper("build.sh",["--clean-build"])
        self.assert_profile(False)
    def test_profile_unknown_man(self):
        self.run_wrapper("build.sh",["--cleanup"],"unknown-man",False)
        self.assertEqual((self.work/"install/share/man/foreign").read_text(),"keep")
        self.assertTrue((self.work/"install/libexec/mc/cons.saver").exists())
        self.assertFalse(self.removals())
    def test_profile_symlink_man(self):
        self.run_wrapper("build-static-mc.sh",["--cleanup"],"symlink-man",False)
        self.assertTrue((self.work/"install/share/man/man1/mc.1").is_symlink())
        self.assertEqual((self.p/"outside").read_text(),"keep")
        self.assertTrue((self.work/"install/libexec/mc/cons.saver").exists())
    def test_profile_symlink_saver(self):
        self.run_wrapper("build-static-mc.sh",["--cleanup"],"symlink-saver",False)
        self.assertTrue((self.work/"install/libexec/mc/cons.saver").is_symlink())
        self.assertTrue((self.work/"install/share/man/man1/mc.1").exists())
        self.assertEqual((self.p/"outside").read_text(),"keep")
    def test_profile_docs_exists(self):
        self.run_wrapper("build.sh",["--cleanup"],"docs-exists",False)
        self.assertEqual((self.work/"documentation/keep").read_text(),"keep")
        self.assertTrue((self.work/"install/share/man/man1/mc.1").exists())
        self.assertTrue((self.work/"install/libexec/mc/cons.saver").exists())
        self.assertFalse(self.removals())

    def test_profile_existing_install(self):
        self.run_wrapper("build.sh",["--cleanup"],"existing-install",False)
        self.assertEqual((self.work/"install/keep").read_text(),"keep")
        self.assertFalse((self.work/"install/bin").exists())
        self.assertFalse(self.removals())
    def test_profile_symlink_parent(self):
        self.run_wrapper("build-static-mc.sh",["--cleanup"],"symlink-man-parent",False)
        self.assertTrue((self.work/"install/share/man").is_symlink())
        self.assertEqual((self.p/"outside-dir/man/man1/mc.1").read_text(),"share/man/man1/mc.1")
        self.assertTrue((self.work/"install/libexec/mc/cons.saver").exists())
    def test_profile_move_failure(self):
        proc=self.run_wrapper("build.sh",["--cleanup"],"profile-move-fail",False)
        self.assertIn("PTY install cleanup failed",proc.stdout)
        self.assertTrue((self.work/"install/share/man/man1/mc.1").exists())
        self.assertTrue((self.work/"install/libexec/mc/cons.saver").exists())
        self.assertFalse(self.removals())
    def download_installs(self):
        return [x for x in self.calls() if x[0]=="sudo" and "install" in x and ("curl" in x or "ca-certificates" in x)]
    def test_cleanup_verified_cache_skips_download_tools(self):
        (self.p/"state").write_text(PRE+CA)
        self.run_wrapper("build.sh",["--cleanup"],"download-upgrade")
        self.assertFalse(self.download_installs())
        self.assertEqual((self.p/"state").read_text(),PRE+CA)
        self.assert_profile(True)
    def test_cleanup_bad_cache_precedes_apt(self):
        self.archive.write_bytes(b"bad")
        self.run_wrapper("build.sh",["--cleanup"],success=False)
        self.assertFalse(any(c[0]=="sudo" for c in self.calls()))
        self.assertEqual(self.archive.read_bytes(),b"bad")
    def test_cleanup_missing_cache_curl_only(self):
        self.archive.unlink()
        (self.p/"state").write_text(PRE+CA)
        self.run_wrapper("build.sh",["--cleanup"],"download-upgrade")
        calls=self.download_installs()
        self.assertEqual(len(calls),1)
        self.assertIn("curl",calls[0]); self.assertNotIn("ca-certificates",calls[0])
        self.assertIn("--no-upgrade",calls[0])
        self.assertEqual((self.p/"state").read_text(),PRE+CA)
        self.assert_profile(True)
    def test_cleanup_missing_cache_ca_only(self):
        self.archive.unlink()
        (self.p/"state").write_text(PRE+CURL)
        self.run_wrapper("build.sh",["--cleanup"],"download-upgrade")
        calls=self.download_installs()
        self.assertEqual(len(calls),1)
        self.assertIn("ca-certificates",calls[0]); self.assertNotIn("curl",calls[0])
        self.assertEqual((self.p/"state").read_text(),PRE+CURL)
    def test_cleanup_missing_cache_both_present(self):
        self.archive.unlink()
        (self.p/"state").write_text(PRE+CURL+CA)
        self.run_wrapper("build.sh",["--cleanup"],"download-upgrade")
        self.assertFalse(self.download_installs())
        self.assertEqual((self.p/"state").read_text(),PRE+CURL+CA)
    def test_real_toolchain_private_option(self):
        shutil.copy2(ROOT/"scripts/toolchain.sh",self.repo/"scripts/toolchain.sh")
        self.run_wrapper("build.sh",["--cleanup"])
        ops=[c for c in self.calls() if c[0]=="sudo" and ("install" in c or "update" in c)]
        self.assertEqual(len(ops),2)
        audit = self.work / "logs/package-cleanup"
        archives = Path((audit / "archive-path").read_text().strip())
        self.assertEqual(audit.stat().st_mode & 0o777, 0o700)
        self.assertEqual(archives.parent, self.p)
        self.assertRegex(archives.name, r"^mc-apt-archives\.[A-Za-z0-9]{10}$")
        self.assertFalse(archives.exists())
        for op in [*ops, *self.removals()]:
            self.assertIn(f"Dir::Cache::archives={archives}", op)
    def test_residual_purge_marks_private_archive(self):
        (self.p/"auto").write_text("base-tool:amd64\n")
        (self.p/"gprofng.rc").write_text("config residue")
        global_cache=self.p/"global-cache"; global_cache.mkdir()
        (global_cache/"existing.deb").write_bytes(b"keep")
        self.run_wrapper("build.sh",["--cleanup","--with-included-gettext"],"residual")
        self.assertEqual((self.p/"auto").read_text(),"base-tool:amd64\n")
        self.assertFalse((self.p/"gprofng.rc").exists())
        self.assertEqual((global_cache/"existing.deb").read_bytes(),b"keep")
        audit=self.work/"logs/package-cleanup"
        self.assertFalse((audit/"archives").exists())
        self.assertIn("new-tool_2_amd64.deb",(audit/"after.archives").read_text())
        self.assertEqual((audit/"before.marks").read_bytes(),(audit/"final.marks").read_bytes())
        self.assertEqual((audit/"before").read_bytes(),(audit/"final-verified").read_bytes())
    def test_mark_restore_failure(self):
        (self.p/"auto").write_text("base-tool:amd64\n")
        self.run_wrapper("build.sh",["--cleanup"],"mark-fail",False)
        self.assertEqual(len(self.removals()),2)
        audit = self.work / "logs/package-cleanup"
        archives = Path((audit / "archive-path").read_text().strip())
        info = archives.stat()
        self.assertEqual(info.st_mode & 0o777, 0o711)
        self.assertEqual((audit / "archive-identity").read_text(), f"{info.st_dev}:{info.st_ino}\n")

    def test_replaced_archive_directory_fails_before_removal(self):
        result = self.run_wrapper("build.sh", ["--cleanup"], "archive-replaced", False)
        self.assertIn("Private APT archive directory changed", result.stderr)
        self.assertFalse(self.removals())
    def test_unexpected_mark_promotion_fails(self):
        (self.p/"state").write_text(PRE+CA)
        (self.p/"auto").write_text("ca-certificates:all\n")
        self.run_wrapper("build.sh",["--cleanup"],"unexpected-mark",False)
        self.assertFalse(self.removals())
    def test_purge_residue_fails(self):
        self.run_wrapper("build.sh",["--cleanup"],"purge-residue",False)
        self.assertEqual(len(self.removals()),2)
    def test_foreign_deb_fails(self):
        self.run_wrapper("build.sh",["--cleanup"],"foreign-deb",False)
        self.assertFalse(self.removals())
    def test_unknown_archive_fails(self):
        self.run_wrapper("build.sh",["--cleanup"],"unknown-archive",False)
        self.assertFalse(self.removals())
    def test_late_archive_fails(self):
        self.run_wrapper("build.sh",["--cleanup"],"late-archive",False)
        self.assertFalse(self.removals())
    def test_late_mark_fails(self):
        (self.p/"auto").write_text("base-tool:amd64\n")
        self.run_wrapper("build.sh",["--cleanup"],"late-mark",False)
        self.assertFalse(self.removals())
    def test_cleanup_symlink_cache_precedes_apt(self):
        self.archive.unlink()
        self.archive.symlink_to(self.p/"outside")
        self.run_wrapper("build.sh",["--cleanup"],success=False)
        self.assertFalse(any(c[0]=="sudo" for c in self.calls()))
        self.assertEqual((self.p/"outside").read_text(),"keep")

if __name__ == "__main__":
    unittest.main(verbosity=2)
